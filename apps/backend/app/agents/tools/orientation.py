import re
from dataclasses import dataclass, replace
from datetime import date

from sqlalchemy.orm import Session

from app.agents.orientation_profile import OrientationProfile
from app.agents.tools.admission import admission_result, published_admission
from app.agents.tools.programs import programme_passage, published_programmes, words
from app.services import catalog
from app.services.intent import subject_of
from app.services.retrieval import Passage

_COMPATIBILITY = {
    "eligible": "Compatible selon les informations disponibles",
    "not_eligible": "Non compatible selon les informations publiées",
    "undetermined": "Compatibilité indéterminée",
}
_PRIORITY = {"eligible": 0, "undetermined": 1, "not_eligible": 2}
_CRITERIA = {
    "bac_section": "Section du baccalauréat",
    "min_bac_average": "Moyenne minimale au baccalauréat",
    "prerequisites": "Autres prérequis publiés",
}
_GOAL_STOP = frozenset(
    {
        "travailler",
        "devenir",
        "obtenir",
        "faire",
        "formation",
        "etudes",
        "dans",
        "pour",
        "avec",
        "avoir",
        "poursuivre",
        "souhaite",
        "professionnel",
        "academique",
    }
)
_LIMIT = 5
_REQUIRED_LEVEL = re.compile(r"(?im)^\s*niveau requis\s*:\s*bac\s*\+\s*([1-8])\s+minimum\s*\.?\s*$")
_VALIDATED_LEVEL = re.compile(r"\bbac\s*\+\s*([1-8])\s+valid[ée]\b", re.I)
_REQUIRED_DIPLOMA = re.compile(r"(?im)^\s*dipl[ôo]me requis\s*:\s*([^.;\n]+)\.?\s*$")
_ACQUIRED = re.compile(r"\b(?:obtenu[e]?|valid[ée][e]?|en poche)\b", re.I)
_ARTICLE = re.compile(r"^\s*(?:une?|le|la|the)\s+", re.I)


@dataclass(frozen=True)
class Recommendation:
    programme: Passage
    admission: Passage | None
    assessment: catalog.Eligibility
    reason: str
    profile_satisfied: tuple[str, ...] = ()
    profile_failed: tuple[str, ...] = ()
    profile_unknown: tuple[str, ...] = ()

    @property
    def explanation(self) -> str:
        satisfied = [*self.profile_satisfied]
        satisfied.extend(_CRITERIA[item.criterion] for item in self.assessment.checks if item.met)
        failed = [*self.profile_failed]
        failed.extend(_CRITERIA[item.criterion] for item in self.assessment.checks if not item.met)
        unknown = [*self.profile_unknown, *(_CRITERIA[item] for item in self.assessment.unverified)]
        if self.admission is None:
            unknown.append("Conditions d’admission non publiées ou indisponibles")
        return "\n".join(
            (
                f"**{_COMPATIBILITY[self.assessment.status]}**",
                self.reason,
                f"Prérequis satisfaits : {', '.join(satisfied) or 'aucun critère confirmé'}.",
                f"Prérequis non satisfaits : {', '.join(failed) or 'aucun écart mesuré'}.",
                f"À vérifier : {', '.join(unknown) or 'décision de l’établissement'}.",
            )
        )


@dataclass(frozen=True)
class OrientationResult:
    recommendations: tuple[Recommendation, ...] = ()
    truncated: bool = False


def _goal_match(goal: str, evidence: str) -> set[str]:
    candidates = {word for word in words(goal) if len(word) > 3} - _GOAL_STOP
    return candidates & set(words(evidence))


def _checks(requirements: catalog.Requirements | None, profile: OrientationProfile):
    satisfied, failed, unknown = [], [], []
    if requirements and requirements.prerequisites:
        residual = requirements.prerequisites
        if minimum := _REQUIRED_LEVEL.search(residual):
            label = f"Niveau publié : bac+{minimum[1]} minimum"
            attained = _VALIDATED_LEVEL.search(profile.level or "")
            if attained is None:
                unknown.append(label)
            elif int(attained[1]) >= int(minimum[1]):
                satisfied.append(label)
            else:
                failed.append(label)
            residual = _REQUIRED_LEVEL.sub("", residual, count=1)
        if diploma := _REQUIRED_DIPLOMA.search(residual):
            label = f"Diplôme publié : {diploma[1].strip()}"
            statement = profile.diploma or ""
            declared = words(_ARTICLE.sub("", _ACQUIRED.sub("", statement)))
            expected = words(_ARTICLE.sub("", diploma[1]))
            if _ACQUIRED.search(statement) and declared == expected:
                satisfied.append(label)
            else:
                unknown.append(label)
            residual = _REQUIRED_DIPLOMA.sub("", residual, count=1)
        requirements = replace(requirements, prerequisites=residual.strip() or None)
    assessment = catalog.assess_eligibility(requirements, profile.bac_section, profile.bac_average)
    if failed:
        assessment = replace(assessment, status="not_eligible")
    elif unknown and assessment.status == "eligible":
        assessment = replace(assessment, status="undetermined")
    return assessment, tuple(satisfied), tuple(failed), tuple(unknown)


def compare_programmes(session: Session, profile: OrientationProfile) -> OrientationResult:
    if profile.clarification() or profile.domain is None or profile.goal is None:
        return OrientationResult()
    domains = tuple(
        dict.fromkeys(
            domain.strip() for domain in re.split(r"[,/]", profile.domain) if domain.strip()
        )
    )
    if not domains:
        return OrientationResult()
    programmes = {}
    truncated = len(domains) > 3
    for domain in domains[:3]:
        filters = catalog.ProgramFilters(
            institution=profile.institution_code,
            type=profile.program_type,
            q=subject_of(domain) or domain,
        )
        published, total = published_programmes(session, filters)
        truncated |= total > len(published)
        for program in published:
            programmes.setdefault(program.id, (program, domain))

    today = date.today()
    recommendations = []
    for program, domain in programmes.values():
        requirements = published_admission(program, today)
        assessment, satisfied, failed, unknown = _checks(requirements, profile)
        availability = admission_result(program, requirements)
        goal_terms = _goal_match(profile.goal, program.career_outcomes or "")
        reason = f"Formation trouvée dans le catalogue pour la recherche « {domain} »."
        if profile.program_type:
            reason += f" Le type publié correspond au type demandé ({profile.program_type.value})."
        if goal_terms:
            reason += f" Les débouchés publiés citent : {', '.join(sorted(goal_terms))}."
        else:
            reason += " Le lien avec ton objectif précis reste à vérifier."
        recommendations.append(
            (
                _PRIORITY[assessment.status],
                not bool(goal_terms),
                Recommendation(
                    programme_passage(program, include_careers=True),
                    availability.evidence,
                    assessment,
                    reason,
                    satisfied,
                    failed,
                    unknown,
                ),
            )
        )
    recommendations.sort(key=lambda item: item[:2])
    return OrientationResult(
        tuple(item[2] for item in recommendations[:_LIMIT]),
        truncated=truncated or len(recommendations) > _LIMIT,
    )
