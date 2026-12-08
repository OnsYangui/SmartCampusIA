"""recherche lexicale multilingue

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-01

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Accents and Arabic letter variants folded, Arabic diacritics and tatweel removed: "prépa" and
# "prepa", "إجازة" and "اجازة" give the same lexeme. translate() is immutable, so no extension.
FOLD = """
CREATE FUNCTION sc_fold(value text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
RETURN translate(
    lower(value),
    'àáâãäåçèéêëìíîïñòóôõöùúûüýÿœæأإآٱةى' || 'ـًٌٍَُِّْ',
    'aaaaaaceeeeiiiinooooouuuuyyoaااااهي'
)
"""
# The section title weighs A, the text D: a passage titled "Cycle préparatoire" ranks above one
# that only mentions the preparatory cycle in passing.
WEIGHTED = (
    "setweight(to_tsvector('simple'::regconfig, sc_fold(coalesce(section_title, ''))), 'A')"
    " || setweight(to_tsvector('simple'::regconfig, sc_fold(content)), 'D')"
)
PLAIN = "to_tsvector('simple'::regconfig, content)"


def _content_tsv(expression: str) -> None:
    op.drop_index("ix_document_fragments_content_tsv", table_name="document_fragments")
    op.drop_column("document_fragments", "content_tsv")
    op.execute(
        "ALTER TABLE document_fragments ADD COLUMN content_tsv tsvector"
        f" GENERATED ALWAYS AS ({expression}) STORED"
    )
    op.create_index(
        "ix_document_fragments_content_tsv",
        "document_fragments",
        ["content_tsv"],
        postgresql_using="gin",
    )


def upgrade() -> None:
    """Keyword search folds accents and Arabic spellings and weighs section titles (SA-53)."""
    op.execute(FOLD)
    _content_tsv(WEIGHTED)


def downgrade() -> None:
    _content_tsv(PLAIN)
    op.execute("DROP FUNCTION sc_fold(text)")
