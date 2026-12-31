from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.models import InterviewStatus
from app.routes.dependencies import Db, Llm, Now
from app.routes.session import CurrentAccount, require_account
from app.schemas import (
    AnswerCreate,
    ErrorResponse,
    InterviewCreate,
    InterviewDetail,
    InterviewPage,
    Progress,
    SearchText,
)
from app.services import interviews as service
from app.services.progress import get_progress

router = APIRouter(
    prefix="/interviews",
    tags=["interviews"],
    # Every endpoint here needs a login, even one that forgets to ask for the owner.
    dependencies=[Depends(require_account)],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)

# PostgreSQL's integer IDs cannot be larger, and it would raise instead of finding nothing.
Id = Annotated[int, Path(ge=1, le=2**31 - 1)]

NOT_FOUND = {404: {"model": ErrorResponse}}
CONFLICT = {409: {"model": ErrorResponse}}
LLM_FAILED = {502: {"model": ErrorResponse}}
DAILY_LIMIT = {429: {"model": ErrorResponse}}
CAP_REACHED = {503: {"model": ErrorResponse}}


@router.post(
    "",
    response_model=InterviewDetail,
    status_code=status.HTTP_201_CREATED,
    responses=DAILY_LIMIT | LLM_FAILED | CAP_REACHED,
)
def create_interview(body: InterviewCreate, owner: CurrentAccount, db: Db, llm: Llm, clock: Now):
    return service.create_interview(db, llm, clock, owner, **body.model_dump())


@router.get("", response_model=InterviewPage)
def list_interviews(
    owner: CurrentAccount,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
    status: InterviewStatus | None = None,
    role: Annotated[SearchText | None, Query(description="Part of the role's name")] = None,
):
    items, total = service.list_interviews(
        db, owner, limit=limit, offset=offset, status=status, role=role
    )
    return {"items": items, "total": total, "limit": limit, "offset": offset}


# Before the next one, which would take "progress" for an ID.
@router.get("/progress", response_model=Progress)
def interview_progress(owner: CurrentAccount, db: Db, clock: Now):
    """Scores of the latest interviews for charts, and how many more can start today."""
    return get_progress(db, clock, owner)


@router.get("/{interview_id}", response_model=InterviewDetail, responses=NOT_FOUND)
def get_interview(interview_id: Id, owner: CurrentAccount, db: Db):
    return service.get_interview(db, owner, interview_id)


@router.post(
    "/{interview_id}/questions/{question_id}/answer",
    response_model=InterviewDetail,
    status_code=status.HTTP_201_CREATED,
    responses=NOT_FOUND | CONFLICT,
)
def submit_answer(
    interview_id: Id,
    question_id: Id,
    body: AnswerCreate,
    owner: CurrentAccount,
    db: Db,
    llm: Llm,
    clock: Now,
):
    """Save a final answer and evaluate it.

    If the evaluation fails, the answer is still saved and the question's status is
    `pending_evaluation`.
    """
    return service.submit_answer(
        db,
        llm,
        clock,
        owner,
        interview_id=interview_id,
        question_id=question_id,
        answer_text=body.answer_text,
    )


@router.post(
    "/{interview_id}/questions/{question_id}/evaluation",
    response_model=InterviewDetail,
    responses=NOT_FOUND | CONFLICT | DAILY_LIMIT | LLM_FAILED,
)
def retry_evaluation(
    interview_id: Id, question_id: Id, owner: CurrentAccount, db: Db, llm: Llm, clock: Now
):
    """Retry a pending evaluation."""
    return service.retry_evaluation(
        db, llm, clock, owner, interview_id=interview_id, question_id=question_id
    )


@router.post(
    "/{interview_id}/end", response_model=InterviewDetail, responses=NOT_FOUND | CONFLICT
)
def end_interview(interview_id: Id, owner: CurrentAccount, db: Db):
    """End early, skipping unanswered questions.

    If an evaluation is pending, the interview completes when that evaluation succeeds.
    If nothing was answered, the interview is cancelled.
    """
    return service.end_interview(db, owner, interview_id)


@router.post(
    "/{interview_id}/cancel", response_model=InterviewDetail, responses=NOT_FOUND | CONFLICT
)
def cancel_interview(interview_id: Id, owner: CurrentAccount, db: Db):
    """Discard the interview. It will have no score."""
    return service.cancel_interview(db, owner, interview_id)


@router.delete("/{interview_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def delete_interview(interview_id: Id, owner: CurrentAccount, db: Db):
    """Delete the interview for good, with its answers and feedback. Works in any status."""
    service.delete_interview(db, owner, interview_id)
