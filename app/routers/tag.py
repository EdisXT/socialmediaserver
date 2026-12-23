from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert

from ..post_access import require_post
from .. import models, schemas, oauth2
from ..database import get_db


router = APIRouter(
    prefix="/tags",
    tags=["Tags"]
)


@router.post("/", status_code=201, response_model=schemas.TagOut)
def create_tag(
    name: str,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):

    name = name.strip().lower()
    if not name or len(name) > 100 or "\0" in name:
        raise HTTPException(422, "Use a tag of 1 to 100 characters")
    existing = db.query(models.Tag).filter(func.lower(models.Tag.name) == name).first()
    if existing:
        return existing
    db.execute(insert(models.Tag).values(name=name).on_conflict_do_nothing())
    db.commit()
    return db.query(models.Tag).filter_by(name=name).one()


@router.post("/attach", status_code=status.HTTP_201_CREATED)
def attach_tag(
    post_tag: schemas.PostTagCreate,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    require_post(db, post_tag.post_id, current_user.id, owner=True)

    tag = db.query(models.Tag).filter(
        models.Tag.id == post_tag.tag_id
    ).first()

    if not tag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tag does not exist"
        )

    existing_post_tag = db.query(models.PostTag).filter(models.PostTag.post_id == post_tag.post_id,
                                                         models.PostTag.tag_id == post_tag.tag_id).first()

    if existing_post_tag:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail="Tag is already attached to this post")

    new_post_tag = models.PostTag(post_id=post_tag.post_id,
                                   tag_id=post_tag.tag_id)

    db.add(new_post_tag)
    db.commit()

    return {"message": "Tag attached to post sucessfully"}

@router.get("/post/{post_id}", response_model=list[schemas.TagOut])
def get_tags_for_post(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    require_post(db, post_id, current_user.id)
    tags = (
        db.query(models.Tag)
        .join(
            models.PostTag,
            models.PostTag.tag_id == models.Tag.id
        )
        .filter(
            models.PostTag.post_id == post_id
        )
        .all()
    )

    return tags

@router.delete("/post/{post_id}/tag/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_tag_from_post(
    post_id: int,
    tag_id: int,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    require_post(db, post_id, current_user.id, owner=True)
    post_tag_query = db.query(models.PostTag).filter(
        models.PostTag.post_id == post_id,
        models.PostTag.tag_id == tag_id
    )

    post_tag = post_tag_query.first()

    if not post_tag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tag is not attached to this post"
        )

    post_tag_query.delete(synchronize_session=False)
    db.commit()
