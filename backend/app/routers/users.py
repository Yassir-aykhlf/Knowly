from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.session import Session
from app.models.user import User
from app.schemas.auth import AccountDeleteIn, PasswordChangeIn
from app.schemas.user import (
    ProfileAnswerPage,
    ProfileQuestionPage,
    ProfileUpdateIn,
    UserMeOut,
    UserProfileOut,
    Users,
    UserPublicOut,
)
from app.services.auth import (
    change_password,
    get_current_user,
    get_optional_user,
)
from app.services.avatar import remove_avatar, upload_avatar
from app.services.heartbeat import update_last_seen
from app.services.search import search_users
from app.services.session import get_current_session, SESSION_COOKIE_NAME
from app.services.account import delete_account
from app.services.user import (
    get_target_user,
    get_user_answers,
    get_user_profile,
    get_user_questions,
    update_user_profile,
)


router = APIRouter(
    prefix="/users",
    tags=["users"],
)


@router.get("", response_model=Users, status_code=status.HTTP_200_OK)
async def get_all_users(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=15, ge=1, le=100),
    q: str | None = Query(default=None, max_length=50),
    db: AsyncSession = Depends(get_db),
) -> Users:
    items, total = await search_users(
        db,
        page=page,
        limit=limit,
        q=q,
        include_email=False,
        exclude_anonymized=True,
    )
    return Users(
        items=[
            UserPublicOut(
                id=item.id,
                username=item.username,
                bio=item.bio,
                avatar_url=item.avatar_url,
                created_at=item.created_at,
            )
            for item in items
        ],
        total=total,
        page=page,
        limit=limit,
    )

@router.get(
    "/me",
    response_model=UserMeOut,
    status_code=status.HTTP_200_OK,
)
async def get_me(
    user: User = Depends(get_current_user),
) -> UserMeOut:
    return UserMeOut.from_user(user)


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_me(
    data: AccountDeleteIn,
    response: Response,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await delete_account(db, user, data)

    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
    )


@router.put(
    "/me/password",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def update_password(
    data: PasswordChangeIn,
    user: User = Depends(get_current_user),
    current_session: Session = Depends(get_current_session),
    db: AsyncSession = Depends(get_db),
) -> None:
    await change_password(
        db,
        user,
        current_session,
        data,
    )

    await db.commit()


@router.put(
    "/me",
    response_model=UserMeOut,
    status_code=status.HTTP_200_OK,
)
async def update_me(
    data: ProfileUpdateIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserMeOut:
    user = await update_user_profile(db, user, data)

    await db.commit()
    await db.refresh(user)

    return UserMeOut.from_user(user)


@router.get(
    "/{target_id}",
    response_model=UserProfileOut,
)
async def get_public_profile(
    target: User = Depends(get_target_user),
    viewer: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileOut:
    return await get_user_profile(
        db,
        target,
        viewer,
    )


@router.get(
    "/{target_id}/questions",
    response_model=ProfileQuestionPage,
)
async def get_profile_questions(
    target: User = Depends(get_target_user),
    viewer: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ProfileQuestionPage:
    return await get_user_questions(
        db=db,
        target=target,
        viewer=viewer,
        page=page,
        limit=limit,
    )


@router.get(
    "/{target_id}/answers",
    response_model=ProfileAnswerPage,
)
async def get_profile_answers(
    target: User = Depends(get_target_user),
    viewer: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ProfileAnswerPage:
    return await get_user_answers(
        db=db,
        target=target,
        viewer=viewer,
        page=page,
        limit=limit,
    )


@router.post(
    "/me/avatar",
    response_model=UserMeOut,
    status_code=status.HTTP_200_OK,
)
async def post_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserMeOut:
    user = await upload_avatar(db, user, file)

    return UserMeOut.from_user(user)


@router.delete(
    "/me/avatar",
    response_model=UserMeOut,
    status_code=status.HTTP_200_OK,
)
async def delete_avatar(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserMeOut:
    user = await remove_avatar(db, user)

    return UserMeOut.from_user(user)


@router.post(
    "/me/heartbeat",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def heartbeat(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await update_last_seen(db, user.id)

    return Response(status_code=status.HTTP_204_NO_CONTENT)
