"""SA-72 — Report of the equivalence request and decision of the academic manager.

One report per request: it points at the latest pre-analysis (SA-71) and holds the state
« à examiner » (to_review), « validé » (validated) or « refusé » (refused), with who decided,
when and why. The requests already analysed get their report, to be examined.

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "equivalence_reports",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(20), server_default="to_review", nullable=False),
        sa.Column("decided_by", sa.Uuid()),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decision_comment", sa.Text()),
        *(
            sa.Column(
                name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
            )
            for name in ("created_at", "updated_at")
        ),
        sa.CheckConstraint(
            "status IN ('to_review', 'validated', 'refused')",
            name=op.f("ck_equivalence_reports_status"),
        ),
        sa.CheckConstraint(
            "(status = 'to_review') = (decided_at IS NULL)",
            name=op.f("ck_equivalence_reports_decided_at"),
        ),
        sa.CheckConstraint(
            "status <> 'refused' OR decision_comment IS NOT NULL",
            name=op.f("ck_equivalence_reports_reason"),
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["equivalence_requests.id"],
            name=op.f("fk_equivalence_reports_request_id_equivalence_requests"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["equivalence_analyses.id"],
            name=op.f("fk_equivalence_reports_analysis_id_equivalence_analyses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["users.id"],
            name=op.f("fk_equivalence_reports_decided_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_equivalence_reports")),
        sa.UniqueConstraint("request_id", name=op.f("uq_equivalence_reports_request_id")),
    )
    for column in ("analysis_id", "decided_by"):
        op.create_index(op.f(f"ix_equivalence_reports_{column}"), "equivalence_reports", [column])

    # Requests analysed before SA-72: a report on their latest pre-analysis, to be examined.
    op.execute(
        """
        INSERT INTO equivalence_reports (request_id, analysis_id)
        SELECT DISTINCT ON (request_id) request_id, id
          FROM equivalence_analyses
         ORDER BY request_id, created_at DESC, id
        """
    )


def downgrade() -> None:
    op.drop_table("equivalence_reports")
