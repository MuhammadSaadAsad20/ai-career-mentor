"""Importing interviews from the old SQLite database, with sample data in its exact schema."""

import hashlib
import os
import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest
from sqlalchemy import text

from tests.conftest import log_in
from tests.databases import ROOT
from tests.test_accounts import SAM
from tests.test_accounts import URL as AUTH

URL = "/api/v1/interviews"
NEW = {"role": "Engineer", "experience": 3}
TABLES = ["interviews", "questions", "answers", "evaluations"]

SCHEMA = """
CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY);
CREATE TABLE interviews (
    id INTEGER NOT NULL PRIMARY KEY, candidate_name VARCHAR NOT NULL, role VARCHAR NOT NULL,
    experience INTEGER NOT NULL, level VARCHAR NOT NULL, difficulty VARCHAR NOT NULL,
    overall_score FLOAT, created_at DATETIME NOT NULL, status VARCHAR NOT NULL,
    rubric_version INTEGER, legacy_score FLOAT
);
CREATE TABLE questions (
    id INTEGER NOT NULL PRIMARY KEY, interview_id INTEGER NOT NULL REFERENCES interviews (id),
    question_number INTEGER NOT NULL, question_text TEXT NOT NULL,
    skipped BOOLEAN DEFAULT 0 NOT NULL
);
CREATE TABLE answers (
    id INTEGER NOT NULL PRIMARY KEY, question_id INTEGER NOT NULL REFERENCES questions (id),
    answer_text TEXT NOT NULL
);
CREATE TABLE evaluations (
    id INTEGER NOT NULL PRIMARY KEY, answer_id INTEGER NOT NULL REFERENCES answers (id),
    score FLOAT NOT NULL, technical_correctness INTEGER NOT NULL, completeness INTEGER NOT NULL,
    relevance INTEGER NOT NULL, depth INTEGER, clarity INTEGER, evaluator_certainty VARCHAR,
    strengths JSON NOT NULL, improvements JSON NOT NULL, better_answer TEXT NOT NULL
);
INSERT INTO alembic_version VALUES ('0002');
INSERT INTO interviews VALUES
    (1, 'Old Name', 'Tester', 0, 'Beginner', 'Basic', NULL, '2026-09-28 12:10:47.040235',
     'completed', NULL, 8.5),
    (3, 'Old Name', 'Développeur', 2, 'Intermediate', 'Medium', NULL, '2026-09-28 23:59:59.000000',
     'completed', NULL, 4.6),
    (7, 'Old Name', 'Engineer', 6, 'Advanced', 'Hard', NULL, '2026-10-01 00:00:00.000001',
     'in_progress', 1, NULL);
INSERT INTO questions VALUES
    (11, 3, 1, 'Why?', 0), (12, 3, 2, 'How?', 1), (21, 7, 1, 'First?', 0), (22, 7, 2, 'Second?', 0);
INSERT INTO answers VALUES (5, 11, 'Because é 漢字' || char(10) || 'and more');
INSERT INTO evaluations VALUES
    (9, 5, 4.6, 5, 4, 6, NULL, NULL, NULL, '["Clear", "Naïve"]', '[]', 'Better');
"""


@pytest.fixture
def old_file(tmp_path):
    path = tmp_path / "old interviews #1.db"  # Characters with a meaning in SQLite's file URIs.
    with closing(sqlite3.connect(path)) as db:
        db.executescript(SCHEMA)
    return path


@pytest.fixture
def change(old_file):
    def run(sql):
        with closing(sqlite3.connect(old_file)) as db:
            db.executescript(sql)

    return run


@pytest.fixture
def run_import(engine, old_file):
    def run(email=SAM["email"], file=old_file):
        return subprocess.run(
            [sys.executable, ROOT / "scripts" / "import_sqlite.py", file, email],
            env=os.environ | {"DATABASE_URL": engine.url.render_as_string(hide_password=False)},
            capture_output=True, text=True, encoding="utf-8",
        )

    return run


@pytest.fixture
def contents(engine):
    def read():
        with engine.connect() as db:
            return {
                table: db.execute(text(f"SELECT * FROM {table} ORDER BY id")).mappings().all()
                for table in TABLES
            }

    return read


def assert_refused(result, message, contents):
    assert result.returncode == 1
    assert message in result.stderr
    assert "Traceback" not in result.stderr
    assert contents() == {table: [] for table in TABLES}


def test_everything_is_copied_unchanged(candidate, run_import, old_file, contents):
    candidate("Sam")
    checksum = hashlib.sha256(old_file.read_bytes()).digest()
    result = run_import()
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "Imported 3 interviews.", "Imported 4 questions.", "Imported 1 answers.",
        "Imported 1 evaluations.", "Every record in PostgreSQL matches the original.",
    ]
    assert hashlib.sha256(old_file.read_bytes()).digest() == checksum

    # Compare in SQLite's own formats, independently of the import's conversions.
    copied = contents()
    with closing(sqlite3.connect(old_file)) as db:
        db.row_factory = sqlite3.Row
        for table in TABLES:
            old = [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY id")]
            new = [dict(row) for row in copied[table]]
            for row in new:
                row.pop("account_id", None)
                if table == "interviews":
                    assert row["created_at"].utcoffset().total_seconds() == 0
                    row["created_at"] = f"{row['created_at']:%Y-%m-%d %H:%M:%S.%f}"
                if table == "evaluations":
                    lists = row.pop("strengths"), row.pop("improvements")
                    assert lists == (["Clear", "Naïve"], [])
            for row in old:
                row.pop("strengths", None)
                row.pop("improvements", None)
            assert new == old


def test_the_owner_sees_and_resumes_them(candidate, run_import):
    sam, eve = candidate("Sam"), candidate("Eve")
    run_import(" SAM@example.com ")
    assert eve.get(URL).json()["total"] == 0
    assert [item["id"] for item in sam.get(URL).json()["items"]] == [7, 3, 1]
    old = sam.get(f"{URL}/3").json()
    assert (old["status"], old["legacy_score"], old["overall_score"]) == ("completed", 4.6, None)

    for question in (21, 22):
        answer = {"answer_text": "My answer"}
        body = sam.post(f"{URL}/7/questions/{question}/answer", json=answer).json()
    assert body["status"] == "completed"
    assert body["overall_score"] is not None


def test_new_interviews_get_unused_numbers_and_the_whole_daily_limit(candidate, run_import):
    sam = candidate("Sam")
    run_import()
    created = [sam.post(URL, json=NEW) for _ in range(4)]
    assert [response.status_code for response in created] == [201] * 3 + [429]
    assert [response.json()["id"] for response in created[:3]] == [8, 9, 10]
    assert created[0].json()["questions"][0]["id"] == 23


def test_numbers_that_were_already_used_are_not_used_again(candidate, run_import, engine):
    sam = candidate("Sam")
    with engine.begin() as db:
        db.execute(text("SELECT setval('interviews_id_seq', 50)"))
    run_import()
    assert sam.post(URL, json=NEW).json()["id"] == 51


def test_it_runs_only_once(candidate, run_import, contents):
    candidate("Sam")
    run_import()
    before = contents()
    result = run_import()
    assert result.returncode == 1
    assert "already contains interviews" in result.stderr
    assert contents() == before


def test_it_needs_a_confirmed_account(client, run_import, contents):
    assert_refused(run_import(), "no confirmed account", contents)
    client.post(f"{AUTH}/signup", json=SAM)
    assert_refused(run_import(), "no confirmed account", contents)


@pytest.mark.parametrize("sql,message", [
    # Each problem is in the last table, after everything else was copied.
    ("UPDATE evaluations SET answer_id = 999", "PostgreSQL refused a record"),
    ("UPDATE alembic_version SET version_num = '0001'", "not at revision 0002"),
    ("DROP TABLE evaluations", "cannot be read"),
])
def test_any_problem_leaves_postgresql_unchanged(
    candidate, change, run_import, contents, sql, message
):
    candidate("Sam")
    change(sql)
    assert_refused(run_import(), message, contents)


def test_a_missing_file_is_not_created(candidate, run_import, contents, tmp_path):
    candidate("Sam")
    assert_refused(run_import(file=tmp_path / "missing.db"), "There is no file", contents)
    assert not (tmp_path / "missing.db").exists()


def test_a_difference_after_copying_is_noticed(candidate, run_import, contents, engine):
    """A trigger stands in for anything that could change the data on its way in."""
    candidate("Sam")
    with engine.begin() as db:
        db.execute(text(
            "CREATE FUNCTION spoil() RETURNS trigger LANGUAGE plpgsql AS "
            "$$ BEGIN NEW.score := NEW.score + 0.1; RETURN NEW; END $$"
        ))
        db.execute(text(
            "CREATE TRIGGER spoil BEFORE INSERT ON evaluations "
            "FOR EACH ROW EXECUTE FUNCTION spoil()"
        ))
    try:
        assert_refused(run_import(), "evaluations differ from the originals", contents)
    finally:
        with engine.begin() as db:
            db.execute(text("DROP FUNCTION spoil CASCADE"))
