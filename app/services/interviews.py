"""The interview workflow. See "Interview workflow" in docs/ARCHITECTURE.md.

Every function takes the owner, the account that is logged in, and finds only that account's
interviews. To everybody else, an interview looks as if it does not exist.
"""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.clock import Clock
from app.errors import ConflictError, LLMError, NotFoundError, NotLoggedInError
from app.llm import QUESTIONS_PER_INTERVIEW, LLMClient
from app.models import (
    Account,
    Answer,
    Difficulty,
    Evaluation,
    Interview,
    InterviewStatus,
    LLMUsage,
    Question,
    UsageState,
)
from app.services import usage as usage_service
from app.services.levels import determine_level, suggest_difficulty
from app.services.scoring import CURRENT_RUBRIC_VERSION, RUBRICS, score_answer, score_interview

logger = logging.getLogger(__name__)

WITH_QUESTIONS = (
    selectinload(Interview.questions)
    .selectinload(Question.answer)
    .selectinload(Answer.evaluation)
)


def create_interview(
    db: Session,
    llm: LLMClient,
    clock: Clock,
    owner: Account,
    *,
    role: str,
    experience: int,
    difficulty: Difficulty | None = None,
) -> Interview:
    level = determine_level(experience)
    difficulty = difficulty or suggest_difficulty(level)

    usage_service.require_budget(db, clock)
    usage = usage_service.reserve_interview(db, clock, owner)
    db.commit()

    # Generate first: if this fails, there is no interview to clean up.
    with usage_service.recording_failure(db, usage):
        reply = llm.generate_questions(role=role, level=level, difficulty=difficulty)
        questions = [text.strip() for text in reply.output if text.strip()]
        if len(questions) != QUESTIONS_PER_INTERVIEW:
            logger.warning("question_generation_rejected usable_questions=%d", len(questions))
            raise LLMError("The AI service did not return a full set of questions.", reply.tokens)

    account_exists = usage_service.lock_account(db, owner)
    usage_service.finish(usage, UsageState.SUCCEEDED, reply.tokens)
    if not account_exists:
        db.commit()
        raise NotLoggedInError("This account was deleted.")

    interview = Interview(
        account_id=owner.id,
        candidate_name=owner.name,
        role=role,
        experience=experience,
        level=level,
        difficulty=difficulty,
        status=InterviewStatus.IN_PROGRESS,
        rubric_version=CURRENT_RUBRIC_VERSION,
        # The same time as its place in the daily limit, even if midnight passed meanwhile.
        created_at=usage.created_at,
        questions=[
            Question(question_number=number, question_text=text)
            for number, text in enumerate(questions, start=1)
        ],
    )
    db.add(interview)
    db.commit()
    return get_interview(db, owner, interview.id)


def list_interviews(
    db: Session,
    owner: Account,
    *,
    limit: int,
    offset: int,
    status: InterviewStatus | None = None,
    role: str | None = None,
) -> tuple[list[Interview], int]:
    wanted = [Interview.account_id == owner.id]
    if status:
        wanted.append(Interview.status == status)
    if role:
        # Escaped, so that a % or _ in the search is an ordinary character.
        wanted.append(Interview.role.icontains(role, autoescape=True))
    total = db.scalar(select(func.count()).select_from(Interview).where(*wanted))
    page = db.scalars(
        select(Interview)
        .where(*wanted)
        .options(WITH_QUESTIONS)
        .order_by(Interview.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(page), total


def get_interview(db: Session, owner: Account, interview_id: int) -> Interview:
    interview = db.scalar(
        select(Interview)
        .where(Interview.id == interview_id, Interview.account_id == owner.id)
        .options(WITH_QUESTIONS)
        # Always show what is in the database, not what this session loaded earlier.
        .execution_options(populate_existing=True)
    )
    if interview is None:
        raise NotFoundError("Interview not found.")
    return interview


def submit_answer(
    db: Session,
    llm: LLMClient,
    clock: Clock,
    owner: Account,
    *,
    interview_id: int,
    question_id: int,
    answer_text: str,
) -> Interview:
    usage_service.lock_account(db, owner)
    interview = _lock_in_progress(db, owner, interview_id)
    question = _find_question(interview, question_id)
    if question.skipped:
        raise ConflictError("This question was skipped.")
    if question.answer is not None:
        raise ConflictError("This question has already been answered. Answers are final.")

    # Saved before it is evaluated, so an LLM failure cannot lose it.
    question.answer = Answer(answer_text=answer_text)
    db.flush()  # Gives the answer its ID.
    usage = usage_service.reserve_evaluation(db, clock, owner, question.answer)
    db.commit()

    try:
        _evaluate(db, llm, owner, interview, question, usage)
    except LLMError:
        # The answer is safe, so this is not an error for the candidate. It is left pending.
        logger.warning("evaluation_pending interview_id=%d question_id=%d", interview.id, question.id)
    return get_interview(db, owner, interview_id)


def retry_evaluation(
    db: Session,
    llm: LLMClient,
    clock: Clock,
    owner: Account,
    *,
    interview_id: int,
    question_id: int,
) -> Interview:
    usage_service.lock_account(db, owner)
    interview = _lock_in_progress(db, owner, interview_id)
    question = _find_question(interview, question_id)
    if question.answer is None:
        raise ConflictError("This question has not been answered.")
    if question.answer.evaluation is not None:
        raise ConflictError("This answer has already been evaluated.")
    usage = usage_service.reserve_evaluation(db, clock, owner, question.answer)
    db.commit()

    _evaluate(db, llm, owner, interview, question, usage)
    return get_interview(db, owner, interview_id)


def end_interview(db: Session, owner: Account, interview_id: int) -> Interview:
    """End early. Unanswered questions are skipped; saved answers still get their evaluation."""
    interview = _lock_in_progress(db, owner, interview_id)
    for question in interview.questions:
        if question.answer is None:
            question.skipped = True
    _finish_if_done(interview)
    db.commit()
    return interview


def cancel_interview(db: Session, owner: Account, interview_id: int) -> Interview:
    interview = _lock_in_progress(db, owner, interview_id)
    interview.status = InterviewStatus.CANCELLED
    db.commit()
    return interview


def delete_interview(db: Session, owner: Account, interview_id: int) -> None:
    """Delete the interview for good, with its questions, answers and evaluations.

    An evaluation that is still running finds the interview gone, and its result is discarded.
    """
    # Locked, so that no answer or evaluation can be added while it is being deleted.
    db.delete(_lock(db, owner, interview_id))
    db.commit()


def _evaluate(
    db: Session,
    llm: LLMClient,
    owner: Account,
    interview: Interview,
    question: Question,
    usage: LLMUsage,
) -> None:
    """Assess a saved answer. No transaction is open while the LLM is working."""
    with usage_service.recording_failure(db, usage):
        reply = llm.evaluate_answer(
            role=interview.role,
            question=question.question_text,
            answer=question.answer.answer_text,
        )

    # The interview may have been deleted, ended, cancelled or evaluated by another request
    # meanwhile. The call was paid for either way.
    try:
        interview = _lock(db, owner, interview.id)
    except NotFoundError:
        usage_service.finish(usage, UsageState.SUCCEEDED, reply.tokens)
        db.commit()
        raise
    usage_service.finish(usage, UsageState.SUCCEEDED, reply.tokens)
    answer = _find_question(interview, question.id).answer
    if interview.status != InterviewStatus.IN_PROGRESS or answer.evaluation is not None:
        db.commit()
        return

    assessment = reply.output

    category_scores = {
        name: getattr(assessment, name) for name in RUBRICS[interview.rubric_version]
    }
    answer.evaluation = Evaluation(
        score=score_answer(category_scores, interview.rubric_version),
        evaluator_certainty=assessment.evaluator_certainty,
        strengths=assessment.strengths,
        improvements=assessment.improvements,
        better_answer=assessment.better_answer,
        **category_scores,
    )
    _finish_if_done(interview)
    db.commit()


def _finish_if_done(interview: Interview) -> None:
    """Complete the interview once every question is evaluated or skipped."""
    scores = []
    for question in interview.questions:
        if question.skipped:
            continue
        if question.answer is None or question.answer.evaluation is None:
            return
        scores.append(question.answer.evaluation.score)

    if scores:
        interview.status = InterviewStatus.COMPLETED
        interview.overall_score = score_interview(scores)
    else:
        interview.status = InterviewStatus.CANCELLED


def _lock(db: Session, owner: Account, interview_id: int) -> Interview:
    """Lock the interview's row, then read, so two requests cannot act on the same old state.

    A second request waits here until the first one commits, and then sees its changes.
    """
    db.execute(
        select(Interview.id)
        .where(Interview.id == interview_id, Interview.account_id == owner.id)
        .with_for_update()
    )
    return get_interview(db, owner, interview_id)


def _lock_in_progress(db: Session, owner: Account, interview_id: int) -> Interview:
    interview = _lock(db, owner, interview_id)
    _require_in_progress(interview)
    return interview


def _require_in_progress(interview: Interview) -> None:
    if interview.status != InterviewStatus.IN_PROGRESS:
        raise ConflictError(f"This interview is already {interview.status}.")


def _find_question(interview: Interview, question_id: int) -> Question:
    for question in interview.questions:
        if question.id == question_id:
            return question
    raise NotFoundError("Question not found in this interview.")
