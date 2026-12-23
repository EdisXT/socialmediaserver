from fastapi import APIRouter, Query, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import List

from ..post_access import visible_to
from .. import models, schemas, oauth2
from ..database import get_db


router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"]
)


def _inbox(db: Session, viewer: int):
    visible_post = db.query(models.Post).filter(
        models.Post.id == models.Notification.post_id, visible_to(viewer)
    ).exists()
    return db.query(models.Notification).filter(
        models.Notification.user_id == viewer,
        or_(models.Notification.post_id.is_(None), visible_post),
    )


@router.get("/", response_model=List[schemas.NotificationOut])
def get_notifications(
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user),
    limit: int = Query(20, ge=1, le=100),
    skip: int = Query(0, ge=0),
    unread_only: bool = False
):
    query = _inbox(db, current_user.id)

    if unread_only:
        query = query.filter(
            models.Notification.is_read == False
        )

    notifications = query.order_by(
        models.Notification.created_at.desc()
    ).limit(limit).offset(skip).all()

    return notifications

@router.patch("/{notification_id}/read", response_model=schemas.NotificationOut)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    notification = _inbox(db, current_user.id).filter(
        models.Notification.id == notification_id
    ).first()

    if not notification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification does not exist"
        )

    notification.is_read = True

    db.commit()
    db.refresh(notification)

    return notification

@router.patch("/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    _inbox(db, current_user.id).filter(
        models.Notification.is_read == False
    ).update(
        {"is_read": True},
        synchronize_session=False
    )

    db.commit()

    return {"message": "All notifications marked as read"}

@router.get("/unread-count")
def get_unread_notification_count(
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    unread_count = _inbox(db, current_user.id).filter(
        models.Notification.is_read == False
    ).count()

    return {"unread_count": unread_count}
