"""The interview workflow. See "Interview workflow" in docs/ARCHITECTURE.md."""

import logging

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.errors import ConflictError, LLMError, NotFoundError
from app.llm import QUESTIONS_PER_INTERVIEW, LLMClient
from app.models import (
    Answer,
    Difficulty,
    Evaluation,
    Interview,
    InterviewStatus,
    Question,
)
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
    *,
    candidate_name: str,
    role: str,
    experience: int,
    difficulty: Difficulty | None = None,
) -> Interview:
    level = determine_level(experience)
    difficulty = difficulty or suggest_difficulty(level)

    # Generate first: if this fails, there is nothing to clean up.
    questions = llm.generate_questions(role=role, level=level, difficulty=difficulty)
    questions = [text.strip() for text in questions if text.strip()]
    if len(questions) != QUESTIONS_PER_INTERVIEW:
        logger.warning("question_generation_rejected usable_questions=%d", len(questions))
        raise LLMError("The AI service did not return a full set of questions.")

    interview = Interview(
        candidate_name=candidate_name,
        role=role,
        experience=experience,
        level=level,
        difficulty=difficulty,
        status=InterviewStatus.IN_PROGRESS,
        rubric_version=CURRENT_RUBRIC_VERSION,
        questions=[
            Question(question_number=number, question_text=text)
            for number, text in enumerate(questions, start=1)
        ],
    )
    db.add(interview)
    db.commit()
    return get_interview(db, interview.id)


def list_interviews(db: Session, *, limit: int, offset: int) -> tuple[list[Interview], int]:
    total = db.scalar(select(func.count()).select_from(Interview))
    page = db.scalars(select(Interview).order_by(Interview.id.desc()).limit(limit).offset(offset))
    return list(page), total


def get_interview(db: Session, interview_id: int) -> Interview:
    interview = db.scalar(
        select(Interview)
        .where(Interview.id == interview_id)
        .options(WITH_QUESTIONS)
        # Always show what is in the database, not what this session loaded earlier.
        .execution_options(populate_existing=True)
    )
    if interview is None:
        raise NotFoundError("Interview not found.")
    return interview


def submit_answer(
    db: Session, llm: LLMClient, *, interview_id: int, question_id: int, answer_text: str
) -> Interview:
    interview = _lock_in_progress(db, interview_id)
    question = _find_question(interview, question_id)
    if question.skipped:
        raise ConflictError("This question was skipped.")
    if question.answer is not None:
        raise ConflictError("This question has already been answered. Answers are final.")

    # Saved before it is evaluated, so an LLM failure cannot lose it.
    question.answer = Answer(answer_text=answer_text)
    db.commit()

    try:
        _evaluate(db, llm, interview, question)
    except LLMError:
        # The answer is safe, so this is not an error for the candidate. It is left pending.
        logger.warning("evaluation_pending interview_id=%d question_id=%d", interview.id, question.id)
    return get_interview(db, interview_id)


def retry_evaluation(
    db: Session, llm: LLMClient, *, interview_id: int, question_id: int
) -> Interview:
    interview = get_interview(db, interview_id)
    _require_in_progress(interview)
    question = _find_question(interview, question_id)
    if question.answer is None:
        raise ConflictError("This question has not been answered.")
    if question.answer.evaluation is not None:
        raise ConflictError("This answer has already been evaluated.")
    db.commit()

    _evaluate(db, llm, interview, question)
    return get_interview(db, interview_id)


def end_interview(db: Session, interview_id: int) -> Interview:
    """End early. Unanswered questions are skipped; saved answers still get their evaluation."""
    interview = _lock_in_progress(db, interview_id)
    for question in interview.questions:
        if question.answer is None:
            question.skipped = True
    _finish_if_done(interview)
    db.commit()
    return interview


def cancel_interview(db: Session, interview_id: int) -> Interview:
    interview = _lock_in_progress(db, interview_id)
    interview.status = InterviewStatus.CANCELLED
    db.commit()
    return interview


def _evaluate(db: Session, llm: LLMClient, interview: Interview, question: Question) -> None:
    """Assess a saved answer. No transaction is open while the LLM is working."""
    assessment = llm.evaluate_answer(
        role=interview.role,
        question=question.question_text,
        answer=question.answer.answer_text,
    )

    # The interview may have been ended, cancelled or evaluated by another request meanwhile.
    interview = _lock(db, interview.id)
    if interview.status != InterviewStatus.IN_PROGRESS:
        db.rollback()
        return
    answer = _find_question(interview, question.id).answer
    if answer.evaluation is not None:
        db.rollback()
        return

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


def _lock(db: Session, interview_id: int) -> Interview:
    """Take the write lock, then read, so two requests cannot act on the same old state.

    An UPDATE that changes nothing is used because SQLite has no SELECT ... FOR UPDATE.
    """
    db.execute(
        update(Interview)
        .where(Interview.id == interview_id)
        .values(status=Interview.status)
        .execution_options(synchronize_session=False)
    )
    return get_interview(db, interview_id)


def _lock_in_progress(db: Session, interview_id: int) -> Interview:
    interview = _lock(db, interview_id)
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
