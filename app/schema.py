from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    email: str
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, email: str):
        return email.strip().lower()


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    role: str
    created_at: datetime
    email_verified_at: datetime | None


class VerifyEmail(BaseModel):
    token: str = Field(min_length=1, max_length=1000)


class Token(BaseModel):
    access_token: str
    token_type: str


class PostCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=250)
    body: str = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, title: str):
        return title.strip()


class PostUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=1, max_length=250)
    body: str | None = Field(default=None, min_length=1)

    @field_validator("title", "body")
    @classmethod
    def reject_null(cls, v):
        if v is None:
            raise ValueError("can not be null")
        return v


class PostRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    body: str
    author_id: int
    created_at: datetime
    updated_at: datetime
    like_count: int = 0


class PostPage(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    post_list: list[PostRead]
    cursor: str | None = None


class CommentCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    body: str = Field(min_length=1, max_length=500)

    @field_validator("body")
    @classmethod
    def normalize_body(cls, body: str):
        return body.strip()


class CommentUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    body: str = Field(min_length=1, max_length=500)

    @field_validator("body")
    @classmethod
    def reject_null(cls, v):
        if v is None:
            raise ValueError("can not be null")
        return v


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    body: str
    post_id: int
    author_id: int
    created_at: datetime


class CommentPage(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    comment_list: list[CommentRead]
    cursor: str | None = None
