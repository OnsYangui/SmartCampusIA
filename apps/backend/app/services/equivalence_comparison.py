"""SA-71 — Compares the candidate's subjects with the engineering curriculum.

The official subjects are those of the target programme offered today (SA-96), track by
track: the common core plus the subjects of one track (GLID, SDIA, ARSI...). Each criterion
is used when both sides give it:

- contents: cosine similarity (bge-m3) between the official subject and the candidate's
  subject, its name alone or with its description; the same name (singular or plural)
  counts as 1. Below LEXICAL_BYPASS, the two names must also share a meaningful word: on
  short titles bge-m3 gives ~0.75 to unrelated subjects ("Systèmes logiques" and "Réseaux
  informatiques"), while true pairs share a word ("Recherche opérationnelle"). The official
  subject is compared by its French name and by its English one (`name_en`): across
  languages bge-m3 scores short titles low ("Operating Systems" and "Système
  d'Exploitation": 0.57), so a transcript in English is compared with the English names;
- credits: the candidate's credits against the official ones (fewer credits, partial cover);
- hours and skills: the catalogue does not give them yet (the official plan gives the ECTS
  only), so they are listed as not available rather than guessed.

Each candidate subject covers at most one official subject per track (best pairs first).
The indicative rate is the share of the track's credits covered. Nothing here is a decision:
each run is recorded in the report of the request (SA-72), that the academic manager validates
or refuses.
"""

import math
import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.models import (
    EquivalenceAnalysis,
    EquivalenceCourse,
    EquivalenceMatch,
    EquivalenceReport,
    EquivalenceRequest,
    ProgramSpecialty,
    Subject,
)
from app.services.catalog import offered
from app.services.equivalence_extraction import course_key
from app.services.equivalences import require_active_consent
from app.services.indexing import Embedder

ANALYZED = "analyzed"
TO_REVIEW = "to_review"  # SA-72: the report waits for the academic manager
DESCRIPTION_CHARS = 400  # beyond, the description drowns the name in the vector
LEXICAL_BYPASS = 0.90  # from this similarity, no shared word is needed (other wording, language)
STEM = 6  # "informatique" and "informatiques", "professionnel" and "professionnelle" meet
# Words that say nothing of the contents: articles, and the generic words of course titles.
EMPTY_WORDS = frozenset(
    {
        *("a", "au", "aux", "d", "de", "des", "du", "en", "et", "l", "la", "le", "les"),
        *("pour", "sous", "sur", "un", "une", "dans", "avec"),
        *("the", "and", "of", "to", "for", "in", "on", "with", "an"),
        *("preparation", "introduction", "initiation", "fondamentaux", "notions"),
        *("avance", "avancee", "general", "generale", "module", "cours", "atelier"),
        *("advanced", "fundamentals", "basics", "course", "workshop"),
        *("informatique", "computer", "computing"),  # in half the titles: says nothing
        *("ii", "iii", "iv"),
    }
)
CRITERIA = {
    "contents": "Noms et descriptifs des matières comparés par similarité sémantique (bge-m3), "
    "au nom français et au nom anglais de la matière officielle ; sous 0,90, les deux noms "
    "doivent aussi avoir un mot significatif en commun.",
    "credits": "Crédits du candidat comparés aux crédits ECTS du plan d'études.",
    "hours": "Non disponible : le plan d'études officiel ne publie pas les volumes horaires.",
    "skills": "Non disponible : le catalogue ne décrit pas encore les compétences visées.",
}


@dataclass(frozen=True)
class Thresholds:
    strong: float  # at or above: the contents match
    partial: float  # at or above (below strong): the contents match in part


@dataclass
class Match:
    subject: Subject
    course: EquivalenceCourse | None
    similarity: float | None
    credits_ratio: Decimal | None
    coverage: Decimal
    verdict: str  # equivalent, partial, missing


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return max(0.0, min(1.0, dot / norm)) if norm else 0.0


def _singular(word: str) -> str:
    return word[:-1] if len(word) > 3 and word[-1] in "sx" else word


def same_name(a: str, b: str) -> bool:
    """Same name once accents, case, punctuation and plurals are set aside."""
    return [_singular(w) for w in course_key(a).split()] == [
        _singular(w) for w in course_key(b).split()
    ]


def meaningful_words(name: str) -> set[str]:
    """Stems of the words that tell the contents (no articles, numbers or generic words)."""
    return {
        _singular(word)[:STEM]
        for word in course_key(name).split()
        if not {word, _singular(word)} & EMPTY_WORDS and not word.isdigit() and len(word) > 1
    }


def course_texts(course: EquivalenceCourse) -> list[str]:
    """The name alone, and with the description when there is one."""
    texts = [course.name]
    if course.description:
        texts.append(f"{course.name}. {course.description[:DESCRIPTION_CHARS]}")
    return texts


def subject_names(subject: Subject) -> list[str]:
    """The French name, and the English one when the plan gives it."""
    return [subject.name, subject.name_en] if subject.name_en else [subject.name]


def name_score(course: EquivalenceCourse, name: str, vectors: dict[str, list[float]]) -> float:
    """Similarity of a candidate subject with one name of an official subject."""
    if same_name(course.name, name):
        return 1.0
    score = max(cosine(vectors[text], vectors[name]) for text in course_texts(course))
    if score < LEXICAL_BYPASS and not (meaningful_words(course.name) & meaningful_words(name)):
        return 0.0  # close vectors, but no word in common: not the same subject
    return score


def similarities(
    subjects: list[Subject], courses: list[EquivalenceCourse], embed: Embedder
) -> dict[tuple[uuid.UUID, uuid.UUID], float]:
    """Similarity of every (course, subject) pair; each distinct text is embedded once."""
    texts = sorted(
        {name for subject in subjects for name in subject_names(subject)}
        | {text for course in courses for text in course_texts(course)}
    )
    vectors = dict(zip(texts, embed(texts), strict=True)) if texts else {}
    return {
        (course.id, subject.id): max(
            name_score(course, name, vectors) for name in subject_names(subject)
        )
        for course in courses
        for subject in subjects
    }


def credits_ratio(course: EquivalenceCourse, subject: Subject) -> Decimal | None:
    """Candidate's credits / official credits, unrounded (None when one side is unknown)."""
    if course.credits is None or not subject.credits:
        return None
    return Decimal(course.credits) / Decimal(subject.credits)


def judge(
    subject: Subject, course: EquivalenceCourse, similarity: float, thresholds: Thresholds
) -> Match:
    """Full cover when the contents match and the credits are enough; part of it otherwise."""
    ratio = credits_ratio(course, subject)
    contents = Decimal(1) if similarity >= thresholds.strong else Decimal("0.5")
    amount = Decimal(1) if ratio is None else min(ratio, Decimal(1))
    coverage = (contents * amount).quantize(Decimal("0.001"))
    if coverage == 0:
        return Match(subject, None, None, None, Decimal(0), "missing")
    verdict = "equivalent" if coverage == 1 else "partial"
    shown = None if ratio is None else min(ratio, Decimal("9.99")).quantize(Decimal("0.01"))
    return Match(subject, course, round(similarity, 3), shown, coverage, verdict)


def match_track(
    subjects: list[Subject],
    courses: list[EquivalenceCourse],
    scores: dict[tuple[uuid.UUID, uuid.UUID], float],
    thresholds: Thresholds,
) -> list[Match]:
    """Best pairs first; a candidate subject covers one official subject at most."""
    order = {subject.id: index for index, subject in enumerate(subjects)}
    pairs = sorted(
        (
            (score, order[subject.id], course, subject)
            for course in courses
            for subject in subjects
            if (score := scores[(course.id, subject.id)]) >= thresholds.partial
        ),
        key=lambda pair: (-pair[0], pair[1]),
    )
    found: dict[uuid.UUID, Match] = {}
    used: set[uuid.UUID] = set()
    for score, _, course, subject in pairs:
        if subject.id in found or course.id in used:
            continue
        match = judge(subject, course, score, thresholds)
        if match.course is not None:
            found[subject.id] = match
            used.add(course.id)
    return [
        found.get(subject.id) or Match(subject, None, None, None, Decimal(0), "missing")
        for subject in subjects
    ]


def rate_of(matches: list[Match], by_credits: bool) -> tuple[Decimal, Decimal, Decimal]:
    """(rate in %, weight covered, total weight) of some subjects."""

    def weight(match: Match) -> Decimal:
        return Decimal(match.subject.credits) if by_credits else Decimal(1)

    total = sum((weight(match) for match in matches), Decimal(0))
    covered = sum((weight(match) * match.coverage for match in matches), Decimal(0))
    rate = (covered * 100 / total).quantize(Decimal("0.1")) if total else Decimal(0)
    return rate, covered.quantize(Decimal("0.1")), total


def summarize(track: ProgramSpecialty | None, matches: list[Match]) -> dict:
    """Indicative rate: credits covered / credits of the track (subjects counted if no credits).

    The rate is also given year by year: a candidate is often admitted in a given year.
    """
    by_credits = all(match.subject.credits for match in matches)
    rate, covered, total = rate_of(matches, by_credits)
    years = sorted({match.subject.study_year for match in matches})
    return {
        "track_id": str(track.id) if track else None,
        "track_code": track.code if track else None,
        "track_name": track.name if track else None,
        "rate": float(rate),
        "basis": "credits" if by_credits else "subjects",
        "total": float(total),
        "covered": float(covered),
        "by_year": [
            {"study_year": year, "rate": float(rate_of(rows, by_credits)[0])}
            for year in years
            if (rows := [match for match in matches if match.subject.study_year == year])
        ],
        **{
            verdict: sum(1 for match in matches if match.verdict == verdict)
            for verdict in ("equivalent", "partial", "missing")
        },
    }


def curriculum(
    session: Session, program_id: uuid.UUID
) -> list[tuple[ProgramSpecialty | None, list[Subject]]]:
    """The subjects offered today, track by track (one group without tracks)."""
    tracks: list[ProgramSpecialty | None] = list(
        session.scalars(
            select(ProgramSpecialty)
            .where(ProgramSpecialty.program_id == program_id, offered(ProgramSpecialty))
            .order_by(ProgramSpecialty.code)
        )
    ) or [None]
    groups = []
    for track in tracks:
        common = Subject.specialty_id.is_(None)
        subjects = list(
            session.scalars(
                select(Subject)
                .where(
                    Subject.program_id == program_id,
                    offered(Subject),
                    or_(common, Subject.specialty_id == track.id) if track else common,
                )
                .order_by(Subject.study_year, Subject.semester.nulls_first(), Subject.name)
            )
        )
        if subjects:
            groups.append((track, subjects))
    return groups


def analyze(
    session: Session,
    request: EquivalenceRequest,
    courses: list[EquivalenceCourse],
    embed: Embedder,
    thresholds: Thresholds,
) -> EquivalenceAnalysis:
    """Compares, stores the result (kept with the earlier ones) and marks the request analysed.

    The report of the request (SA-72) presents this new result, to be examined; once the
    academic manager has decided, the request is no longer analysed again.
    """
    if request.status == "draft":
        raise ConflictError(
            "Soumettez d'abord le dossier : la pré-analyse porte sur sa version finale"
        )
    require_active_consent(
        session, request.candidate_id, lock=False
    )  # nothing to compute for nothing
    report = report_of(session, request)
    if report is not None and report.status != TO_REVIEW:
        raise ConflictError("Le responsable a déjà pris sa décision sur ce dossier")
    if request.target_program_id is None:
        raise ConflictError("Le dossier n'indique pas de cycle ingénieur visé")
    groups = curriculum(session, request.target_program_id)
    if not groups:
        raise ConflictError("Le plan d'études de ce cycle n'est pas encore publié")
    all_subjects = list({s.id: s for _, subjects in groups for s in subjects}.values())
    scores = similarities(all_subjects, courses, embed)
    # Share-locked until the commit: a withdrawal waits, then redacts what is written here.
    require_active_consent(session, request.candidate_id, lock=True)

    analysis = EquivalenceAnalysis(
        request_id=request.id,
        program_id=request.target_program_id,
        embedding_model=getattr(embed, "model", "inconnu"),
        strong_threshold=Decimal(str(thresholds.strong)).quantize(Decimal("0.01")),
        partial_threshold=Decimal(str(thresholds.partial)).quantize(Decimal("0.01")),
        summary=[],
    )
    session.add(analysis)
    session.flush()
    summary = []
    for track, subjects in groups:
        matches = match_track(subjects, courses, scores, thresholds)
        summary.append(summarize(track, matches))
        session.add_all(
            EquivalenceMatch(
                analysis_id=analysis.id,
                track_id=track.id if track else None,
                subject_id=match.subject.id,
                course_id=match.course.id if match.course else None,
                subject_name=match.subject.name,
                study_year=match.subject.study_year,
                semester=match.subject.semester,
                subject_credits=match.subject.credits,
                similarity=Decimal(str(match.similarity)) if match.similarity is not None else None,
                credits_ratio=match.credits_ratio,
                coverage=match.coverage,
                verdict=match.verdict,
            )
            for match in matches
        )
    analysis.summary = summary
    request.status = ANALYZED
    if report is None:
        session.add(EquivalenceReport(request_id=request.id, analysis_id=analysis.id))
    else:
        report.analysis_id = analysis.id
    session.commit()
    return analysis


def report_of(session: Session, request: EquivalenceRequest) -> EquivalenceReport | None:
    return session.scalar(
        select(EquivalenceReport).where(EquivalenceReport.request_id == request.id)
    )


def latest(session: Session, request: EquivalenceRequest) -> EquivalenceAnalysis | None:
    return session.scalar(
        select(EquivalenceAnalysis)
        .where(EquivalenceAnalysis.request_id == request.id)
        .order_by(EquivalenceAnalysis.created_at.desc(), EquivalenceAnalysis.id)
        .limit(1)
    )


def matches_of(session: Session, analysis: EquivalenceAnalysis) -> list[EquivalenceMatch]:
    return list(
        session.scalars(
            select(EquivalenceMatch)
            .where(EquivalenceMatch.analysis_id == analysis.id)
            .order_by(
                EquivalenceMatch.study_year,
                EquivalenceMatch.semester.nulls_first(),
                EquivalenceMatch.subject_name,
            )
        )
    )


def view_analysis(
    session: Session, analysis: EquivalenceAnalysis, courses: list[EquivalenceCourse]
) -> dict:
    """The stored result, track by track, with the missing subjects and the unused courses."""
    by_id = {course.id: course for course in courses}
    matches = matches_of(session, analysis)
    tracks = []
    for entry in analysis.summary:
        track_id = uuid.UUID(entry["track_id"]) if entry["track_id"] else None
        rows = [match for match in matches if match.track_id == track_id]
        used = {match.course_id for match in rows}
        tracks.append(
            {
                **entry,
                "subjects": [
                    {
                        "subject_id": row.subject_id,
                        "name": row.subject_name,
                        "study_year": row.study_year,
                        "semester": row.semester,
                        "credits": row.subject_credits,
                        "verdict": row.verdict,
                        "similarity": row.similarity,
                        "credits_ratio": row.credits_ratio,
                        "coverage": row.coverage,
                        "course": by_id.get(row.course_id) if row.course_id else None,
                    }
                    for row in rows
                ],
                "missing_subjects": [row.subject_name for row in rows if row.verdict == "missing"],
                "unused_courses": [course for course in courses if course.id not in used],
            }
        )
    return {
        "id": analysis.id,
        "request_id": analysis.request_id,
        "created_at": analysis.created_at,
        "embedding_model": analysis.embedding_model,
        "thresholds": {
            "strong": analysis.strong_threshold,
            "partial": analysis.partial_threshold,
        },
        "criteria": CRITERIA,
        "tracks": tracks,
    }
