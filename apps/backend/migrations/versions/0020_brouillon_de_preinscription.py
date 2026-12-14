"""SA-74 — Pre-registration draft: an application can be saved incomplete, then submitted.

A BROUILLON application may still miss its programme, campaign and consent; the check
constraint makes them mandatory as soon as it leaves the draft state (PREINSCRIT and after).
A candidate keeps at most one draft. The SA-13 identity and consent triggers now skip drafts.
New candidate data asked by the form: birth date and city (candidates), bac year (profiles).

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels = None
depends_on = None

REQUIRED_AFTER_DRAFT = ("program_id", "campaign_id", "consent_id")

# Same checks as SA-13 (0002), drafts excepted.
CONSENT_CHECK = """
CREATE OR REPLACE FUNCTION check_application_consent() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status <> 'BROUILLON' AND NOT EXISTS (
        SELECT 1 FROM consents c
        WHERE c.id = NEW.consent_id AND c.candidate_id = NEW.candidate_id
          AND c.withdrawn_at IS NULL) THEN
        RAISE EXCEPTION 'RM-03 : consentement absent, retiré ou d''un autre candidat'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
"""
IDENTITY_CHECK = """
CREATE OR REPLACE FUNCTION check_application_identity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status <> 'BROUILLON' AND EXISTS (
        SELECT 1 FROM candidates
        WHERE id = NEW.candidate_id AND (first_name IS NULL OR last_name IS NULL)) THEN
        RAISE EXCEPTION 'Nom et prénom du candidat obligatoires pour créer un dossier'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
"""
CANDIDATE_CHECK = """
CREATE OR REPLACE FUNCTION check_candidate_identity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.first_name IS NULL OR NEW.last_name IS NULL)
       AND EXISTS (SELECT 1 FROM applications a
                   WHERE a.candidate_id = NEW.id AND a.status <> 'BROUILLON')
       AND EXISTS (SELECT 1 FROM consents c
                   WHERE c.candidate_id = NEW.id AND c.withdrawn_at IS NULL)
    THEN
        RAISE EXCEPTION 'Nom et prénom obligatoires tant que le dossier existe et que le consentement est actif'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
"""

# Original SA-13 functions, restored by the downgrade.
OLD_CONSENT_CHECK = """
CREATE OR REPLACE FUNCTION check_application_consent() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM consents c
                   WHERE c.id = NEW.consent_id AND c.candidate_id = NEW.candidate_id
                     AND c.withdrawn_at IS NULL) THEN
        RAISE EXCEPTION 'RM-03 : consentement absent, retiré ou d''un autre candidat'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
"""
OLD_IDENTITY_CHECK = """
CREATE OR REPLACE FUNCTION check_application_identity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM candidates
               WHERE id = NEW.candidate_id AND (first_name IS NULL OR last_name IS NULL)) THEN
        RAISE EXCEPTION 'Nom et prénom du candidat obligatoires pour créer un dossier'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
"""
OLD_CANDIDATE_CHECK = """
CREATE OR REPLACE FUNCTION check_candidate_identity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.first_name IS NULL OR NEW.last_name IS NULL)
       AND EXISTS (SELECT 1 FROM applications a WHERE a.candidate_id = NEW.id)
       AND EXISTS (SELECT 1 FROM consents c WHERE c.candidate_id = NEW.id AND c.withdrawn_at IS NULL)
    THEN
        RAISE EXCEPTION 'Nom et prénom obligatoires tant que le dossier existe et que le consentement est actif'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
"""


def _triggers(columns: str) -> None:
    """Recreate both application triggers so that they also fire on the given columns."""
    op.execute("DROP TRIGGER applications_check_consent ON applications")
    op.execute(
        f"""
        CREATE TRIGGER applications_check_consent
        BEFORE INSERT OR UPDATE OF candidate_id, consent_id{columns} ON applications
        FOR EACH ROW EXECUTE FUNCTION check_application_consent()
        """
    )
    op.execute("DROP TRIGGER applications_check_identity ON applications")
    op.execute(
        f"""
        CREATE TRIGGER applications_check_identity
        BEFORE INSERT OR UPDATE OF candidate_id{columns} ON applications
        FOR EACH ROW EXECUTE FUNCTION check_application_identity()
        """
    )


def upgrade() -> None:
    # A new enum value cannot be used in the transaction that adds it.
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TYPE application_status ADD VALUE IF NOT EXISTS 'BROUILLON' BEFORE 'PREINSCRIT'"
        )

    op.add_column("candidates", sa.Column("birth_date", sa.Date()))
    op.add_column("candidates", sa.Column("city", sa.String(100)))
    op.add_column("profiles", sa.Column("bac_year", sa.SmallInteger()))
    op.create_check_constraint(
        op.f("ck_profiles_bac_year"), "profiles", "bac_year BETWEEN 1990 AND 2100"
    )

    op.add_column("applications", sa.Column("submitted_at", sa.DateTime(timezone=True)))
    # Applications created before SA-74 were submitted when they were created.
    op.execute("UPDATE applications SET submitted_at = created_at")
    for column in REQUIRED_AFTER_DRAFT:
        op.alter_column("applications", column, nullable=True)
    op.create_check_constraint(
        op.f("ck_applications_submitted"),
        "applications",
        "status = 'BROUILLON' OR (program_id IS NOT NULL AND campaign_id IS NOT NULL "
        "AND consent_id IS NOT NULL)",
    )
    op.create_index(
        "uq_applications_one_draft",
        "applications",
        ["candidate_id"],
        unique=True,
        postgresql_where=sa.text("status = 'BROUILLON'"),
    )

    op.execute(CONSENT_CHECK)
    op.execute(IDENTITY_CHECK)
    op.execute(CANDIDATE_CHECK)
    _triggers(", status")


def downgrade() -> None:
    _triggers("")
    op.execute(OLD_CANDIDATE_CHECK)
    op.execute(OLD_IDENTITY_CHECK)
    op.execute(OLD_CONSENT_CHECK)

    op.execute(
        "DELETE FROM state_transitions WHERE application_id IN "
        "(SELECT id FROM applications WHERE status = 'BROUILLON')"
    )
    op.execute("DELETE FROM applications WHERE status = 'BROUILLON'")
    op.drop_index("uq_applications_one_draft", "applications")
    op.drop_constraint(op.f("ck_applications_submitted"), "applications")
    for column in REQUIRED_AFTER_DRAFT:
        op.alter_column("applications", column, nullable=False)
    op.drop_column("applications", "submitted_at")

    op.drop_constraint(op.f("ck_profiles_bac_year"), "profiles")
    op.drop_column("profiles", "bac_year")
    op.drop_column("candidates", "city")
    op.drop_column("candidates", "birth_date")

    op.execute("ALTER TABLE applications ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TYPE application_status RENAME TO application_status_old")
    op.execute(
        "CREATE TYPE application_status AS ENUM ('PREINSCRIT', 'QCM_TERMINE', "
        "'ORIENTATION_VALIDEE', 'ENTRETIEN_PLANIFIE', 'ENTRETIEN_REALISE', 'COMPLEMENT_DEMANDE', "
        "'ADMIS', 'REFUSE', 'INSCRIT', 'ABANDONNE')"
    )
    op.execute(
        "ALTER TABLE applications ALTER COLUMN status "
        "TYPE application_status USING status::text::application_status"
    )
    op.execute("ALTER TABLE applications ALTER COLUMN status SET DEFAULT 'PREINSCRIT'")
    op.execute("DROP TYPE application_status_old")
