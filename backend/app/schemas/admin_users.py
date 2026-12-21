from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.user import ProfileUpdateIn, Users


class AdminUserUpdateIn(ProfileUpdateIn):
    model_config = ConfigDict(extra="forbid")


class AdminRoleUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "admin"]


AdminUsersPage = Users