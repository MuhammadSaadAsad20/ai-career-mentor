from datetime import datetime, timezone

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.database import build_engine
from app.models import Base
from tests.databases import migrate, temporary_database

CREATED = datetime(2026, 9, 28, 12, 10, 47, 40235)


@pytest.fixture
def old_db():
    """The schema from before Alembic, with the same shapes of record as the owner's data."""
    with temporary_database() as url:
        migrate(url, "0001")
        engine = build_engine(url)
        with engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO interviews VALUES "
                    "(:id, 'Sam', 'Engineer', 1, 'Beginner', 'Basic', :score, :created)"
                ),
                [
                    {"id": id, "score": score, "created": CREATED}
                    for id, score in [(1, 8.5), (2, 4.6), (3, 8.5), (4, 0.0)]
                ],
            )
            db.execute(
                text(
                    "INSERT INTO questions (interview_id, question_number, question_text) "
                    "VALUES (:interview, :number, 'Why?')"
                ),
                [{"interview": i, "number": n} for i in (2, 4) for n in range(1, 6)],
            )
            db.execute(
                text(
                    "INSERT INTO answers VALUES (:id, :id, 'My answer', :score, 5, 6, 4, "
                    ":strengths, 'Be specific', 'Better')"
                ),
                [
                    {"id": id, "score": score, "strengths": "Clear\nCorrect"}
                    for id, score in enumerate((5, 3, 5, 6, 4), start=1)
                ],
            )
        yield url, engine
        engine.dispose()


def rows(engine, query):
    with engine.connect() as db:
        return [tuple(row) for row in db.execute(text(query))]


def test_existing_interviews_survive(old_db):
    url, engine = old_db
    migrate(url, "0005")

    created = CREATED.replace(tzinfo=timezone.utc)
    assert rows(
        engine,
        "SELECT id, status, rubric_version, overall_score, legacy_score, created_at "
        "FROM interviews ORDER BY id",
    ) == [
        (1, "completed", None, None, 8.5, created),
        (2, "completed", None, None, 4.6, created),
        (3, "completed", None, None, 8.5, created),
        (4, "in_progress", 1, None, None, created),
    ]
    assert rows(engine, "SELECT count(*) FROM questions WHERE NOT skipped") == [(10,)]
    assert rows(engine, "SELECT DISTINCT answer_text FROM answers") == [("My answer",)]
    assert rows(
        engine,
        "SELECT answer_id, score, technical_correctness, relevance, completeness, depth, "
        "strengths, improvements, better_answer FROM evaluations WHERE answer_id = 4",
    ) == [(4, 6.0, 5, 6, 4, None, ["Clear", "Correct"], ["Be specific"], "Better")]
    assert rows(engine, "SELECT count(*) FROM evaluations") == [(5,)]


def test_interviews_without_an_owner_stop_the_migration(old_db):
    """The import gives old interviews an owner. Until then, nobody may guess or delete them."""
    url, engine = old_db
    migrate(url, "0005")
    with pytest.raises(RuntimeError, match="4 interviews have no owner"):
        migrate(url, "head")
    assert rows(engine, "SELECT version_num FROM alembic_version") == [("0005",)]
    assert rows(engine, "SELECT count(*) FROM interviews") == [(4,)]


def test_a_failed_migration_changes_nothing(old_db):
    url, engine = old_db
    with engine.begin() as db:
        # Two answers to one question break a unique constraint in the migration's last step.
        db.execute(text("UPDATE answers SET question_id = 1 WHERE id = 2"))

    def snapshot():
        tables = sorted(inspect(engine).get_table_names())
        columns = "SELECT table_name, column_name, data_type, is_nullable " \
            "FROM information_schema.columns WHERE table_schema = 'public' ORDER BY 1, 2"
        return tables, rows(engine, columns), [
            rows(engine, f"SELECT * FROM {table} ORDER BY 1") for table in tables
        ]

    before = snapshot()
    with pytest.raises(IntegrityError):
        migrate(url, "0002")
    assert snapshot() == before


def test_models_match_the_migrations(engine):
    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []
