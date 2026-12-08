"""Master's programmes can be recorded in the catalogue.

Revision ID: 0015
Revises: 0014
"""

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE program_type ADD VALUE IF NOT EXISTS 'mastere' BEFORE 'autre'")


def downgrade() -> None:
    op.execute("UPDATE programs SET type = 'autre' WHERE type = 'mastere'")
    op.execute("ALTER TYPE program_type RENAME TO program_type_old")
    op.execute("CREATE TYPE program_type AS ENUM ('licence', 'prepa', 'ingenieur', 'autre')")
    op.execute(
        "ALTER TABLE programs ALTER COLUMN type TYPE program_type USING type::text::program_type"
    )
    op.execute("DROP TYPE program_type_old")
