"""Deleting an interview or account also deletes everything in it.

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

FOREIGN_KEYS = [
    ("questions", "interview_id", "interviews"),
    ("answers", "question_id", "questions"),
    ("evaluations", "answer_id", "answers"),
]


def replace_foreign_keys(ondelete: str | None) -> None:
    for table, column, parent in FOREIGN_KEYS:
        name = f"{table}_{column}_fkey"
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(name, table, parent, [column], ["id"], ondelete=ondelete)


def upgrade() -> None:
    replace_foreign_keys("CASCADE")


def downgrade() -> None:
    replace_foreign_keys(None)
