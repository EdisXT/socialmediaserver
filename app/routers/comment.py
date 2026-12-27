from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session

from ..post_access import require_post
from .. import models, schemas, oauth2
from ..database import get_db


router = APIRouter(
    prefix="/comments",
    tags=["Comments"]
)

@router.post("/", status_code=status.HTTP_201_CREATED, response_model=schemas.CommentOut)
def create_comment(
    comment: schemas.CommentCreate,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    post = require_post(db, comment.post_id, current_user.id, write=True)

    new_comment = models.Comment(
        content=comment.content,
        post_id=comment.post_id,
        user_id=current_user.id
    )

    if post.user_id != current_user.id:
        new_notification = models.Notification(
            user_id = post.user_id,
            actor_id = current_user.id,
            type="comment",
            post_id = post.id
        )

        db.add(new_notification)

    db.add(new_comment)
    db.commit()
    db.refresh(new_comment)

    return new_comment

@router.get("/post/{post_id}", response_model=list[schemas.CommentOut])
def get_comments_for_post(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    require_post(db, post_id, current_user.id)
    comments = db.query(models.Comment).filter(
        models.Comment.post_id == post_id
    ).all()

    return comments

@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    comment_id: int,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    comment_query = db.query(models.Comment).filter(
        models.Comment.id == comment_id
    )

    comment = comment_query.first()

    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment does not exist"
        )

    require_post(db, comment.post_id, current_user.id, write=True)
    if comment.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this comment"
        )

    comment_query.delete(synchronize_session=False)
    db.commit()

@router.put("/{comment_id}", response_model=schemas.CommentOut)
def update_comment(
    comment_id: int,
    updated_comment: schemas.CommentUpdate,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    comment_query = db.query(models.Comment).filter(
        models.Comment.id == comment_id
    )

    comment = comment_query.first()

    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment does not exist"
        )

    require_post(db, comment.post_id, current_user.id, write=True)
    if comment.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this comment"
        )

    comment_query.update(
        {"content": updated_comment.content},
        synchronize_session=False
    )

    db.commit()

    return comment_query.first()
