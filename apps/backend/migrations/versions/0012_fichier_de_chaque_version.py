"""fichier de chaque version

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-01

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """The file each synchronisation indexes, so a citation can open the exact cited version.

    Files are never overwritten (SA-42); until now only the latest one was recorded. Existing
    synchronisations get the document's current file when no later version was requested.
    """
    op.add_column("document_syncs", sa.Column("source_uri", sa.String(500), nullable=True))
    op.execute(
        "UPDATE document_syncs s SET source_uri = d.source_uri FROM documents d"
        " WHERE s.document_id = d.id AND NOT EXISTS ("
        "   SELECT 1 FROM document_syncs later"
        "   WHERE later.document_id = s.document_id"
        "     AND later.document_version > s.document_version)"
    )


def downgrade() -> None:
    op.drop_column("document_syncs", "source_uri")
