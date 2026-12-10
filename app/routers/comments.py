from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.errors import AUTH_ERRORS, NOT_FOUND
from app.models import Comment, Post, User
from app.pagination import decode_cursor, encode_cursor
from app.policy import can_delete_comment, can_edit_comment
from app.schema import CommentCreate, CommentPage, CommentRead, CommentUpdate

router = APIRouter(prefix="", tags=["comments"], responses={**AUTH_ERRORS, **NOT_FOUND})
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post("/posts/{post_id}/comments", response_model=CommentRead, status_code=201)
def create_comment(
    post_id: int, payload: CommentCreate, db: DbSession, current_user: CurrentUser
):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    comment = Comment(
        **payload.model_dump(), post_id=post.id, author_id=current_user.id
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment


@router.get("/posts/{post_id}/comments", response_model=CommentPage)
def get_comment(
    post_id: int,
    db: DbSession,
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = None,
):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    stmt = select(Comment).where(Comment.post_id == post.id)
    if cursor:
        try:
            c, i = decode_cursor(cursor.encode())
        except ValueError:
            raise HTTPException(status_code=400, detail="Bad input")
        stmt = (
            stmt.where(
                tuple_(Comment.created_at, Comment.id) > (datetime.fromisoformat(c), i)
            )
            .order_by(Comment.created_at, Comment.id)
            .limit(limit + 1)
        )
    else:
        stmt = stmt.order_by(Comment.created_at, Comment.id).limit(limit + 1)
    comments = db.scalars(stmt).all()
    comments = list(comments)
    if len(comments) == 0:
        return CommentPage(comment_list=[], cursor=None)
    next_cursor = None
    if len(comments) > limit:
        comments = comments[:limit]
        next_cursor = encode_cursor(comments[-1].created_at, comments[-1].id)
    return CommentPage(comment_list=comments, cursor=next_cursor)


@router.patch("/comments/{comment_id}", response_model=CommentRead)
def update_comment(
    comment_id: int, payload: CommentUpdate, db: DbSession, current_user: CurrentUser
):
    comment = db.get(Comment, comment_id)
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    if not can_edit_comment(current_user, comment):
        raise HTTPException(status_code=403, detail="Comment can't be edited")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(comment, key, value)
    db.commit()
    db.refresh(comment)
    return comment


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: int, db: DbSession, current_user: CurrentUser):
    comment = db.get(Comment, comment_id)
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    if not can_delete_comment(current_user, comment):
        raise HTTPException(status_code=403, detail="Comment can't be deleted")
    db.delete(comment)
    db.commit()
