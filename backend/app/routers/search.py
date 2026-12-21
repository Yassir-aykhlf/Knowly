from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.user import User
from app.schemas.search import SearchPage
from app.services import search as search_service
from app.services.auth import get_optional_user

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=SearchPage)
async def search_questions(
    q: str | None = Query(None, max_length=200),
    tag: list[str] | None = Query(None),
    author: str | None = Query(None, max_length=30),
    status: Literal["unanswered", "answered", "accepted"] | None = None,
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    sort: Literal["relevance", "newest", "votes", "answers"] = "relevance",
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    viewer: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    return await search_service.search_questions(
        db,
        viewer=viewer,
        q=q,
        tag=tag,
        author=author,
        status=status,
        from_date=from_date,
        to_date=to_date,
        sort=sort,
        page=page,
        limit=limit,
    )
