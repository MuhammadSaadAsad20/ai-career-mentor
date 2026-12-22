"""Print every saved interview."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import Interview

with Session(get_engine()) as db:
    for interview in db.scalars(select(Interview).order_by(Interview.id)):
        print("\n--------------------------------")
        print("ID:", interview.id)
        print("Candidate:", interview.candidate_name)
        print("Role:", interview.role)
        print("Status:", interview.status)
        if interview.legacy_score is not None:
            print("Legacy score:", interview.legacy_score)
        else:
            print("Overall score:", interview.overall_score)

        for question in interview.questions:
            print(f"  Q{question.question_number}: {question.question_text}")
            if question.answer is None:
                print("  Skipped" if question.skipped else "  No answer yet")
                continue
            print("  Answer:", question.answer.answer_text[:100])
            evaluation = question.answer.evaluation
            print("  Score:", evaluation.score if evaluation else "pending")
