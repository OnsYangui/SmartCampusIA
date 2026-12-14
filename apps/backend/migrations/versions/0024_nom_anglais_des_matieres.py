"""SA-71 — English name of the official subjects.

A transcript written in English is compared with the English name of each subject: across
languages, bge-m3 scores short titles low ("Operating Systems" and "Système d'Exploitation").
The seed fills it from app/content (english_names).

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("subjects", sa.Column("name_en", sa.String(200), nullable=True))


def downgrade() -> None:
    op.drop_column("subjects", "name_en")
