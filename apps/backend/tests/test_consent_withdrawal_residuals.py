# ruff: noqa: F811, E501
"""E3-B2 — Données personnelles résiduelles effacées au retrait du consentement.

Effacé : ville et date de naissance, texte libre du profil, justification des recommandations,
synthèse du quiz, observations de rendez-vous, notifications en attente. Conservé faute de règle
décidée : entretiens (réponses, rapports), pièces d'équivalence et leurs fichiers, champs
statistiques (section et moyenne du bac, langue préférée, centres d'intérêt).
"""

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Connection, text

from app.core.security import Principal
from app.services import consent_withdrawal
from tests.factories import insert
from tests.test_consent_withdrawal import (  # noqa: F401  (fixtures)
    PASSWORD,
    conversation,
    enabled,
    member,
    one,
    session,
    sign_in,
    withdraw,
)
from tests.test_withdrawal import campaign  # noqa: F401  (fixture)

NAME = "Wafa"
REDACTED = consent_withdrawal.REDACTED_TEXT


def identified(conn, me) -> None:
    conn.execute(
        text(
            "UPDATE candidates SET city = 'Sfax', birth_date = '2005-04-03', phone = '20123456' WHERE id = :c"
        ),
        {"c": me["candidate"]},
    )


def residuals(conn: Connection, catalog, me, *, status: str = "PREINSCRIT") -> dict:
    """One row of every kind of free text a candidate leaves behind."""
    identified(conn, me)
    ids: dict = {}
    insert(conn, "profiles", candidate_id=me["candidate"], bac_section="Mathématiques",
           bac_average=14.5, bac_year=2025, interests=["robotique"], preferred_subjects=["maths"],
           career_goals=f"Je m'appelle {NAME}, ingénieure", constraints=f"J'habite à Sfax, {NAME}")  # fmt: skip
    ids["reco"] = insert(conn, "recommendations", candidate_id=me["candidate"],
                         program_id=catalog["info"], score=80, justification=f"{NAME} aime les maths")  # fmt: skip
    ids["quiz"] = insert(conn, "quizzes", application_id=me["application"],
                         program_id=catalog["info"], score=70, summary=f"{NAME} hésite entre deux filières")  # fmt: skip
    admin = insert(
        conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role="admin"
    )
    debut = datetime.now(UTC) - timedelta(days=2)
    slot = insert(conn, "interview_slots", published_by=admin, starts_at=debut,
                  ends_at=debut + timedelta(minutes=30), is_published=True)  # fmt: skip
    ids["appointment"] = insert(conn, "appointments", slot_id=slot, application_id=me["application"],
                                status="done", observations=f"{NAME} est à l'aise à l'oral")  # fmt: skip
    template = insert(
        conn,
        "message_templates",
        code=f"t-{uuid.uuid4().hex[:8]}",
        kind="email",
        subject="S",
        body="B",
    )
    ids["queued"] = insert(conn, "notifications", candidate_id=me["candidate"],
                           application_id=me["application"], template_id=template, type="confirmation",
                           status="queued")  # fmt: skip
    ids["sent"] = insert(conn, "notifications", candidate_id=me["candidate"],
                         application_id=me["application"], template_id=template, type="confirmation",
                         status="sent")  # fmt: skip
    # Kept until a rule is decided: interview, equivalence.
    program, question = catalog["info"], insert(conn, "interview_questions", program_id=catalog["info"],
        topic="T", text="Q ?", reference_answer="R", status="published")  # fmt: skip
    ids["interview"] = insert(conn, "interview_sessions", application_id=me["application"],
                              program_id=program, status="completed", question_ids=[question],
                              current_index=1, completed_at=datetime.now(UTC))  # fmt: skip
    ids["answer"] = insert(conn, "interview_answers", session_id=ids["interview"], question_id=question,
                           position=0, question_text="Q ?", answer_text=f"Je suis {NAME}")  # fmt: skip
    evaluations = json.dumps([{
        "position": 1, "topic": "T", "question": "Q ?", "answer": f"Je suis {NAME}",
        "reliable": True, "reason": "", "score": 70.0,
        "criteria": [{"id": "c1", "label": "Clarté", "weight": 40.0, "note": 7,
                      "justification": "Réponse claire"}],
        "strength": "Bonne expression", "difficulty": "",
    }])  # fmt: skip
    ids["report"] = insert(conn, "interview_reports", session_id=ids["interview"], level="bon",
                           overall_score=70, summary=f"{NAME} a bien répondu", strengths='["Clarté"]',
                           difficulties="[]", criteria='[{"label": "Clarté", "average": 70, "answers": 1}]',
                           evaluations=evaluations, unreliable_count=0, model="m")  # fmt: skip
    ids["equivalence"] = insert(conn, "equivalence_requests", candidate_id=me["candidate"],
                                target_program_id=catalog["info"], status="draft",
                                origin_institution=f"Université de {NAME}")  # fmt: skip
    ids["file"] = insert(conn, "equivalence_files", request_id=ids["equivalence"], kind="transcript",
                         original_name=f"releve_{NAME}.pdf", storage_uri=f"x/{NAME}.pdf",
                         content_hash="a" * 64, size_bytes=10)  # fmt: skip
    return ids


def principal(me) -> Principal:
    return Principal(user_id=me["user"], role="candidate", institution_id=None)


def run(session, me) -> str:
    return consent_withdrawal.withdraw(session, principal(me), PASSWORD, "RETIRER")


def row(conn, query, **p):
    return conn.execute(text(query), p).one()


def test_ville_et_date_de_naissance_sont_effacees(conn, session, catalog, campaign) -> None:
    me = member(conn, catalog, campaign)
    residuals(conn, catalog, me)
    run(session, me)
    candidat = row(
        conn,
        "SELECT city, birth_date, phone, preferred_language FROM candidates WHERE id = :c",
        c=me["candidate"],
    )
    assert (candidat.city, candidat.birth_date, candidat.phone) == (None, None, None)


def test_le_texte_libre_du_profil_est_efface_et_le_statistique_reste(
    conn, session, catalog, campaign
) -> None:
    me = member(conn, catalog, campaign)
    residuals(conn, catalog, me)
    run(session, me)
    profil = row(conn, "SELECT * FROM profiles WHERE candidate_id = :c", c=me["candidate"])
    assert (profil.career_goals, profil.constraints) == (None, None)
    assert (profil.bac_section, float(profil.bac_average), profil.bac_year) == (
        "Mathématiques",
        14.5,
        2025,
    )
    assert profil.interests == ["robotique"] and profil.preferred_subjects == ["maths"]


def test_recommandation_quiz_et_observations_sont_rediges_sans_perdre_les_chiffres(
    conn, session, catalog, campaign
) -> None:
    me = member(conn, catalog, campaign)
    ids = residuals(conn, catalog, me)
    run(session, me)
    reco = row(
        conn,
        "SELECT justification, score, status, program_id FROM recommendations WHERE id = :i",
        i=ids["reco"],
    )
    assert (reco.justification, float(reco.score), reco.status) == (REDACTED, 80.0, "proposed")
    quiz = row(conn, "SELECT summary, score FROM quizzes WHERE id = :i", i=ids["quiz"])
    assert (quiz.summary, float(quiz.score)) == (None, 70.0)
    rdv = row(
        conn, "SELECT observations, status FROM appointments WHERE id = :i", i=ids["appointment"]
    )
    assert (rdv.observations, rdv.status) == (None, "done")


def test_les_notifications_en_attente_ne_partent_plus(conn, session, catalog, campaign) -> None:
    me = member(conn, catalog, campaign)
    ids = residuals(conn, catalog, me)
    run(session, me)
    assert one(conn, "SELECT status FROM notifications WHERE id = :i", i=ids["queued"]) == "failed"
    assert one(conn, "SELECT status FROM notifications WHERE id = :i", i=ids["sent"]) == "sent"
    assert (
        one(
            conn,
            "SELECT count(*) FROM notifications WHERE candidate_id = :c AND status = 'queued'",
            c=me["candidate"],
        )
        == 0
    )


def test_les_reponses_verbatim_de_l_entretien_sont_redigees(
    conn, session, catalog, campaign
) -> None:
    """Les mots du candidat (réponse brute et citation dans l'évaluation) sont effacés ; la
    session, la position, la question, les notes et le rapport restent."""
    me = member(conn, catalog, campaign)
    ids = residuals(conn, catalog, me)
    avant_reponse = row(
        conn,
        "SELECT position, question_id, question_text, answered_at FROM interview_answers WHERE id = :i",
        i=ids["answer"],
    )
    avant_session = row(conn, "SELECT * FROM interview_sessions WHERE id = :i", i=ids["interview"])
    avant = row(conn, "SELECT * FROM interview_reports WHERE id = :i", i=ids["report"])
    run(session, me)
    assert (
        one(conn, "SELECT answer_text FROM interview_answers WHERE id = :i", i=ids["answer"])
        == REDACTED
    )
    assert (
        row(
            conn,
            "SELECT position, question_id, question_text, answered_at FROM interview_answers WHERE id = :i",
            i=ids["answer"],
        )
        == avant_reponse
    )
    assert (
        row(conn, "SELECT * FROM interview_sessions WHERE id = :i", i=ids["interview"])
        == avant_session
    )
    apres = row(conn, "SELECT * FROM interview_reports WHERE id = :i", i=ids["report"])
    (evaluation,) = apres.evaluations
    assert evaluation["answer"] == REDACTED
    # Tout le reste de l'évaluation, et du rapport, est inchangé.
    attendu = dict(avant.evaluations[0], answer=REDACTED)
    assert evaluation == attendu
    for champ in (
        "level",
        "overall_score",
        "unreliable_count",
        "model",
        "criteria",
        "summary",
        "strengths",
        "difficulties",
        "generated_at",
    ):
        assert getattr(apres, champ) == getattr(avant, champ), champ


def test_les_equivalences_restent_en_attente_de_decision(conn, session, catalog, campaign) -> None:
    """Aucune règle décidée : demandes et pièces ne sont ni effacées ni modifiées.

    Seul le nom d'origine du fichier l'est (E3-B4a, test_equivalence_consent)."""
    me = member(conn, catalog, campaign)
    ids = residuals(conn, catalog, me)

    def lire() -> list:
        return [
            row(conn, f"SELECT * FROM {t} WHERE id = :i", i=ids[k])  # noqa: S608
            for t, k in (("equivalence_requests", "equivalence"), ("equivalence_files", "file"))
        ]

    avant = lire()
    run(session, me)
    apres = lire()
    assert apres[0] == avant[0]
    nom = "original_name"
    assert apres[1]._mapping[nom] == REDACTED
    assert {k: v for k, v in apres[1]._mapping.items() if k not in (nom, "updated_at")} == {
        k: v for k, v in avant[1]._mapping.items() if k not in (nom, "updated_at")
    }


def test_aucune_reponse_d_entretien_sans_session_ne_bloque(
    conn, session, catalog, campaign
) -> None:
    """Un candidat sans entretien se retire normalement."""
    me = member(conn, catalog, campaign)
    assert run(session, me) == "anonymised"


def test_un_autre_candidat_garde_toutes_ses_donnees(conn, session, catalog, campaign) -> None:
    me, autre = member(conn, catalog, campaign), member(conn, catalog, campaign)
    residuals(conn, catalog, me)
    ids = residuals(conn, catalog, autre)
    avant = row(
        conn,
        "SELECT c.city, p.career_goals, r.justification, q.summary, a.observations, n.status FROM candidates c JOIN profiles p ON p.candidate_id = c.id JOIN recommendations r ON r.id = :r JOIN quizzes q ON q.id = :q JOIN appointments a ON a.id = :a JOIN notifications n ON n.id = :n WHERE c.id = :c",
        c=autre["candidate"],
        r=ids["reco"],
        q=ids["quiz"],
        a=ids["appointment"],
        n=ids["queued"],
    )
    run(session, me)
    apres = row(
        conn,
        "SELECT c.city, p.career_goals, r.justification, q.summary, a.observations, n.status FROM candidates c JOIN profiles p ON p.candidate_id = c.id JOIN recommendations r ON r.id = :r JOIN quizzes q ON q.id = :q JOIN appointments a ON a.id = :a JOIN notifications n ON n.id = :n WHERE c.id = :c",
        c=autre["candidate"],
        r=ids["reco"],
        q=ids["quiz"],
        a=ids["appointment"],
        n=ids["queued"],
    )
    assert avant == apres and avant.city == "Sfax" and avant.status == "queued"
    assert (
        one(conn, "SELECT answer_text FROM interview_answers WHERE id = :i", i=ids["answer"])
        != REDACTED
    )
    assert (
        row(
            conn, "SELECT evaluations FROM interview_reports WHERE id = :i", i=ids["report"]
        ).evaluations[0]["answer"]
        != REDACTED
    )


def test_une_erreur_annule_aussi_les_effacements_complementaires(
    conn, session, catalog, campaign, monkeypatch
) -> None:
    me = member(conn, catalog, campaign)
    ids = residuals(conn, catalog, me)

    def boom(*_a, **_k):
        raise RuntimeError("panne")

    monkeypatch.setattr(consent_withdrawal, "_anonymise_user", boom)
    with pytest.raises(RuntimeError):
        run(session, me)
    session.rollback()
    assert one(conn, "SELECT city FROM candidates WHERE id = :c", c=me["candidate"]) == "Sfax"
    assert one(
        conn,
        "SELECT career_goals IS NOT NULL FROM profiles WHERE candidate_id = :c",
        c=me["candidate"],
    )
    assert (
        one(conn, "SELECT justification FROM recommendations WHERE id = :i", i=ids["reco"])
        != REDACTED
    )
    assert one(conn, "SELECT summary IS NOT NULL FROM quizzes WHERE id = :i", i=ids["quiz"])
    assert one(
        conn,
        "SELECT observations IS NOT NULL FROM appointments WHERE id = :i",
        i=ids["appointment"],
    )
    assert one(conn, "SELECT status FROM notifications WHERE id = :i", i=ids["queued"]) == "queued"
    assert (
        one(conn, "SELECT answer_text FROM interview_answers WHERE id = :i", i=ids["answer"])
        != REDACTED
    )
    assert (
        row(
            conn, "SELECT evaluations FROM interview_reports WHERE id = :i", i=ids["report"]
        ).evaluations[0]["answer"]
        != REDACTED
    )


def test_un_second_appel_ne_change_plus_rien(conn, session, catalog, campaign) -> None:
    me = member(conn, catalog, campaign)
    ids = residuals(conn, catalog, me)
    assert run(session, me) == "anonymised"
    etat = row(
        conn,
        "SELECT r.justification, n.status, (SELECT count(*) FROM audit_logs WHERE entity_id = :c) FROM recommendations r, notifications n WHERE r.id = :r AND n.id = :n",
        c=me["candidate"],
        r=ids["reco"],
        n=ids["queued"],
    )
    assert run(session, me) == "already"
    assert (
        row(
            conn,
            "SELECT r.justification, n.status, (SELECT count(*) FROM audit_logs WHERE entity_id = :c) FROM recommendations r, notifications n WHERE r.id = :r AND n.id = :n",
            c=me["candidate"],
            r=ids["reco"],
            n=ids["queued"],
        )
        == etat
    )


def test_les_statistiques_du_dossier_et_les_transitions_restent(
    conn, session, catalog, campaign
) -> None:
    me = member(conn, catalog, campaign)
    residuals(conn, catalog, me)
    run(session, me)
    assert (
        one(conn, "SELECT status FROM applications WHERE id = :a", a=me["application"])
        == "ABANDONNE"
    )
    assert (
        one(conn, "SELECT program_id FROM applications WHERE id = :a", a=me["application"])
        == catalog["info"]
    )
    assert (
        one(
            conn,
            "SELECT count(*) FROM state_transitions WHERE application_id = :a",
            a=me["application"],
        )
        == 1
    )
    texte = " ".join(
        r[0] or ""
        for r in conn.execute(
            text(
                "SELECT reason FROM state_transitions WHERE application_id = :a UNION ALL SELECT reason || details::text FROM audit_logs WHERE entity_id = :c"
            ),
            {"a": me["application"], "c": me["candidate"]},
        )
    )
    assert NAME not in texte


def test_http_ne_renvoie_aucune_valeur_personnelle(enabled, api, conn, catalog, campaign) -> None:
    me = member(conn, catalog, campaign)
    residuals(conn, catalog, me)
    conversation(conn, me)
    sign_in(api, me)
    reponse = withdraw(api)
    assert reponse.status_code == 200 and reponse.json() == {"status": "anonymised"}
    assert not any(v in reponse.text for v in (NAME, "Sfax", "20123456", me["email"]))
