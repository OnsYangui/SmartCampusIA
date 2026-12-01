"""un seul fragment courant par position

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-01

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Search sees one version of a document: two current fragments at a position is refused.

    Stale current fragments (archived document, older version) are first taken out of the search,
    as the indexing worker does (SA-50); nothing is deleted.
    """
    op.execute(
        "UPDATE document_fragments f SET is_current = false FROM documents d"
        " WHERE f.document_id = d.id AND f.is_current"
        " AND (d.status <> 'active' OR f.document_version <> d.version)"
    )
    op.create_index(
        "uq_document_fragments_current_position",
        "document_fragments",
        ["document_id", "position"],
        unique=True,
        postgresql_where="is_current",
    )


def downgrade() -> None:
    op.drop_index("uq_document_fragments_current_position", table_name="document_fragments")
