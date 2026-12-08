"""T22 et T23 : validité et responsable d'un document ; établissement d'une trace du chat.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("valid_until", sa.Date()))
    op.add_column("documents", sa.Column("owner", sa.String(120)))
    op.add_column("chat_traces", sa.Column("institution_id", sa.Uuid()))
    op.create_foreign_key(
        op.f("fk_chat_traces_institution_id_institutions"),
        "chat_traces",
        "institutions",
        ["institution_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_column("chat_traces", "institution_id")
    op.drop_column("documents", "owner")
    op.drop_column("documents", "valid_until")
