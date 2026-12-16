"""SA-76 — Démarche en cours dans le chat (préinscription ou rendez-vous d'entretien).

- conversations.agent_procedure : ce que l'agent a déjà recueilli pour la démarche en cours,
  et la question qu'il vient de poser. Rien n'est enregistré dans le dossier avant la
  confirmation explicite du candidat (SA-63).

Revision ID: 0029
Revises: 0028
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("agent_procedure", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "agent_procedure")
