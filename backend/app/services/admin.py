from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.user import User
from app.services.identity import normalize_email


def is_initial_admin(email: str | None) -> bool:
    configured = normalize_email(settings.INITIAL_ADMIN_EMAIL)

    return bool(
        configured
        and email
        and normalize_email(email) == configured
    )


async def promote_to_admin(
    db: AsyncSession,
    email: str,
) -> User | None:
    normalized = normalize_email(email)

    if not normalized:
        return None

    stmt = select(User).where(
        User.email == normalized,
        User.is_anonymized.is_(False),
    )

    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is not None and user.role != "admin":
        user.role = "admin"
        await db.flush()

    return user