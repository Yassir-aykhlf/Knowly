from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr

from app.models.user import User
from app.schemas.user import ProfileUpdateIn, UserPublicOut


class AdminUserOut(UserPublicOut):
    email: EmailStr | None
    role: Literal["user", "admin"]

    @classmethod
    def from_user(cls, user: User) -> "AdminUserOut":
        return cls(
            id=user.id,
            username=user.username,
            email=user.email,
            bio=user.bio,
            avatar_url=user.avatar_path,
            created_at=user.created_at,
            role=user.role,
        )


class AdminUserUpdateIn(ProfileUpdateIn):
    model_config = ConfigDict(extra="forbid")


class AdminRoleUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "admin"]


class AdminUsersPage(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    limit: int
