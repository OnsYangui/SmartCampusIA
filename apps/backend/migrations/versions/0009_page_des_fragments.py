"""page des fragments

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-01

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Page of the source PDF each fragment comes from, so an answer can cite it (SA-44)."""
    op.add_column("document_fragments", sa.Column("page_number", sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f("ck_document_fragments_page_number"), "document_fragments", "page_number > 0"
    )


def downgrade() -> None:
    op.drop_column("document_fragments", "page_number")
