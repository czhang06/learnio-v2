"""Add the setup a question shares with earlier ones, shown above it.

A quiz prints a code listing or scenario once, before the first question that
uses it; the later questions that use it too carry it here.

Revision ID: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    for table in ("questions", "draft_questions"):
        op.add_column(table, sa.Column("context", sa.Text))


def downgrade() -> None:
    for table in ("questions", "draft_questions"):
        op.drop_column(table, "context")
