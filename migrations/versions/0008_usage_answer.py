"""Record which answer an LLM call evaluated, to limit the attempts for each answer.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llm_usage", sa.Column("answer_id", sa.Integer()))
    op.create_foreign_key(
        "fk_llm_usage_answer", "llm_usage", "answers", ["answer_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_llm_usage_answer_id", "llm_usage", ["answer_id"])


def downgrade() -> None:
    op.drop_column("llm_usage", "answer_id")
