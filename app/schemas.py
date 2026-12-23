import re

from pydantic import AfterValidator, StringConstraints, BaseModel, ConfigDict, EmailStr, Field
from datetime import datetime, date
from typing import Annotated, Optional, List


from .config import settings


def validate_media_reference(value: str) -> str:
    # Validate writes only. Existing records must remain readable and editable.
    if settings.local_media_enabled and re.fullmatch(
        r"/__vortex_photos__/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", value
    ):
        return value
    if (re.fullmatch(r"https://res\.cloudinary\.com/x1x2g1sa/image/upload/[^\s\\?#]+", value)
            and "__vortex_photos__" not in value and ".." not in value.split("/")):
        return value
    raise ValueError("Expected a Cloudinary image URL or an enabled local test photo.")


MediaReference = Annotated[str, AfterValidator(validate_media_reference)]


class PostBase(BaseModel):
    title: str
    content: str
    trip_type: Optional[str] = None
    image_url: Optional[str] = None
    published: bool = True


DatabaseText = Annotated[str, StringConstraints(pattern=r"^[^\x00]*$")]
NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^\x00]+$")]
RecordId = Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]


class PostCreate(PostBase):
    trip_type: Optional[DatabaseText] = None
    title: NonBlank
    content: NonBlank
    image_url: Optional[MediaReference] = None

    # POST and PUT tolerate legacy country/city/start_date/end_date keys.
    # Only the declared writable fields reach SQLAlchemy.
    model_config = ConfigDict(extra="ignore")


class UserOut(BaseModel):
    id: int
    email: str
    username: Optional[str] = None
    bio: Optional[str] = None
    profile_picture: Optional[str] = None
    home_country: Optional[str] = None
    created_at: datetime

    model_config = {
        "from_attributes": True
}

class UserPublic(BaseModel):
    id: int
    username: Optional[str] = None
    profile_picture: Optional[str] = None

    model_config = {
        "from_attributes": True
    }

class UserProfile(BaseModel):
    id: int
    username: Optional[str] = None
    bio: Optional[str] = None
    profile_picture: Optional[str] = None
    home_country: Optional[str] = None
    followers_count: int
    following_count: int
    is_following: bool

class PostImageOut(BaseModel):
    id: int
    image_url: str

    model_config = {
        "from_attributes": True
}

class PostImageDetail(PostImageOut):
    post_id: int


class TagOut(BaseModel):
    id: int
    name: str

    model_config = {
        "from_attributes": True
}

class PostWithImages(PostBase):
    # Read-only compatibility for clients predating the simplified composer.
    country: str | None = Field(default=None, deprecated=True)
    city: str | None = Field(default=None, deprecated=True)
    start_date: date | None = Field(default=None, deprecated=True)
    end_date: date | None = Field(default=None, deprecated=True)
    id: int
    created_at: datetime
    user_id: int
    images: List[PostImageOut] = []

    model_config = ConfigDict(from_attributes=True)


class Post(PostWithImages):
    owner: UserPublic
    tags: List[TagOut] = []


class PostOut(BaseModel):
    Post: Post
    votes: int
    is_liked: bool
    is_bookmarked: bool
    comments_count: int
    is_following_owner: bool

    model_config = {
        "from_attributes": True
}

class CommentCreate(BaseModel):
    content: NonBlank
    post_id: RecordId

class CommentUpdate(BaseModel):
    content: NonBlank


class CommentOut(BaseModel):
    id: int
    content: str
    user_id: int
    post_id: int
    created_at: datetime
    owner: UserPublic

    model_config = {
        "from_attributes": True
}

def validate_new_password(value: str) -> str:
    # bcrypt has a 72-byte input limit. Keep existing login hashes compatible.
    if not value.strip() or len(value.encode()) > 72 or "\0" in value:
        raise ValueError("Use a nonblank password of at most 72 UTF-8 bytes")
    return value


NewPassword = Annotated[str, AfterValidator(validate_new_password)]


class UserCreate(BaseModel):
    email: EmailStr
    username: NonBlank
    password: NewPassword

class UserUpdate(BaseModel):
    username: Optional[NonBlank] = None
    bio: Optional[DatabaseText] = None
    profile_picture: Optional[MediaReference] = None
    home_country: Optional[DatabaseText] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    id: int

class ForgotPassword(BaseModel):
    email: EmailStr

class ResetPassword(BaseModel):
    token: str
    new_password: NewPassword

class Like(BaseModel):
    post_id: RecordId
    dir: Annotated[int, Field(strict=True, ge=0, le=1)]

class BookmarkCreate(BaseModel):
    post_id: RecordId

class PostTagCreate(BaseModel):
    post_id: RecordId
    tag_id: RecordId

class PostImageCreate(BaseModel):
    image_url: MediaReference

class NotificationOut(BaseModel):
    id: int
    user_id: int
    actor_id: int
    type: str
    post_id: Optional[int] = None
    is_read: bool
    created_at: datetime
    actor: UserPublic

    model_config = {
        "from_attributes": True
    }

class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receiver_id: int = Field(gt=0, le=2**31 - 1, strict=True)
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000,
                                             pattern=r"^[^\x00]+$")]


class MessageRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    through_message_id: int = Field(gt=0, le=2**31 - 1, strict=True)


class MessageOut(BaseModel):
    id: int
    sender_id: int
    receiver_id: int
    content: str
    is_read: bool
    created_at: datetime

    model_config = {
        "from_attributes": True
    }

class ConversationHistory(BaseModel):
    messages: List[MessageOut]
    first_unread_message_id: Optional[int] = None


class ConversationOut(BaseModel):
    user: UserPublic
    last_message: str
    last_message_at: datetime
    unread_count: int