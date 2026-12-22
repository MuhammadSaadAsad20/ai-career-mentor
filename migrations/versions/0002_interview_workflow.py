"""Interview status, separate evaluations, and legacy scores.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

LEGACY_COLUMNS = (
    "score",
    "technical_correctness",
    "relevance",
    "completeness",
    "strengths",
    "improvements",
    "better_answer",
)


def upgrade() -> None:
    db = op.get_bind()

    evaluations = op.create_table(
        "evaluations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("answer_id", sa.Integer(), sa.ForeignKey("answers.id"), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("technical_correctness", sa.Integer(), nullable=False),
        sa.Column("completeness", sa.Integer(), nullable=False),
        sa.Column("relevance", sa.Integer(), nullable=False),
        sa.Column("depth", sa.Integer(), nullable=True),
        sa.Column("clarity", sa.Integer(), nullable=True),
        sa.Column("evaluator_certainty", sa.String(), nullable=True),
        sa.Column("strengths", sa.JSON(), nullable=False),
        sa.Column("improvements", sa.JSON(), nullable=False),
        sa.Column("better_answer", sa.Text(), nullable=False),
        sa.UniqueConstraint("answer_id", name="uq_evaluations_answer"),
    )

    # Copy the evaluations out of the answers table. Lists used to be stored one item per line.
    old_answers = sa.table("answers", sa.column("id"), *map(sa.column, LEGACY_COLUMNS))
    for row in db.execute(sa.select(old_answers)).mappings().all():
        values = {name: row[name] for name in LEGACY_COLUMNS}
        values["strengths"] = [line for line in row["strengths"].split("\n") if line.strip()]
        values["improvements"] = [line for line in row["improvements"].split("\n") if line.strip()]
        db.execute(evaluations.insert().values(answer_id=row["id"], **values))

    with op.batch_alter_table("interviews") as table:
        table.add_column(sa.Column("status", sa.String(), nullable=True))
        table.add_column(sa.Column("rubric_version", sa.Integer(), nullable=True))
        table.add_column(sa.Column("legacy_score", sa.Float(), nullable=True))
        table.alter_column("overall_score", existing_type=sa.Float(), nullable=True)

    # Questions without a single answer mean the interview never started, and its 0.0 was only a
    # placeholder. Everything else, including the early records that have a score but no
    # questions, finished before rubric version 1.
    unanswered = """
        EXISTS (SELECT 1 FROM questions q WHERE q.interview_id = interviews.id)
        AND NOT EXISTS (
            SELECT 1 FROM questions q JOIN answers a ON a.question_id = q.id
            WHERE q.interview_id = interviews.id
        )
    """
    db.execute(
        sa.text(
            "UPDATE interviews SET status = 'in_progress', rubric_version = 1, "
            f"overall_score = NULL WHERE {unanswered}"
        )
    )
    db.execute(
        sa.text(
            "UPDATE interviews SET status = 'completed', legacy_score = overall_score, "
            "overall_score = NULL WHERE status IS NULL"
        )
    )

    with op.batch_alter_table("interviews") as table:
        table.alter_column("status", existing_type=sa.String(), nullable=False)

    # The two unique constraints fail, and undo the whole migration, if old data breaks them.
    with op.batch_alter_table("questions") as table:
        table.add_column(
            sa.Column("skipped", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        table.create_unique_constraint(
            "uq_questions_interview_number", ["interview_id", "question_number"]
        )

    with op.batch_alter_table("answers") as table:
        for name in LEGACY_COLUMNS:
            table.drop_column(name)
        table.create_unique_constraint("uq_answers_question", ["question_id"])


def downgrade() -> None:
    raise NotImplementedError("The old schema cannot hold the new data. Restore a backup instead.")
