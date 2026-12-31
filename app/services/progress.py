"""How a candidate's scores develop from one interview to the next."""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.clock import Clock
from app.models import Account, Answer, Evaluation, Interview, InterviewStatus, Question
from app.services.scoring import CURRENT_RUBRIC_VERSION, RUBRICS
from app.services.usage import day_start, interviews_left

LATEST = 30


def get_progress(db: Session, clock: Clock, owner: Account) -> dict:
    categories = [
        func.avg(getattr(Evaluation, name)).label(name) for name in RUBRICS[CURRENT_RUBRIC_VERSION]
    ]
    rows = db.execute(
        select(
            Interview.id,
            Interview.role,
            Interview.created_at,
            Interview.overall_score,
            *categories,
        )
        .join(Interview.questions)
        .join(Question.answer)
        .join(Answer.evaluation)
        .where(
            Interview.account_id == owner.id,
            Interview.status == InterviewStatus.COMPLETED,
            # Scores from different rubrics are not comparable, so they never share a chart.
            Interview.rubric_version == CURRENT_RUBRIC_VERSION,
            Interview.overall_score.is_not(None),
        )
        .group_by(Interview.id)
        .order_by(Interview.id.desc())
        .limit(LATEST)
    )
    scored = [row._asdict() for row in rows]
    now = clock()
    return {
        "scored": scored[::-1],
        "interviews_left_today": interviews_left(db, now, owner),
        "new_day_at": day_start(now) + timedelta(days=1),
    }
