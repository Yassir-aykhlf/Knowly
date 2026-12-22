import pytest

from sqlalchemy import func, select

from app.bootstrap_admin import create_initial_admin
from app.config import settings
from app.models.session import Session
from app.models.user import User
from app.services.security import verify_password


@pytest.fixture(autouse=True)
def admin_config(monkeypatch):
    monkeypatch.setattr(
        settings, "INITIAL_ADMIN_EMAIL", "AdMiN@example.com"
    )
    monkeypatch.setattr(
        settings, "INITIAL_ADMIN_USERNAME", "admin"
    )
    monkeypatch.setattr(
        settings, "INITIAL_ADMIN_PASSWORD", "Passw0rd1"
    )


async def test_initial_admin_creation(db):
    await create_initial_admin(db)

    user = await db.scalar(select(User))

    assert user.email == "admin@example.com"
    assert user.username == "admin"
    assert user.role == "admin"
    assert user.password_hash != "Passw0rd1"

    assert verify_password(
        "Passw0rd1", user.password_hash
    )

    sessions = await db.scalar(
        select(func.count()).select_from(Session)
    )

    assert sessions == 0


async def test_bootstrap_is_idempotent(db, monkeypatch):
    await create_initial_admin(db)
    await db.commit()

    user = await db.scalar(select(User))
    original_id = user.id
    original_hash = user.password_hash

    monkeypatch.setattr(
        settings, "INITIAL_ADMIN_PASSWORD", "DifferentPassword9"
    )

    await create_initial_admin(db)
    await db.commit()

    users = (await db.scalars(select(User))).all()

    assert len(users) == 1
    assert users[0].id == original_id
    assert users[0].password_hash == original_hash


async def test_existing_normal_user_is_not_promoted(db, factory):
    user = await factory.user(
        email="admin@example.com",
        username="normaluser",
        role="user",
    )

    with pytest.raises(RuntimeError):
        await create_initial_admin(db)

    assert user.role == "user"


async def test_another_admin_exists(db, factory):
    await factory.user(
        email="other@example.com",
        username="otheradmin",
        role="admin",
    )

    with pytest.raises(RuntimeError):
        await create_initial_admin(db)


async def test_existing_username_conflict(db, factory):
    await factory.user(
        email="someone@example.com",
        username="admin",
        role="user",
    )

    with pytest.raises(RuntimeError):
        await create_initial_admin(db)


@pytest.mark.parametrize(
    "field,value",
    [
        ("INITIAL_ADMIN_EMAIL", ""),
        ("INITIAL_ADMIN_EMAIL", "invalid-email"),
        ("INITIAL_ADMIN_USERNAME", ""),
        ("INITIAL_ADMIN_PASSWORD", ""),
        ("INITIAL_ADMIN_PASSWORD", "123"),
    ],
)
async def test_invalid_configuration(db, monkeypatch, field, value):
    monkeypatch.setattr(settings, field, value)

    with pytest.raises(RuntimeError):
        await create_initial_admin(db)


async def test_admin_login_case_insensitive(db, client):
    await create_initial_admin(db)
    await db.commit()

    response = await client.post(
        "/api/auth/login",
        json={
            "email": "ADMIN@EXAMPLE.COM",
            "password": "Passw0rd1",
        },
    )

    assert response.status_code == 200
    assert response.json()["role"] == "admin"


async def test_cannot_register_admin_email(db, client):
    await create_initial_admin(db)
    await db.commit()

    response = await client.post(
        "/api/auth/register",
        json={
            "email": "AdMiN@example.com",
            "username": "anotheruser",
            "password": "Passw0rd1",
        },
    )

    assert response.status_code == 409
    assert "email" in response.json()["error"]["fields"]