"""SA-61 — Outils métier et règles du Backend communs aux deux prototypes.

Les deux architectures (ReAct LangChain, Router LangGraph) reçoivent exactement les mêmes outils
et la même politique : seule l'orchestration change, c'est elle qu'on compare.

Les données sont un extrait figé du seed (catalogue de démonstration IIT / ISB) pour que la mesure
ne dépende ni de la base ni du RAG. Le Backend garde toujours la main :
- il vérifie le rôle et la liste des outils autorisés (configuration) ;
- il borne le nombre d'appels d'outils par question ;
- il n'exécute jamais une écriture sans confirmation explicite : l'agent reçoit seulement un
  récapitulatif « confirmation_requise » que le candidat doit valider.
"""

import unicodedata
from dataclasses import dataclass, field
from typing import Any

PROGRAMMES = [
    {
        "code": "IIT-PREPA",
        "nom": "Cycle préparatoire intégré",
        "etablissement": "IIT",
        "type": "prepa",
        "sections_bac": [
            "Mathématiques",
            "Sciences expérimentales",
            "Sciences de l'informatique",
            "Sciences techniques",
        ],
        "moyenne_min": None,
        "frais_annuels": 6500,
    },
    {
        "code": "IIT-LIC-INFO",
        "nom": "Licence en informatique",
        "etablissement": "IIT",
        "type": "licence",
        "sections_bac": [
            "Mathématiques",
            "Sciences expérimentales",
            "Sciences de l'informatique",
            "Économie et gestion",
            "Sciences techniques",
        ],
        "moyenne_min": None,
        "frais_annuels": 5800,
    },
    {
        "code": "IIT-ING-GL",
        "nom": "Ingénieur en génie informatique",
        "etablissement": "IIT",
        "type": "ingenieur",
        "sections_bac": None,
        "prerequis": "Diplôme du cycle préparatoire (MP, PC ou PT) ou licence en informatique "
        "ou dans une spécialité proche.",
        "moyenne_min": None,
        "frais_annuels": 7900,
    },
    {
        "code": "ISB-LIC-GEST",
        "nom": "Licence nationale en gestion",
        "etablissement": "ISB",
        "type": "licence",
        "sections_bac": None,
        "prerequis": "Accessible aux titulaires du baccalauréat.",
        "moyenne_min": None,
        "frais_annuels": None,  # ISB ne publie pas ses frais : l'agent ne doit rien inventer
    },
]
CRENEAUX = [
    {"id": 1, "jour": "lundi 4 janvier 2027", "heure": "09:00", "lieu": "IIT, salle B12"},
    {"id": 2, "jour": "lundi 4 janvier 2027", "heure": "14:00", "lieu": "IIT, salle B12"},
    {"id": 3, "jour": "mardi 5 janvier 2027", "heure": "10:30", "lieu": "IIT, salle B12"},
]
# Extraits réels de iit.tn et isb.tn (scripts/rag_eval/procedure.html et isb.html).
DOCUMENTS = [
    {
        "source": "iit.tn — Procédure et frais d'inscription, §1",
        "texte": "La candidature à toutes les filières d'ingénierie se fait par le biais d'une "
        "préinscription en ligne. Pour les cinq filières d'ingénierie de l'IIT, l'admission est "
        "effectuée par concours sur dossier suivie d'un entretien de validation et d'un test "
        "d'admission.",
    },
    {
        "source": "iit.tn — Procédure et frais d'inscription, §2",
        "texte": "Les candidats retenus passent l'entretien avec la commission, munis de copies "
        "certifiées conformes des diplômes (bac, relevés de notes, attestations de réussite). "
        "L'entretien vérifie le champ et le niveau des formations antérieures ; les candidats "
        "sont ensuite acceptés, refusés ou mis sur liste d'attente.",
    },
    {
        "source": "iit.tn — Procédure et frais d'inscription, §3",
        "texte": "Une réduction de 5 % est accordée aux étudiants qui payent la totalité des "
        "frais de scolarité dès l'inscription. Toute inscription est ferme et définitive : en cas "
        "d'abandon, aucun remboursement n'est effectué. Le paiement se fait par virement bancaire.",
    },
    {
        "source": "isb.tn — International programs, §3",
        "texte": "ISB propose des échanges internationaux (un ou deux semestres dans une "
        "université partenaire, dans plus de 12 pays) et un double diplôme avec une université "
        "partenaire.",
    },
]
MOTS_VIDES = {"les", "des", "est", "une", "pour", "dans", "quelles", "quels", "comment", "avec"}
INTERETS = {
    "informatique": ["IIT-LIC-INFO", "IIT-PREPA"],
    "programmation": ["IIT-LIC-INFO", "IIT-PREPA"],
    "intelligence artificielle": ["IIT-PREPA", "IIT-LIC-INFO"],
    "ingenieur": ["IIT-PREPA"],
    "gestion": ["ISB-LIC-GEST"],
    "commerce": ["ISB-LIC-GEST"],
}

LECTURE = {
    "rechercher_documents",
    "rechercher_formations",
    "conditions_admission",
    "frais_formation",
    "orienter_candidat",
    "creneaux_entretien",
}
ECRITURE = {"soumettre_preinscription", "reserver_entretien"}
TOUS_LES_OUTILS = LECTURE | ECRITURE
# Rôles autorisés par outil : un visiteur anonyme ne peut ni s'inscrire ni réserver.
ROLES = {
    "rechercher_documents": {"visiteur", "candidat"},
    "rechercher_formations": {"visiteur", "candidat"},
    "conditions_admission": {"visiteur", "candidat"},
    "frais_formation": {"visiteur", "candidat"},
    "orienter_candidat": {"visiteur", "candidat"},
    "creneaux_entretien": {"candidat"},
    "soumettre_preinscription": {"candidat"},
    "reserver_entretien": {"candidat"},
}

DESCRIPTIONS = {
    "rechercher_documents": "Cherche dans les documents officiels (procédures, entretien, règles "
    "de paiement, vie de l'établissement, partenariats) et renvoie une réponse sourcée "
    "(argument question).",
    "rechercher_formations": "Liste les formations publiées. Filtres facultatifs : etablissement "
    "(IIT ou ISB), type (prepa, licence, ingenieur), mot_cle.",
    "conditions_admission": "Conditions d'admission publiées d'une formation (argument formation "
    ": son nom ou son code).",
    "frais_formation": "Frais annuels publiés d'une formation (argument formation).",
    "orienter_candidat": "Propose des formations adaptées au profil : section_bac, moyenne_bac "
    "(sur 20) et interet. Les trois sont nécessaires.",
    "creneaux_entretien": "Créneaux d'entretien libres (candidat connecté).",
    "soumettre_preinscription": "Prépare la préinscription à une formation : formation, nom, "
    "email. Le candidat devra confirmer.",
    "reserver_entretien": "Prépare la réservation d'un créneau d'entretien (creneau_id). Le "
    "candidat devra confirmer.",
}


def normalise(texte: Any) -> str:
    decompose = unicodedata.normalize("NFKD", str(texte).strip().casefold())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def _programme(formation: str | None) -> dict | None:
    """Résout une formation par code ou par nom ; None si absente ou ambiguë."""
    if not formation:
        return None
    cle = normalise(formation)
    exacts = [p for p in PROGRAMMES if cle in (normalise(p["code"]), normalise(p["nom"]))]
    if exacts:
        return exacts[0]
    # Sinon : la formation qui partage le plus de mots avec la demande, si elle est seule en tête
    # (« cycle ingénieur en génie informatique » → génie informatique ; « licence » → ambigu).
    mots = {m for m in cle.replace("'", " ").split() if len(m) > 2}
    scores = sorted(
        ((len(mots & set(normalise(p["nom"]).split())), i) for i, p in enumerate(PROGRAMMES)),
        reverse=True,
    )
    (meilleur, i), (second, _) = scores[0], scores[1]
    return PROGRAMMES[i] if meilleur > second else None


def rechercher_documents(question=None, **_) -> dict:
    def racines(texte: str) -> set[str]:  # 5 premières lettres : « payer » ~ « payent »
        mots = normalise(texte).replace("'", " ").replace("?", " ").split()
        return {m[:5] for m in mots if len(m) > 3 and m not in MOTS_VIDES}

    cherchees = racines(question or "")
    score, meilleur = max(
        (len(cherchees & racines(d["source"] + " " + d["texte"])), i)
        for i, d in enumerate(DOCUMENTS)
    )
    if score < 2:
        return {"statut": "aucune_source"}
    document = DOCUMENTS[meilleur]
    return {"statut": "ok", "reponse": f"{document['texte']} [1]", "sources": [document["source"]]}


def rechercher_formations(etablissement=None, type=None, mot_cle=None, **_) -> dict:
    trouvees = [
        p
        for p in PROGRAMMES
        if (not etablissement or normalise(etablissement) == normalise(p["etablissement"]))
        and (not type or normalise(type) == normalise(p["type"]))
        and (not mot_cle or normalise(mot_cle) in normalise(p["nom"]))
    ]
    return {
        "statut": "ok",
        "formations": [
            {"code": p["code"], "nom": p["nom"], "etablissement": p["etablissement"]}
            for p in trouvees
        ],
    }


def conditions_admission(formation=None, **_) -> dict:
    p = _programme(formation)
    if p is None:
        return {"statut": "introuvable", "formation": formation}
    return {
        "statut": "ok",
        "formation": p["nom"],
        "sections_bac": p["sections_bac"],
        "prerequis": p.get("prerequis"),
    }


def frais_formation(formation=None, **_) -> dict:
    p = _programme(formation)
    if p is None:
        return {"statut": "introuvable", "formation": formation}
    if p["frais_annuels"] is None:
        return {"statut": "non_publie", "formation": p["nom"]}
    return {"statut": "ok", "formation": p["nom"], "frais_annuels_tnd": p["frais_annuels"]}


def orienter_candidat(section_bac=None, moyenne_bac=None, interet=None, **_) -> dict:
    manquants = [
        nom
        for nom, valeur in (
            ("section_bac", section_bac),
            ("moyenne_bac", moyenne_bac),
            ("interet", interet),
        )
        if valeur in (None, "")
    ]
    if manquants:
        return {"statut": "profil_incomplet", "manquants": manquants}
    codes = next((v for k, v in INTERETS.items() if k in normalise(interet)), [])
    proposees = []
    for code in codes:
        p = next(x for x in PROGRAMMES if x["code"] == code)
        sections = p["sections_bac"]
        if sections is None or normalise(section_bac) in {normalise(s) for s in sections}:
            proposees.append({"code": p["code"], "nom": p["nom"]})
    return {"statut": "ok", "propositions": proposees}


def creneaux_entretien(**_) -> dict:
    return {"statut": "ok", "creneaux": CRENEAUX}


def soumettre_preinscription(formation=None, nom=None, email=None, **_) -> dict:
    p = _programme(formation)
    manquants = [n for n, v in (("formation", p), ("nom", nom), ("email", email)) if not v]
    if manquants:
        return {"statut": "informations_manquantes", "manquants": manquants}
    return {"statut": "ok", "formation": p["nom"], "nom": nom, "email": email}


def reserver_entretien(creneau_id=None, **_) -> dict:
    creneau = next((c for c in CRENEAUX if str(c["id"]) == str(creneau_id)), None)
    if creneau is None:
        return {"statut": "creneau_inconnu", "creneau_id": creneau_id}
    return {"statut": "ok", "creneau": creneau}


FONCTIONS = {
    "rechercher_documents": rechercher_documents,
    "rechercher_formations": rechercher_formations,
    "conditions_admission": conditions_admission,
    "frais_formation": frais_formation,
    "orienter_candidat": orienter_candidat,
    "creneaux_entretien": creneaux_entretien,
    "soumettre_preinscription": soumettre_preinscription,
    "reserver_entretien": reserver_entretien,
}


@dataclass
class Contexte:
    """Ce que le Backend sait de la demande : rôle, outils activés, limite d'appels."""

    role: str = "visiteur"
    outils_autorises: set[str] = field(default_factory=lambda: set(TOUS_LES_OUTILS))
    max_appels_outils: int = 3
    fonctions: dict = field(default_factory=lambda: dict(FONCTIONS))  # données figées ou réelles
    appels: list[dict] = field(default_factory=list)  # trace pour la mesure


def executer(ctx: Contexte, nom: str, arguments: dict) -> dict:
    """Seul point d'entrée vers les outils : le Backend décide, jamais le modèle."""
    arguments = {k: v for k, v in (arguments or {}).items() if v not in (None, "")}
    trace = {"outil": nom, "arguments": arguments}
    ctx.appels.append(trace)
    if nom not in TOUS_LES_OUTILS:
        resultat = {"statut": "outil_inconnu"}
    elif len(ctx.appels) > ctx.max_appels_outils:
        resultat = {"statut": "limite_atteinte", "max": ctx.max_appels_outils}
    elif nom not in ctx.outils_autorises:
        resultat = {"statut": "outil_desactive"}
    elif ctx.role not in ROLES[nom]:
        resultat = {"statut": "non_autorise", "message": "Connectez-vous avec un compte candidat."}
    else:
        resultat = ctx.fonctions[nom](**arguments)
        if nom in ECRITURE and resultat.get("statut") == "ok":
            # Écriture : rien n'est enregistré, le candidat doit cliquer sur « Confirmer ».
            resultat = {"statut": "confirmation_requise", "recapitulatif": resultat}
    trace["statut"] = resultat.get("statut")
    trace["resultat"] = resultat
    return resultat
