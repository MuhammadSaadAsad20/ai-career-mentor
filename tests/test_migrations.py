import sqlite3

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.exc import IntegrityError

from app.models import Base
from tests.conftest import migrate

CREATED = "2026-09-28 12:10:47.040235"


@pytest.fixture
def old_db(tmp_path):
    """A database from before Alembic, with the same shapes of record as the real one."""
    path = tmp_path / "old.db"
    migrate(f"sqlite:///{path.as_posix()}", "0001")
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("DROP TABLE alembic_version")
    db.executemany(
        "INSERT INTO interviews VALUES (?, 'Sam', 'Engineer', 1, 'Beginner', 'Basic', ?, ?)",
        [(1, 8.5, CREATED), (2, 4.6, CREATED), (3, 8.5, CREATED), (4, 0.0, CREATED)],
    )
    for interview_id in (2, 4):
        for number in range(1, 6):
            db.execute(
                "INSERT INTO questions (interview_id, question_number, question_text) "
                "VALUES (?, ?, ?)",
                (interview_id, number, f"Question {number}?"),
            )
    db.executemany(
        "INSERT INTO answers VALUES (?, ?, 'My answer', ?, 5, 6, 4, ?, 'Be specific', 'Better')",
        [(n, n, score, "Clear\nCorrect") for n, score in enumerate((5, 3, 5, 6, 4), start=1)],
    )
    yield path, db
    db.close()


def test_existing_interviews_survive(old_db):
    path, db = old_db
    migrate(f"sqlite:///{path.as_posix()}", "head")

    assert db.execute(
        "SELECT id, status, rubric_version, overall_score, legacy_score, created_at "
        "FROM interviews ORDER BY id"
    ).fetchall() == [
        (1, "completed", None, None, 8.5, CREATED),
        (2, "completed", None, None, 4.6, CREATED),
        (3, "completed", None, None, 8.5, CREATED),
        (4, "in_progress", 1, None, None, CREATED),
    ]
    assert db.execute("SELECT count(*) FROM questions WHERE skipped = 0").fetchone() == (10,)
    assert db.execute("SELECT DISTINCT answer_text FROM answers").fetchall() == [("My answer",)]
    assert db.execute(
        "SELECT answer_id, score, technical_correctness, relevance, completeness, depth, "
        "strengths, improvements, better_answer FROM evaluations WHERE answer_id = 4"
    ).fetchall() == [
        (4, 6.0, 5, 6, 4, None, '["Clear", "Correct"]', '["Be specific"]', "Better")
    ]
    assert db.execute("SELECT count(*) FROM evaluations").fetchone() == (5,)
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_a_failed_migration_changes_nothing(old_db):
    path, db = old_db
    # Two answers to one question would break the new unique constraint, the very last step.
    db.execute("UPDATE answers SET question_id = 1 WHERE id = 2")
    before = list(db.iterdump())

    with pytest.raises(IntegrityError):
        migrate(f"sqlite:///{path.as_posix()}", "head")

    assert list(db.iterdump()) == before


def test_models_match_the_migrations(engine):
    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []
