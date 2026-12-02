from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Post, User
from app.policy import can_delete_post, can_edit_post
from app.schema import PostCreate, PostRead, PostUpdate

router = APIRouter(prefix="/posts", tags=["posts"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post("", response_model=PostRead, status_code=201)
def create(db: DbSession, current_user: CurrentUser, payload: PostCreate):
    post = Post(**payload.model_dump(), author_id=current_user.id)
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


@router.get("/{post_id}", response_model=PostRead)
def get(post_id: int, db: DbSession):
    post = db.scalars(select(Post).where(Post.id == post_id)).first()
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return post


@router.patch("/{post_id}", response_model=PostRead)
def update(post_id: int, payload: PostUpdate, db: DbSession, current_user: CurrentUser):
    post = db.scalars(select(Post).where(Post.id == post_id)).first()
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    if not can_edit_post(current_user, post):
        raise HTTPException(status_code=403, detail="You cant edit this post")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(post, key, value)
    db.commit()
    db.refresh(post)
    return post


@router.delete("/{post_id}", status_code=204)
def delete(post_id: int, db: DbSession, current_user: CurrentUser):
    post = db.scalars(select(Post).where(Post.id == post_id)).first()
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    if not can_delete_post(current_user, post):
        raise HTTPException(status_code=403, detail="You cant delete this post")
    db.delete(post)
    db.commit()
