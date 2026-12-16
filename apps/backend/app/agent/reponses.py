"""SA-62 — Les réponses que le Backend écrit à partir du résultat des outils, sans le modèle.

Les données viennent telles quelles du catalogue publié : rien n'est reformulé par le modèle,
donc rien ne peut être inventé (SA-65). Chaque fait du catalogue cite sa source officielle.
Les phrases fixes existent en français, anglais et arabe ; les noms de formations et les
prérequis restent tels qu'ils sont publiés.
"""

from dataclasses import dataclass, field
from typing import Any

from app.agent import demarches_textes as demarches
from app.agent.orientation import question

TEXTES: dict[str, dict[str, str]] = {
    "fr": {
        "formations": "Formations publiées :",
        "aucune_formation": "Je ne trouve aucune formation publiée qui corresponde à votre "
        "demande.",
        "conditions": "Conditions d'admission publiées pour « {formation} » ({etablissement}) :",
        "sections": "Sections du bac acceptées : {valeur}",
        "moyenne": "Moyenne minimale au bac : {valeur}",
        "prerequis": "Prérequis : {valeur}",
        "frais": "Frais publiés pour « {formation} » ({etablissement}) :",
        "non_publie": "Les informations sur « {formation} » ne sont pas encore publiées. "
        "Contactez l'établissement pour en savoir plus.",
        "introuvable": "Je ne trouve pas la formation « {formation} » dans le catalogue publié.",
        "ambigu": "Plusieurs formations correspondent : {choix}. Laquelle vous intéresse ?",
        "quelle_formation": "Quelle formation voulez-vous choisir pour votre préinscription ?",
        "precisez_formation": "Quelle formation vous intéresse ? Indiquez son nom ou son "
        "établissement.",
        "orientation": "Voici les formations qui correspondent à votre profil :",
        "a_verifier": "À vérifier : {valeur}",
        "aucune_orientation": "Aucune formation publiée ne correspond à ce profil pour le moment.",
        "ecartees": "Non retenues :",
        "refuse_role": "Pour cette démarche, connectez-vous avec votre compte candidat.",
        "indisponible": "Cette information n'est pas disponible dans l'assistant pour le moment.",
        "limite": "J'ai déjà répondu à cette demande. Reformulez-la ou précisez ce qui vous "
        "manque.",
        "erreur": "Je n'arrive pas à consulter cette information pour le moment. "
        "Réessayez dans un instant.",
        "source": "Catalogue {etablissement} — {formation}",
        "duree": "{n} ans",
        "duree_formation": "« {formation} » ({etablissement}) dure {duree}.",
    },
    "en": {
        "formations": "Published programmes:",
        "aucune_formation": "I cannot find any published programme matching your request.",
        "conditions": "Published admission requirements for “{formation}” ({etablissement}):",
        "sections": "Accepted bac sections: {valeur}",
        "moyenne": "Minimum bac average: {valeur}",
        "prerequis": "Prerequisites: {valeur}",
        "frais": "Published fees for “{formation}” ({etablissement}):",
        "non_publie": "The information about “{formation}” is not published yet. "
        "Please contact the institution.",
        "introuvable": "I cannot find the programme “{formation}” in the published catalogue.",
        "ambigu": "Several programmes match: {choix}. Which one are you interested in?",
        "quelle_formation": "Which programme do you want to choose for your pre-registration?",
        "precisez_formation": "Which programme are you asking about? Please give its name or "
        "institution.",
        "orientation": "Here are the programmes that match your profile:",
        "a_verifier": "To check: {valeur}",
        "aucune_orientation": "No published programme matches this profile for now.",
        "ecartees": "Not selected:",
        "refuse_role": "For this step, please sign in with your candidate account.",
        "indisponible": "This information is not available in the assistant for now.",
        "limite": "I have already answered this request. Rephrase it or say what is missing.",
        "erreur": "I cannot check this information right now. Please try again in a moment.",
        "source": "{etablissement} catalogue — {formation}",
        "duree": "{n} years",
        "duree_formation": "“{formation}” ({etablissement}) lasts {duree}.",
    },
    "ar": {
        "formations": "التكوينات المنشورة:",
        "aucune_formation": "لم أجد أي تكوين منشور يتوافق مع طلبك.",
        "conditions": "شروط القبول المنشورة لـ « {formation} » ({etablissement}):",
        "sections": "شعب الباكالوريا المقبولة: {valeur}",
        "moyenne": "المعدل الأدنى في الباكالوريا: {valeur}",
        "prerequis": "المتطلبات: {valeur}",
        "frais": "المعاليم المنشورة لـ « {formation} » ({etablissement}):",
        "non_publie": "المعلومات حول « {formation} » غير منشورة بعد. يرجى الاتصال بالمؤسسة.",
        "introuvable": "لم أجد التكوين « {formation} » في الدليل المنشور.",
        "ambigu": "عدة تكوينات تتوافق: {choix}. أيها يهمك؟",
        "quelle_formation": "ما هو التكوين الذي تريد اختياره للتسجيل المسبق؟",
        "precisez_formation": "أي تكوين يهمك؟ اذكر اسمه أو المؤسسة.",
        "orientation": "هذه التكوينات التي تتوافق مع ملفك:",
        "a_verifier": "للتثبت: {valeur}",
        "aucune_orientation": "لا يوجد حاليا تكوين منشور يتوافق مع هذا الملف.",
        "ecartees": "غير مقترحة:",
        "refuse_role": "لهذه الخطوة، سجل الدخول بحساب المترشح.",
        "indisponible": "هذه المعلومة غير متوفرة في المساعد حاليا.",
        "limite": "أجبت على هذا الطلب. أعد صياغته أو وضح ما ينقصك.",
        "erreur": "لا أستطيع الاطلاع على هذه المعلومة الآن. أعد المحاولة بعد لحظة.",
        "source": "دليل {etablissement} — {formation}",
        "duree": "{n} سنوات",
        "duree_formation": "مدة « {formation} » ({etablissement}) : {duree}.",
    },
}
REFUS = {
    "refuse_role": "refuse_role",
    "outil_desactive": "indisponible",
    "source_desactivee": "indisponible",
    "outil_inconnu": "indisponible",
    "limite_atteinte": "limite",
    "repetition": "limite",
    "erreur": "erreur",
}


def langue_de(langue: str) -> str:
    """Le tunisien en lettres arabes reçoit l'arabe, l'arabizi le français."""
    return {"derja": "ar", "arabizi": "fr"}.get(langue, langue if langue in TEXTES else "fr")


@dataclass(frozen=True)
class Source:
    """Une fiche du catalogue citée par la réponse, avec son adresse officielle."""

    titre: str
    url: str


@dataclass
class Partie:
    """Le texte écrit pour un outil, son statut de chat et les fiches qu'il cite."""

    texte: str
    statut: str  # answered, clarification, no_evidence
    sources: list[Source] = field(default_factory=list)
    confirmation: dict[str, Any] | None = None


def rediger(code: str, resultat: dict[str, Any], langue: str, minutes: int) -> Partie:
    t = TEXTES[langue_de(langue)]
    statut = resultat.get("statut")
    if statut in REFUS:
        return Partie(t[REFUS[statut]], "no_evidence")
    if statut == "ambigu":
        choix = ", ".join(c["nom"] for c in resultat["choix"])
        return Partie(t["ambigu"].format(choix=choix), "clarification")
    if statut == "non_publie":
        return Partie(t["non_publie"].format(formation=resultat["formation"]), "no_evidence")
    if statut == "informations_manquantes":
        return Partie(t["quelle_formation"], "clarification")
    if statut == "profil_incomplet":
        return Partie(question(resultat["manquant"], langue), "clarification")
    if statut in demarches.STATUTS or statut == "confirmation_requise":
        texte, statut_chat, confirmation = demarches.rediger(resultat, langue_de(langue), minutes)
        return Partie(texte, statut_chat, confirmation=confirmation)
    if statut == "introuvable" and code == "preinscrire":
        texte = t["introuvable"].format(formation=resultat.get("formation"))
        return Partie(f"{texte} {t['quelle_formation']}", "clarification")
    if statut == "introuvable" and not resultat.get("formation"):
        return Partie(t["precisez_formation"], "clarification")  # aucun nom : on le demande
    if statut == "introuvable":
        return Partie(t["introuvable"].format(formation=resultat.get("formation")), "no_evidence")
    return {
        "rechercher_formations": _formations,
        "conditions_admission": _conditions,
        "frais_formation": _frais,
        "orienter_candidat": _orientation,
    }[code](resultat, t)


def _source(resultat: dict, t: dict, url: str | None) -> list[Source]:
    if not url:
        return []
    titre = t["source"].format(
        etablissement=resultat["etablissement"], formation=resultat["formation"]
    )
    return [Source(titre, url)]


def _formations(resultat: dict, t: dict) -> Partie:
    if not resultat["formations"]:
        return Partie(t["aucune_formation"], "no_evidence")
    if resultat.get("precise"):  # la durée d'une formation nommée : une phrase
        f = resultat["formations"][0]
        duree = t["duree"].format(n=f["duree_annees"])
        phrase = t["duree_formation"].format(
            formation=f["nom"], etablissement=f["etablissement"], duree=duree
        )
        return Partie(phrase, "answered")
    lignes = [
        f"- {f['nom']} ({f['etablissement']}, {t['duree'].format(n=f['duree_annees'])})"
        for f in resultat["formations"]
    ]
    return Partie("\n".join([t["formations"], *lignes]), "answered")


def _conditions(resultat: dict, t: dict) -> Partie:
    lignes = [t["conditions"].format(**resultat)]
    if resultat.get("sections_bac"):
        lignes.append("- " + t["sections"].format(valeur=", ".join(resultat["sections_bac"])))
    if resultat.get("moyenne_min"):
        lignes.append("- " + t["moyenne"].format(valeur=resultat["moyenne_min"]))
    if resultat.get("prerequis"):
        lignes.append("- " + t["prerequis"].format(valeur=resultat["prerequis"]))
    return Partie("\n".join(lignes), "answered", _source(resultat, t, resultat.get("source")))


def _frais(resultat: dict, t: dict) -> Partie:
    lignes = [t["frais"].format(**resultat)]
    for f in resultat["frais"]:
        ligne = f"- {f['libelle']} {f['annee']} : {f['montant']} {f['devise']}"
        lignes.append(ligne + (f" ({f['modalites']})" if f.get("modalites") else ""))
    url = next((f["source"] for f in resultat["frais"] if f.get("source")), None)
    return Partie("\n".join(lignes), "answered", _source(resultat, t, url))


def _orientation(resultat: dict, t: dict) -> Partie:
    if not resultat["recommandations"]:
        lignes = [t["aucune_orientation"]]
        statut = "no_evidence"
    else:
        lignes = [t["orientation"]]
        statut = "answered"
    sources = []
    for n, r in enumerate(resultat["recommandations"], start=1):
        duree = t["duree"].format(n=r["duree_annees"])
        lignes.append(f"{n}. {r['nom']} ({r['etablissement']}, {duree})")
        lignes += [f"   - {raison}" for raison in r["raisons"]]
        lignes += [f"   - {t['a_verifier'].format(valeur=v)}" for v in r["a_verifier"]]
        if r.get("source"):
            titre = t["source"].format(etablissement=r["etablissement"], formation=r["nom"])
            sources.append(Source(titre, r["source"]))
    if resultat["ecartees"]:
        lignes.append(t["ecartees"])
        lignes += [f"- {e['nom']} : {e['motif']}" for e in resultat["ecartees"]]
    lignes.append(resultat["avertissement"])
    return Partie("\n".join(lignes), statut, sources)
