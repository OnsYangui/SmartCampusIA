"""Documents are reviewed before students see them.

Existing active documents stay visible, recorded as published "bulk": loaded without an
individual review. Nothing is recorded as confirmed by an institution.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("review_state", sa.String(20), server_default="pending", nullable=False),
    )
    op.add_column("documents", sa.Column("review_basis", sa.String(20)))
    op.add_column("documents", sa.Column("reviewed_by", sa.Uuid()))
    op.add_column("documents", sa.Column("reviewed_at", sa.DateTime(timezone=True)))
    op.add_column("documents", sa.Column("valid_from", sa.Date()))
    op.add_column("documents", sa.Column("review_due", sa.Date()))
    op.add_column("documents", sa.Column("institution_confirmed_on", sa.Date()))
    op.add_column("documents", sa.Column("institution_confirmed_by", sa.String(120)))
    op.create_foreign_key(
        op.f("fk_documents_reviewed_by_users"),
        "documents",
        "users",
        ["reviewed_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.execute(
        "UPDATE documents SET review_state = 'published', review_basis = 'bulk' "
        "WHERE status = 'active'"
    )
    op.create_check_constraint(
        op.f("ck_documents_review_state"),
        "documents",
        "review_state IN ('pending', 'approved', 'published', 'rejected')",
    )
    op.create_check_constraint(
        op.f("ck_documents_publication_basis"),
        "documents",
        "review_state <> 'published' OR review_basis IN ('bulk', 'admin')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_documents_publication_basis"), "documents")
    op.drop_constraint(op.f("ck_documents_review_state"), "documents")
    op.drop_constraint(op.f("fk_documents_reviewed_by_users"), "documents")
    for column in (
        "institution_confirmed_by",
        "institution_confirmed_on",
        "review_due",
        "valid_from",
        "reviewed_at",
        "reviewed_by",
        "review_basis",
        "review_state",
    ):
        op.drop_column("documents", column)
