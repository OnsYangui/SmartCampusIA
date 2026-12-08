"""Students keep the published version while a replacement is reviewed.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("published_version", sa.Integer()))
    op.execute(
        "UPDATE documents SET published_version = version "
        "WHERE review_state = 'published' AND version > 0"
    )
    op.drop_constraint(op.f("ck_documents_publication_basis"), "documents")
    op.create_check_constraint(
        op.f("ck_documents_publication_basis"),
        "documents",
        "published_version IS NULL OR review_basis IN ('bulk', 'admin')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_documents_publication_basis"), "documents")
    # A document with a replacement under review had a published version: it is hidden again.
    op.create_check_constraint(
        op.f("ck_documents_publication_basis"),
        "documents",
        "review_state <> 'published' OR review_basis IN ('bulk', 'admin')",
    )
    op.drop_column("documents", "published_version")
