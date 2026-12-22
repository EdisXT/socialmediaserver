from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import and_, case, func, or_, text, tuple_
from sqlalchemy.orm import Session, aliased

from .. import models, oauth2, schemas
from ..database import get_db
from ..models import Message
from ..realtime.events import Created, Read, publish

router = APIRouter(prefix="/messages", tags=["Messages"])


@router.post("/", status_code=201, response_model=schemas.MessageOut)
def send_message(message: schemas.MessageCreate, db: Session = Depends(get_db),
                 current_user: models.User = Depends(oauth2.get_current_user)):
    sender, receiver = current_user.id, message.receiver_id
    if receiver == sender:
        raise HTTPException(400, "You cannot message yourself")
    if db.get(models.User, receiver) is None:
        raise HTTPException(404, "Receiver does not exist")

    # Serialize each sender across workers. Use wall time after acquiring the
    # transaction lock, since now() is fixed at transaction start.
    db.execute(text("SELECT pg_advisory_xact_lock(4071, :sender)"), {"sender": sender})
    recent = db.query(Message.id).filter(
        Message.sender_id == sender,
        Message.created_at >= func.clock_timestamp() - text("interval '1 minute'"),
    ).limit(30).count()
    if recent >= 30:
        raise HTTPException(429, "Message limit reached. Try again in a minute.",
                            headers={"Retry-After": "60"})

    row = Message(sender_id=sender, receiver_id=receiver, content=message.content,
                  created_at=func.clock_timestamp())
    db.add_all([row, models.Notification(user_id=receiver, actor_id=sender, type="message")])
    db.flush()
    result = schemas.MessageOut.model_validate(row)
    publish(db, Created(message_id=row.id, sender_id=sender, receiver_id=receiver))
    db.commit()
    return result


@router.get("/conversations", response_model=list[schemas.ConversationOut])
def get_conversations(db: Session = Depends(get_db),
                      current_user: models.User = Depends(oauth2.get_current_user)):
    viewer = current_user.id
    peer = case((Message.sender_id == viewer, Message.receiver_id), else_=Message.sender_id)
    latest = db.query(
        peer.label("peer"), Message.content, Message.created_at, Message.id,
        func.count().filter(Message.receiver_id == viewer, Message.is_read.is_(False))
        .over(partition_by=peer).label("unread"),
        func.row_number().over(partition_by=peer, order_by=(Message.created_at.desc(), Message.id.desc()))
        .label("position"),
    ).filter(or_(Message.sender_id == viewer, Message.receiver_id == viewer)).subquery()
    user = aliased(models.User, name="user")
    return db.query(
        user,
        latest.c.content.label("last_message"), latest.c.created_at.label("last_message_at"),
        latest.c.unread.label("unread_count"),
    ).join(latest, latest.c.peer == user.id).filter(latest.c.position == 1).order_by(
        latest.c.created_at.desc(), latest.c.id.desc()
    ).all()


def acknowledge(db: Session, viewer: int, peer: int, boundary: Message) -> None:
    changed = db.query(Message).filter(
        Message.sender_id == peer, Message.receiver_id == viewer, Message.is_read.is_(False),
        tuple_(Message.created_at, Message.id) <= tuple_(boundary.created_at, boundary.id),
    ).update({Message.is_read: True}, synchronize_session="fetch")
    if changed:
        publish(db, Read(reader_id=viewer, peer_id=peer, through_message_id=boundary.id))
    db.commit()


@router.post("/{user_id}/read", status_code=204)
def read_messages(user_id: int, ack: schemas.MessageRead, db: Session = Depends(get_db),
                  current_user: models.User = Depends(oauth2.get_current_user)):
    boundary = db.query(Message).filter_by(
        id=ack.through_message_id, sender_id=user_id, receiver_id=current_user.id
    ).first()
    if boundary is None:
        raise HTTPException(404, "Incoming message not found")
    acknowledge(db, current_user.id, user_id, boundary)
    return Response(status_code=204)


@router.get("/{user_id}", response_model=schemas.ConversationHistory)
def get_conversation(user_id: int, mark_read: bool = True, db: Session = Depends(get_db),
                     current_user: models.User = Depends(oauth2.get_current_user)):
    viewer = current_user.id
    messages = db.query(Message).filter(or_(
        and_(Message.sender_id == viewer, Message.receiver_id == user_id),
        and_(Message.sender_id == user_id, Message.receiver_id == viewer),
    )).order_by(Message.created_at, Message.id).all()
    unread = [row for row in messages if row.receiver_id == viewer and not row.is_read]
    first = unread[0].id if unread else None
    if mark_read and unread:
        acknowledge(db, viewer, user_id, unread[-1])
    return {"messages": messages, "first_unread_message_id": first}
