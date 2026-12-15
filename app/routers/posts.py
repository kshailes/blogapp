import datetime
from typing import Annotated

import redis
from fastapi import APIRouter, Depends, HTTPException
from fastapi.params import Query
from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cache import cache_delete, cache_get, cache_set, get_redis, post_key
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.errors import AUTH_ERRORS, NOT_FOUND
from app.models import Like, Post, User
from app.pagination import decode_cursor, encode_cursor
from app.policy import can_delete_post, can_edit_post
from app.schema import PostCreate, PostPage, PostRead, PostUpdate

router = APIRouter(
    prefix="/posts", tags=["posts"], responses={**AUTH_ERRORS, **NOT_FOUND}
)
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Cache = Annotated[redis.Redis, Depends(get_redis)]


@router.post("", response_model=PostRead, status_code=201)
def create(db: DbSession, current_user: CurrentUser, payload: PostCreate):
    post = Post(**payload.model_dump(), author_id=current_user.id)
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


@router.get("/{post_id}", response_model=PostRead)
def get(post_id: int, db: DbSession, cache: Cache):
    key = post_key(post_id)
    cached = cache_get(cache, key)
    if cached is not None:
        return PostRead.model_validate_json(cached)
    post = db.scalars(select(Post).where(Post.id == post_id)).first()
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    data = PostRead.model_validate(post)
    cache_set(cache, key, data.model_dump_json(), get_settings().POST_CACHE_TTL_SECONDS)
    return post


@router.patch("/{post_id}", response_model=PostRead)
def update(
    post_id: int,
    payload: PostUpdate,
    db: DbSession,
    current_user: CurrentUser,
    cache: Cache,
):
    post = db.scalars(select(Post).where(Post.id == post_id)).first()
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    if not can_edit_post(current_user, post):
        raise HTTPException(status_code=403, detail="You cant edit this post")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(post, key, value)
    db.commit()
    cache_delete(cache, post_key(post_id))
    db.refresh(post)
    return post


@router.delete("/{post_id}", status_code=204)
def delete_post(post_id: int, db: DbSession, current_user: CurrentUser, cache: Cache):
    post = db.scalars(select(Post).where(Post.id == post_id)).first()
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    if not can_delete_post(current_user, post):
        raise HTTPException(status_code=403, detail="You cant delete this post")
    db.delete(post)
    db.commit()
    cache_delete(cache, post_key(post_id))


@router.get("", response_model=PostPage)
def get_posts(
    db: DbSession, limit: int = Query(20, ge=1, le=100), cursor: str | None = None
):
    stmt = select(Post).order_by(Post.created_at.desc(), Post.id.desc())

    if cursor is None:
        stmt = stmt.limit(limit + 1)
    else:
        try:
            (created_at, id) = decode_cursor(cursor.encode())
        except ValueError:
            raise HTTPException(status_code=400, detail="Bad input")
        stmt = stmt.where(
            tuple_(Post.created_at, Post.id)
            < (datetime.datetime.fromisoformat(created_at), id)
        ).limit(limit + 1)
    result = db.scalars(stmt).all()
    if len(result) == 0:
        return PostPage(post_list=[])
    result = list(result)
    next_cursor = None
    if len(result) > limit:
        result.pop()
        next_cursor = encode_cursor(result[-1].created_at, result[-1].id)
    post_ids = []
    for r in result:
        post_ids.append(r.id)
    like_stmt = (
        select(Like.post_id, func.count().label("likes"))
        .where(Like.post_id.in_(post_ids))
        .group_by(Like.post_id)
    )
    rows = db.execute(like_stmt).all()
    like_counts = dict(rows)
    items = [
        PostRead.model_validate(post).model_copy(
            update={"like_count": like_counts.get(post.id, 0)}
        )
        for post in result
    ]
    return PostPage(post_list=items, cursor=next_cursor)


@router.put("/{post_id}/like", status_code=204)
def like_post(db: DbSession, post_id: int, current_user: CurrentUser):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    stmt = (
        insert(Like)
        .values(user_id=current_user.id, post_id=post_id)
        .on_conflict_do_nothing(index_elements=["user_id", "post_id"])
    )
    try:
        db.execute(stmt)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=404, detail="Post not found")


@router.delete("/{post_id}/like", status_code=204)
def delete_like_post(db: DbSession, post_id: int, current_user: CurrentUser):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    stmt = delete(Like).where(Like.user_id == current_user.id, Like.post_id == post.id)
    try:
        db.execute(stmt)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=404, detail="Post not found")
