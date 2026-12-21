from datetime import date, datetime, time
from typing import Literal
import uuid

from sqlalchemy import func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.answer import Answer
from app.models.question import Question
from app.models.user import User
from app.schemas.common import excerpt
from app.schemas.question import QuestionListItem
from app.schemas.search import SearchPage, SearchResult
from app.schemas.user import AuthorOut, UserMeOut
from app.services.content import visible_filter, vote_totals_subquery


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def _query_question_rows(
    db: AsyncSession,
    *,
    viewer: User | None = None,
    q: str | None = None,
    tag: list[str] | None = None,
    author: str | None = None,
    author_id: uuid.UUID | None = None,
    status: Literal["unanswered", "answered", "accepted"] | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    sort: Literal["relevance", "newest", "votes", "answers"] = "newest",
    page: int = 1,
    limit: int = 20,
    include_highlight: bool = False,
):
    answer_counts = (
        select(Answer.question_id, func.count().label("total"))
        .where(Answer.moderation_status == "approved")
        .group_by(Answer.question_id)
        .subquery()
    )
    vote_totals = vote_totals_subquery("question")
    answer_count = func.coalesce(answer_counts.c.total, 0)
    vote_total = func.coalesce(vote_totals.c.total, 0)

    stmt = (
        select(Question, User, vote_total, answer_count)
        .join(User, Question.author_id == User.id)
        .outerjoin(answer_counts, answer_counts.c.question_id == Question.id)
        .outerjoin(vote_totals, vote_totals.c.target_id == Question.id)
        .where(visible_filter(Question, viewer))
    )
    if tag:
        stmt = stmt.where(Question.tags.contains(tag))
    if author is not None:
        stmt = stmt.where(func.lower(User.username) == author.lower())
    if author_id is not None:
        stmt = stmt.where(Question.author_id == author_id)
    if status == "unanswered":
        stmt = stmt.where(answer_count == 0)
    elif status == "answered":
        stmt = stmt.where(answer_count > 0, Question.accepted_answer_id.is_(None))
    elif status == "accepted":
        stmt = stmt.where(Question.accepted_answer_id.is_not(None))
    if from_date is not None:
        stmt = stmt.where(Question.created_at >= datetime.combine(from_date, time.min))
    if to_date is not None:
        stmt = stmt.where(Question.created_at <= datetime.combine(to_date, time.max))

    query_text = (q or "").strip()
    highlight = literal(None)
    tsquery = None
    if query_text:
        tsquery = func.websearch_to_tsquery("english", query_text)
        stmt = stmt.where(Question.search_vector.bool_op("@@")(tsquery))
        if include_highlight:
            highlight = func.ts_headline(
                "english",
                Question.title + "\n\n" + Question.body,
                tsquery,
                "StartSel=<mark>, StopSel=</mark>, MaxFragments=2",
            )

    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    order = []
    if sort == "relevance" and tsquery is not None:
        order.append(func.ts_rank_cd(Question.search_vector, tsquery).desc())
    elif sort == "votes":
        order.append(vote_total.desc())
    elif sort == "answers":
        order.append(answer_count.desc())

    page_stmt = stmt.add_columns(highlight) if include_highlight else stmt
    rows = (
        await db.execute(
            page_stmt.order_by(*order, Question.created_at.desc(), Question.id.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
    ).all()
    return rows, total, query_text


def _question_card_fields(question: Question, user: User, votes: int, answers: int) -> dict:
    return {
        "id": question.id,
        "title": question.title,
        "excerpt": excerpt(question.body),
        "tags": question.tags,
        "author": AuthorOut.from_user(user),
        "vote_total": int(votes),
        "answer_count": int(answers),
        "view_count": question.view_count,
        "has_accepted_answer": question.accepted_answer_id is not None,
        "created_at": question.created_at,
    }


async def search_questions(
    db: AsyncSession,
    *,
    viewer: User | None = None,
    q: str | None = None,
    tag: list[str] | None = None,
    author: str | None = None,
    author_id: uuid.UUID | None = None,
    status: Literal["unanswered", "answered", "accepted"] | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    sort: Literal["relevance", "newest", "votes", "answers"] = "relevance",
    page: int = 1,
    limit: int = 20,
) -> SearchPage:
    rows, total, query_text = await _query_question_rows(
        db,
        viewer=viewer,
        q=q,
        tag=tag,
        author=author,
        author_id=author_id,
        status=status,
        from_date=from_date,
        to_date=to_date,
        sort=sort,
        page=page,
        limit=limit,
        include_highlight=True,
    )
    items = []
    for question, user, votes, answers, snippet in rows:
        fields = _question_card_fields(question, user, votes, answers)
        items.append(SearchResult(
            **fields,
            highlight=snippet if query_text else fields["excerpt"],
        ))
    return SearchPage(items=items, total=total, page=page, limit=limit)


async def list_question_cards(
    db: AsyncSession,
    *,
    viewer: User | None = None,
    author_id: uuid.UUID | None = None,
    status: Literal["unanswered", "answered", "accepted"] | None = None,
    sort: Literal["newest", "votes", "answers"] = "newest",
    page: int = 1,
    limit: int = 20,
) -> tuple[list[QuestionListItem], int]:
    rows, total, _ = await _query_question_rows(
        db,
        viewer=viewer,
        author_id=author_id,
        status=status,
        sort=sort,
        page=page,
        limit=limit,
        include_highlight=False,
    )
    items = [
        QuestionListItem(**_question_card_fields(question, user, votes, answers))
        for question, user, votes, answers in rows
    ]
    return items, total


async def search_users(
    db: AsyncSession,
    *,
    page: int = 1,
    limit: int = 20,
    q: str | None = None,
    role: str | None = None,
    include_email: bool = False,
    exclude_anonymized: bool = True,
) -> tuple[list[UserMeOut], int]:
    conditions = []
    if exclude_anonymized:
        conditions.append(User.is_anonymized.is_(False))
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        if include_email:
            conditions.append(
                or_(
                    User.username.ilike(pattern, escape="\\"),
                    User.email.ilike(pattern, escape="\\"),
                )
            )
        else:
            conditions.append(User.username.ilike(pattern, escape="\\"))
    if role is not None:
        conditions.append(User.role == role)

    total = (
        await db.execute(select(func.count()).select_from(User).where(*conditions))
    ).scalar_one()
    users = (
        await db.execute(
            select(User)
            .where(*conditions)
            .order_by(User.username, User.id)
            .offset((page - 1) * limit)
            .limit(limit)
        )
    ).scalars().all()
    return [UserMeOut.from_user(user) for user in users], total
