from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, selectinload

from .. import models, schemas, oauth2
from ..database import get_db

router = APIRouter(
    prefix="/posts",
    tags=['Posts']
)


@router.post('/', status_code=status.HTTP_201_CREATED, response_model=schemas.Post)
def create_posts(post : schemas.PostCreate,
                  db : Session = Depends(get_db),
                    current_user: int = Depends(oauth2.get_current_user)):
    new_post = models.Post(user_id=current_user.id, **post.model_dump())
    db.add(new_post)
    db.commit()
    db.refresh(new_post)
    return new_post


def _following(db: Session, viewer: int):
    return db.query(models.Follow).filter(
        models.Follow.follower_id == viewer,
        models.Follow.following_id == models.Post.user_id,
    ).exists()


def _visible_posts(db: Session, viewer: int):
    # Only votes participate in the aggregate. Loading collections separately
    # keeps multiple images, tags and comments from multiplying vote counts.
    bookmarked = db.query(models.Bookmark).filter(
        models.Bookmark.user_id == viewer, models.Bookmark.post_id == models.Post.id
    ).exists()
    comments = db.query(func.count(models.Comment.id)).filter(
        models.Comment.post_id == models.Post.id
    ).scalar_subquery()
    return (
        db.query(
            models.Post,
            func.count(models.Vote.post_id).label("votes"),
            func.coalesce(func.bool_or(models.Vote.user_id == viewer), False).label("is_liked"),
            bookmarked.label("is_bookmarked"),
            comments.label("comments_count"),
            _following(db, viewer).label("is_following_owner"),
        )
        .options(
            selectinload(models.Post.owner).load_only(models.User.id, models.User.username, models.User.profile_picture),
            selectinload(models.Post.images),
            selectinload(models.Post.tags),
        )
        .outerjoin(models.Vote, models.Vote.post_id == models.Post.id)
        .filter(or_(models.Post.published.is_(True), models.Post.user_id == viewer))
        .group_by(models.Post.id)
    )


_NEWEST = (models.Post.created_at.desc(), models.Post.id.desc())


@router.get('/', response_model=List[schemas.PostOut])
def get_posts(
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user),
    limit: int = 10,
    skip: int = 0,
    search: str = "",
    trip_type: Optional[str] = None,
    sort: Optional[str] = "newest",
    user_id: Optional[int] = None
):

    """Search title, story, trip type and tags. Deprecated country, city,
    start_date and end_date query parameters are accepted and ignored.
    """
    clean_search = search.strip().removeprefix("#").strip()

    query = _visible_posts(db, current_user.id)

    if clean_search:
        pattern = f"%{clean_search}%"
        query = query.filter(or_(
            models.Post.title.ilike(pattern),
            models.Post.content.ilike(pattern),
            models.Post.trip_type.ilike(pattern),
            models.Post.tags.any(models.Tag.name.ilike(pattern)),
        ))
    if user_id:
        query = query.filter(models.Post.user_id == user_id)
    if trip_type:
        query = query.filter(models.Post.trip_type.ilike(f"%{trip_type}%"))

    if sort == "oldest":
        query = query.order_by(models.Post.created_at.asc(), models.Post.id.asc())
    elif sort == "most_liked":
        query = query.order_by(func.count(models.Vote.post_id).desc(), *_NEWEST)
    else:
        query = query.order_by(*_NEWEST)
    return query.limit(limit).offset(skip).all()


@router.get("/feed", response_model=list[schemas.PostOut])
def get_feed(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(oauth2.get_current_user),
    limit: int = Query(10, ge=1, le=50),
    skip: int = Query(0, ge=0),
):
    viewer = current_user.id
    return (
        _visible_posts(db, viewer)
        .filter(or_(models.Post.user_id == viewer, _following(db, viewer)))
        .order_by(*_NEWEST)
        .limit(limit).offset(skip).all()
    )


@router.get("/recommended", response_model=list[schemas.PostOut])
def get_recommended(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(oauth2.get_current_user),
    limit: int = Query(10, ge=1, le=50),
    skip: int = Query(0, ge=0),
):
    viewer = current_user.id
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    return (
        _visible_posts(db, viewer)
        .filter(models.Post.user_id != viewer, ~_following(db, viewer))
        .order_by(
            (models.Post.created_at >= cutoff).desc(),
            func.count(models.Vote.post_id).desc(),
            *_NEWEST,
        )
        .limit(limit).offset(skip).all()
    )


@router.get("/explore", response_model=list[schemas.PostOut])
def explore_posts(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(oauth2.get_current_user),
    limit: int = 20,
    skip: int = 0,
):
    return _visible_posts(db, current_user.id).order_by(*_NEWEST).limit(limit).offset(skip).all()


@router.get('/{id}', response_model=schemas.Post)
def get_post(
    id: int,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    post = db.query(models.Post).filter(
        models.Post.id == id
    ).first()

    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Post with id {id} does not exist"
        )

    return post

@router.delete('/{id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_post(id: int,
                 db : Session = Depends(get_db),
                   current_user: int = Depends(oauth2.get_current_user)): 
    post_query = db.query(models.Post).filter(models.Post.id == id)

    post = post_query.first()
    if post == None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                             detail=f"post with the id {id} does not exist")
    if post.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="not authorized to preform requested action")
    post_query.delete(synchronize_session = False)
    db.commit()

    
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.put('/{id}', response_model=schemas.Post)
def update_post(id: int,
                 updated_post: schemas.PostCreate,
                   db : Session = Depends(get_db),
                     current_user: int = Depends(oauth2.get_current_user)):
    post_query = db.query(models.Post).filter(models.Post.id == id)
    post = post_query.first()
    if post == None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                             detail=f"post with the id {id} does not exist")
    if post.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="not authorized to preform requested action")
    post_query.update(updated_post.model_dump(exclude_unset=True), synchronize_session=False)
    db.commit()

    return post_query.first()

@router.post("/{post_id}/images", status_code=status.HTTP_201_CREATED)
def add_post_image(
    post_id: int,
    image: schemas.PostImageCreate,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    post = db.query(models.Post).filter(
        models.Post.id == post_id
    ).first()

    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post does not exist"
        )

    if post.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to add images to this post"
    )

    new_image = models.PostImage(
    post_id=post_id,
    image_url=image.image_url
)

    db.add(new_image)
    db.commit()
    db.refresh(new_image)

    return new_image

@router.get("/{post_id}/images")
def get_post_images(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    images = db.query(models.PostImage).filter(
        models.PostImage.post_id == post_id
    ).all()

    return images

@router.delete("/{post_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post_image(
    post_id: int,
    image_id: int,
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user)
):
    image = db.query(models.PostImage).filter(
        models.PostImage.id == image_id,
        models.PostImage.post_id == post_id
    ).first()

    if not image:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image does not exist for this post"
        )

    post = db.query(models.Post).filter(
    models.Post.id == post_id
).first()

    if post.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete images from this post"
    )

    db.delete(image)
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


