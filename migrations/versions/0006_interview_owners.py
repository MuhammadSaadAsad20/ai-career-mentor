"""Every interview belongs to an account.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # There is no way to know whose they are, and guessing could show them to the wrong person.
    count = op.get_bind().scalar(sa.text("SELECT count(*) FROM interviews"))
    if count:
        raise RuntimeError(
            f"{count} interviews have no owner, so this migration stopped without changing "
            "anything. Move or delete them first."
        )

    op.add_column("interviews", sa.Column("account_id", sa.Integer(), nullable=False))
    op.create_foreign_key(
        "fk_interviews_account",
        "interviews",
        "accounts",
        ["account_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_interviews_account_id", "interviews", ["account_id"])


def downgrade() -> None:
    op.drop_column("interviews", "account_id")
