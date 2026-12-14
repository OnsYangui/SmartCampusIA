"""SA-96 — Publication status and validity dates for programs, specialties and subjects.

Like fees and admission conditions (SA-21), a program, a specialty or a subject is a draft until
it is published, and only published entries within their validity reach candidates. Existing
active rows are published from the day they were created; inactive ones are archived.

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels = None
depends_on = None

publication_status = postgresql.ENUM(
    "draft", "published", "archived", name="publication_status", create_type=False
)
TABLES = ("programs", "program_specialties", "subjects")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column("status", publication_status, server_default="draft", nullable=False),
        )
        op.add_column(table, sa.Column("valid_from", sa.Date()))
        op.add_column(table, sa.Column("valid_until", sa.Date()))
        op.execute(
            f"UPDATE {table} SET "
            "status = CASE WHEN is_active THEN 'published' ELSE 'archived' END::publication_status, "
            "valid_from = created_at::date"
        )
        op.create_check_constraint(
            op.f(f"ck_{table}_publication"),
            table,
            "status <> 'published' OR valid_from IS NOT NULL",
        )
        op.create_check_constraint(
            op.f(f"ck_{table}_validity"),
            table,
            "valid_until IS NULL OR (valid_from IS NOT NULL AND valid_until >= valid_from)",
        )
        op.create_index(op.f(f"ix_{table}_status"), table, ["status"])


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_index(op.f(f"ix_{table}_status"), table)
        op.drop_constraint(op.f(f"ck_{table}_validity"), table)
        op.drop_constraint(op.f(f"ck_{table}_publication"), table)
        op.drop_column(table, "valid_until")
        op.drop_column(table, "valid_from")
        op.drop_column(table, "status")
