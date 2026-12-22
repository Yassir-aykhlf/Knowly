import asyncio

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.session import AsyncSessionLocal, engine
from app.models.user import User
from app.schemas.auth import RegisterIn
from app.services.account import lock_admin_management
from app.services.identity import normalize_email
from app.services.security import hash_password


async def create_initial_admin(db: AsyncSession) -> None:
    email = normalize_email(settings.INITIAL_ADMIN_EMAIL)

    if not email:
        raise RuntimeError("INITIAL_ADMIN_EMAIL is required")

    await lock_admin_management(db)

    existing = await db.scalar(
        select(User).where(User.email == email)
    )

    if existing is not None:
        if (
            existing.role != "admin"
            or existing.is_anonymized
            or existing.password_hash is None
        ):
            raise RuntimeError("Initial admin email conflicts with an existing account")

        return

    another_admin = await db.scalar(
        select(User.id)
        .where(
            User.role == "admin",
            User.is_anonymized.is_(False),
        )
        .limit(1)
    )

    if another_admin is not None:
        raise RuntimeError(
            "An administrator already exists. "
            "Check INITIAL_ADMIN_EMAIL configuration."
        )

    try:
        data = RegisterIn(
            email=email,
            username=settings.INITIAL_ADMIN_USERNAME,
            password=settings.INITIAL_ADMIN_PASSWORD,
        )
    except ValidationError:
        raise RuntimeError("Invalid initial admin configuration") from None

    if normalize_email(data.email) != email:
        raise RuntimeError("Use a canonical INITIAL_ADMIN_EMAIL")

    if await db.scalar(
        select(User.id).where(User.username == data.username)
    ):
        raise RuntimeError("INITIAL_ADMIN_USERNAME is already taken")

    db.add(User(
        email=email,
        username=data.username,
        password_hash=hash_password(data.password),
        role="admin",
    ))

    await db.flush()


async def main() -> None:
    try:
        async with AsyncSessionLocal() as db:
            await create_initial_admin(db)
            await db.commit()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())