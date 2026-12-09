"""SA-93 — Each official document has a category (règlement, frais, calendrier...).

Existing documents are put in "autre": a manager reclassifies them from the documents page.

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels = None
depends_on = None

# The same list as DOCUMENT_CATEGORIES in app/models/documents.py.
CATEGORIES = ("reglement", "fiche_formation", "frais", "calendrier", "admission", "faq", "autre")


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("category", sa.String(30), server_default="autre", nullable=False),
    )
    allowed = ", ".join(f"'{value}'" for value in CATEGORIES)
    op.create_check_constraint(
        op.f("ck_documents_category"), "documents", f"category IN ({allowed})"
    )
    op.create_index(op.f("ix_documents_category"), "documents", ["category"])


def downgrade() -> None:
    op.drop_index(op.f("ix_documents_category"), "documents")
    op.drop_constraint(op.f("ck_documents_category"), "documents")
    op.drop_column("documents", "category")
