from app.models.answer import Answer
from app.models.question import Question
from app.models.user import User
from app.services.questions import build_question_out, clean_question_fields, load_viewable_question
from app.services.auth import get_current_user, get_optional_user
from app.schemas.question import AcceptAnswerIn, AcceptAnswerOut, QuestionCreateIn, QuestionOut, QuestionPage
from app.db.session import get_db
from app.services.content import delete_comments_for, delete_votes_for, load_owned
from app.services.moderation import screen_and_stage
from app.services.search import list_question_cards
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends, status, Query, Response
from typing import Literal
from uuid import UUID
from sqlalchemy import select, update, delete
from app.services.files import delete_attachments_for, delete_file
from fastapi import HTTPException
from app.services import files
import logging


router = APIRouter(prefix="/questions", tags=["questions"])

logger = logging.getLogger(__name__)


@router.post("/{question_id}/accept-answer", response_model=AcceptAnswerOut)
async def accept_answer(
    question_id: UUID,
    body: AcceptAnswerIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    question = await load_owned(db=db, model=Question, obj_id=question_id, user=user, kind="question")

    if body.answer_id is not None:
        answer = await db.get(Answer, body.answer_id)
        if answer is None or answer.question_id != question.id:
            raise HTTPException(
                status_code=400,
                detail={"code": "invalid_answer",
                        "message": "Answer does not belong to this question"},
            )

        if answer.moderation_status != "approved":
            raise HTTPException(
                status_code=400,
                detail={"code": "invalid_answer",
                        "message": "Only an approved answer can be accepted"},
            )

    await db.execute(
        update(Question)
        .where(Question.id == question.id)
        .values(
            accepted_answer_id=body.answer_id,
            updated_at=Question.updated_at,
        )
        .execution_options(synchronize_session=False)
    )
    await db.commit()

    return AcceptAnswerOut(accepted_answer_id=body.answer_id)


@router.put("/{question_id}", response_model=QuestionOut)
async def update_question(
        question_id: UUID,
        payload: QuestionCreateIn,
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db)):
    """update (question by it's id) request handler"""
    # 1. load + validate (ownership first, so a stranger gets 403 before any 400)
    question = await load_owned(
        db=db, model=Question,
        obj_id=question_id,
        user=user,
        kind="question")

    title, body, tags, attachment_ids = clean_question_fields(
        title=payload.title,
        body=payload.body,
        tags=payload.tags,
        attachment_ids=payload.attachment_ids)

    question.title = title
    question.body = body
    question.tags = tags

    await screen_and_stage(
        db=db,
        kind="question",
        text=f"{title}\n\n{body}",
        obj=question,
        editing=True,
        question_author_id=question.author_id,
    )

    # 3. finish
    await files.bind_attachments(
        db,
        attachment_ids=attachment_ids,
        parent_type="question",
        parent_id=question.id,
        user=user,
    )
    await db.commit()
    await db.refresh(question)
    return await build_question_out(db, question, user)


@router.delete("/{question_id}", status_code=204)
async def update_question(
        question_id: UUID,
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db)):
    """delete (question by it's id) request handler"""
    question = await load_owned(db, Question, question_id, user, "question")
    answer_ids = list(
        (await db.execute(select(Answer.id).where(Answer.question_id == question_id)))
        .scalars()
        .all()
    )

    # one transaction, in this order
    # the accepted_answer_id FK has no ON DELETE SET NULL in the real DB, clear it by hand
    await db.execute(
        update(Question)
        .where(Question.id == question_id)
        .values(accepted_answer_id=None)
    )

    # comments and votes for the question and all its answers
    #     ASSUMED signature: (db, target_type, ids)
    await delete_comments_for(db, "question", [question_id])
    await delete_comments_for(db, "answer", answer_ids)
    await delete_votes_for(db, "question", [question_id])
    await delete_votes_for(db, "answer", answer_ids)

    # attachment rows (stub returns []), keep the paths for after the commit
    paths = []
    paths += await delete_attachments_for(db, "question", [question_id])
    paths += await delete_attachments_for(db, "answer", answer_ids)

    # delete the question; answers go via the real ON DELETE CASCADE on answers.question_id.
    #     Core statement, not db.delete(obj), which would lazy-load relationships in async.
    await db.execute(delete(Question).where(Question.id == question_id))
    await db.commit()

    # file cleanup only after the commit, so a failed commit never orphans DB rows from files.
    for path in paths:
        try:
            delete_file(path)
        except Exception:
            logger.exception("Failed to delete file %s", path)

    return Response(status_code=204)


@router.get("", response_model=QuestionPage)
async def list_questions(
    sort: Literal["newest", "votes", "unanswered"] = "newest",
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    viewer: User | None = Depends(get_optional_user),  # None when logged out
):
    """get (question list into QuestionPage as QuestionListItem) request handler"""
    items, total = await list_question_cards(
        db,
        viewer=viewer,
        status="unanswered" if sort == "unanswered" else None,
        sort="votes" if sort == "votes" else "newest",
        page=page,
        limit=limit,
    )
    return QuestionPage(items=items, total=total, page=page, limit=limit)


@router.get("/{question_id}", response_model=QuestionOut)
async def get_question_endpoint(
    question_id: UUID,
    viewer: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db)
):
    """get (single question by id) request handler"""
    question = await load_viewable_question(db=db, question_id=question_id, viewer=viewer)
    await db.scalar(
        update(Question)
        .where(Question.id == question.id)
        .values(
            view_count=Question.view_count + 1,
            updated_at=Question.updated_at,
        )
        .returning(Question.view_count)
        .execution_options(synchronize_session=False)
    )
    await db.refresh(question, ["view_count"])
    result = await build_question_out(db=db, question=question, user=viewer)
    await db.commit()
    return result


@ router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
async def create_question_endpoint(
    raw_payload: QuestionCreateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """post request handler"""
    currUser = current_user
    title, body, tags, attachment_ids = clean_question_fields(
        title=raw_payload.title,
        body=raw_payload.body,
        tags=raw_payload.tags,
        attachment_ids=raw_payload.attachment_ids)

    new_question = Question(
        title=title,
        body=body,
        tags=tags,
        author=current_user)

    db.add(new_question)
    await db.flush()

    text_to_screen = f"{title}\n\n{body}"
    await screen_and_stage(db=db, kind="question", text=text_to_screen, obj=new_question)

    await files.bind_attachments(
        db,
        attachment_ids=attachment_ids,
        parent_type="question",
        parent_id=new_question.id,
        user=current_user,
    )

    await db.commit()
    await db.refresh(new_question)

    return await build_question_out(
        db=db,
        question=new_question,
        user=currUser)
