from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.clock import Clock, get_clock
from app.database import get_db
from app.llm import LLMClient, get_llm
from app.schemas import (
    AnswerCreate,
    ErrorResponse,
    InterviewCreate,
    InterviewDetail,
    InterviewPage,
)
from app.services import interviews as service

router = APIRouter(
    prefix="/interviews",
    tags=["interviews"],
    responses={422: {"model": ErrorResponse}},
)

Db = Annotated[Session, Depends(get_db)]
Llm = Annotated[LLMClient, Depends(get_llm)]
Now = Annotated[Clock, Depends(get_clock)]
# PostgreSQL's integer IDs cannot be larger, and it would raise instead of finding nothing.
Id = Annotated[int, Path(ge=1, le=2**31 - 1)]

NOT_FOUND = {404: {"model": ErrorResponse}}
CONFLICT = {409: {"model": ErrorResponse}}
LLM_FAILED = {502: {"model": ErrorResponse}}


@router.post(
    "", response_model=InterviewDetail, status_code=status.HTTP_201_CREATED, responses=LLM_FAILED
)
def create_interview(body: InterviewCreate, db: Db, llm: Llm, clock: Now):
    return service.create_interview(db, llm, clock, **body.model_dump())


@router.get("", response_model=InterviewPage)
def list_interviews(
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
):
    items, total = service.list_interviews(db, limit=limit, offset=offset)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/{interview_id}", response_model=InterviewDetail, responses=NOT_FOUND)
def get_interview(interview_id: Id, db: Db):
    return service.get_interview(db, interview_id)


@router.post(
    "/{interview_id}/questions/{question_id}/answer",
    response_model=InterviewDetail,
    status_code=status.HTTP_201_CREATED,
    responses=NOT_FOUND | CONFLICT,
)
def submit_answer(interview_id: Id, question_id: Id, body: AnswerCreate, db: Db, llm: Llm):
    """Save a final answer and evaluate it.

    If the evaluation fails, the answer is still saved and the question's status is
    `pending_evaluation`.
    """
    return service.submit_answer(
        db,
        llm,
        interview_id=interview_id,
        question_id=question_id,
        answer_text=body.answer_text,
    )


@router.post(
    "/{interview_id}/questions/{question_id}/evaluation",
    response_model=InterviewDetail,
    responses=NOT_FOUND | CONFLICT | LLM_FAILED,
)
def retry_evaluation(interview_id: Id, question_id: Id, db: Db, llm: Llm):
    """Retry a pending evaluation."""
    return service.retry_evaluation(db, llm, interview_id=interview_id, question_id=question_id)


@router.post(
    "/{interview_id}/end", response_model=InterviewDetail, responses=NOT_FOUND | CONFLICT
)
def end_interview(interview_id: Id, db: Db):
    """End early, skipping unanswered questions.

    If an evaluation is pending, the interview completes when that evaluation succeeds.
    If nothing was answered, the interview is cancelled.
    """
    return service.end_interview(db, interview_id)


@router.post(
    "/{interview_id}/cancel", response_model=InterviewDetail, responses=NOT_FOUND | CONFLICT
)
def cancel_interview(interview_id: Id, db: Db):
    """Discard the interview. It will have no score."""
    return service.cancel_interview(db, interview_id)
