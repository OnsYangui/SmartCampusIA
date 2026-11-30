"""retirer le role direction

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-27

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCOPE = "ck_users_institution_scope"
SCOPE_RULE = "(role IN ('academic_manager', 'interview_manager')) = (institution_id IS NOT NULL)"


def _recreate_role_type(values: list[str]) -> None:
    labels = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint(op.f(SCOPE), "users", type_="check")
    op.execute("ALTER TYPE user_role RENAME TO user_role_old")
    op.execute(f"CREATE TYPE user_role AS ENUM ({labels})")
    op.execute("ALTER TABLE users ALTER COLUMN role TYPE user_role USING role::text::user_role")
    op.execute("DROP TYPE user_role_old")
    op.create_check_constraint(op.f(SCOPE), "users", SCOPE_RULE)


def upgrade() -> None:
    """Remove the management (direction) actor; referenced accounts block the migration."""
    op.execute("DELETE FROM users WHERE role = 'management'")
    _recreate_role_type(["candidate", "academic_manager", "interview_manager", "admin"])


def downgrade() -> None:
    """Restore the role value; the deleted accounts are not recreated."""
    _recreate_role_type(
        ["candidate", "academic_manager", "interview_manager", "management", "admin"]
    )
