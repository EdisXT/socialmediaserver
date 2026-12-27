"""A published post is visible to signed-in users. Drafts are owner-only."""
from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .models import Post


def visible_to(viewer: int):
    return or_(Post.user_id == viewer, Post.published.is_(True))


def require_post(db: Session, post_id: int, viewer: int, *,
                 owner: bool = False, write: bool = False) -> Post:
    query = db.query(Post).filter(Post.id == post_id, visible_to(viewer))
    if write or owner:
        # Coordinate interactions with an unpublish/delete in another worker.
        query = query.with_for_update()
    post = query.first()
    if post is None:
        raise HTTPException(404, "Post does not exist")
    if owner and post.user_id != viewer:
        raise HTTPException(403, "Only the post owner may do that")
    return post
