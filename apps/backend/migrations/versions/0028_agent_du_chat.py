"""SA-62, SA-63, SA-66, SA-67 — Agent du chat : configuration, journal, confirmations, profil.

- agent_settings (SA-67) : outils métier et sources autorisés par le responsable.
- agent_tool_calls (SA-62, SA-63) : chaque outil demandé par l'agent et son issue.
- agent_confirmations (SA-63) : opération d'écriture en attente de la confirmation du candidat.
- conversations.orientation_profile (SA-66) : profil d'orientation donné au fil du chat.

Revision ID: 0028
Revises: 0027
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels = None
depends_on = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "agent_settings",
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("kind IN ('tool', 'source')", name=op.f("ck_agent_settings_kind")),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_agent_settings_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("kind", "code", name=op.f("pk_agent_settings")),
    )
    op.create_index(op.f("ix_agent_settings_updated_by"), "agent_settings", ["updated_by"])

    op.create_table(
        "agent_tool_calls",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("tool", sa.String(50), nullable=False),
        sa.Column("arguments", postgresql.JSONB(), nullable=False),
        sa.Column("arguments_hash", sa.String(64), nullable=False),
        sa.Column("outcome", sa.String(30), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_agent_tool_calls_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_tool_calls")),
    )
    op.create_index(
        "ix_agent_tool_calls_conversation_id_created_at",
        "agent_tool_calls",
        ["conversation_id", "created_at"],
    )

    op.create_table(
        "agent_confirmations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("tool", sa.String(50), nullable=False),
        sa.Column("arguments", postgresql.JSONB(), nullable=False),
        sa.Column("summary", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), server_default="en_attente", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('en_attente', 'confirmee', 'annulee', 'expiree')",
            name=op.f("ck_agent_confirmations_status"),
        ),
        sa.CheckConstraint(
            "(status = 'en_attente') = (decided_at IS NULL)",
            name=op.f("ck_agent_confirmations_decided_when_closed"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_agent_confirmations_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_confirmations")),
    )
    op.create_index(
        op.f("ix_agent_confirmations_conversation_id"), "agent_confirmations", ["conversation_id"]
    )

    op.add_column(
        "conversations", sa.Column("orientation_profile", postgresql.JSONB(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("conversations", "orientation_profile")
    op.drop_table("agent_confirmations")
    op.drop_table("agent_tool_calls")
    op.drop_table("agent_settings")
