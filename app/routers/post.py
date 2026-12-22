from fastapi import FastAPI, Response, status, HTTPException, Depends, APIRouter
from typing import List, Optional
from sqlalchemy.orm import Session, selectinload
from .. import models, schemas, oauth2
from ..database import get_db
from sqlalchemy import func, or_
        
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

    query = db.query(
        models.Post,
        func.count(models.Vote.post_id).label("votes"),
        func.coalesce(
            func.bool_or(
                models.Vote.user_id == current_user.id
            ),
            False
        ).label("is_liked"),
        db.query(models.Bookmark).filter(
            models.Bookmark.post_id == models.Post.id,
            models.Bookmark.user_id == current_user.id
        ).exists().label("is_bookmarked"),
        db.query(func.count(models.Comment.id)).filter(
            models.Comment.post_id == models.Post.id
        ).scalar_subquery().label("comments_count"),
        db.query(models.Follow).filter(
            models.Follow.follower_id == current_user.id,
            models.Follow.following_id == models.Post.user_id
        ).exists().label("is_following_owner")
    ).outerjoin(
        models.Vote, models.Vote.post_id == models.Post.id
    ).group_by(models.Post.id)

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
        query = query.order_by(models.Post.created_at.asc())
    elif sort == "most_liked":
        query = query.order_by(func.count(models.Vote.post_id).desc())
    else:
        query = query.order_by(models.Post.created_at.desc())

    posts = query.limit(limit).offset(skip).all()

    return posts

@router.get('/feed', response_model=List[schemas.PostOut])
def get_feed(
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user),
    limit: int = 10,
    skip: int = 0
):
    followed_user_ids = db.query(models.Follow.following_id).filter(
    models.Follow.follower_id == current_user.id
)

    posts = db.query(
    models.Post,
    func.count(models.Vote.post_id).label("votes"),
    func.coalesce(
        func.bool_or(models.Vote.user_id == current_user.id),
        False
    ).label("is_liked"),
    db.query(models.Bookmark).filter(
    models.Bookmark.post_id == models.Post.id,
    models.Bookmark.user_id == current_user.id
).exists().label("is_bookmarked"),

db.query(func.count(models.Comment.id)).filter(
    models.Comment.post_id == models.Post.id
).scalar_subquery().label("comments_count"),

db.query(models.Follow).filter(
    models.Follow.follower_id == current_user.id,
    models.Follow.following_id == models.Post.user_id
).exists().label("is_following_owner")

).join(
    models.Vote,
    models.Vote.post_id == models.Post.id,
    isouter=True
).filter(
    or_(
        models.Post.user_id.in_(followed_user_ids),
        models.Post.user_id == current_user.id
    )
).group_by(
    models.Post.id
).order_by(
    models.Post.created_at.desc()
).limit(limit).offset(skip).all()

    return posts

@router.get('/explore')
def explore_posts(
    db: Session = Depends(get_db),
    current_user: int = Depends(oauth2.get_current_user),
    limit: int = 20,
    skip: int = 0
):
    results = db.query(
        models.Post,
        func.count(models.Vote.post_id).label("votes")
    ).options(selectinload(models.Post.images)).join(
        models.Vote,
        models.Vote.post_id == models.Post.id,
        isouter=True
    ).group_by(
        models.Post.id
    ).order_by(
        models.Post.created_at.desc()
    ).limit(
        limit
    ).offset(
        skip
    ).all()

    posts = []

    for post, votes in results:
        posts.append({
            "Post": post,
            "votes": votes
        })

    return posts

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


