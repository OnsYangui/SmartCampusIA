"""Independent evaluation (docs/evaluation-independante.md). Run from apps/backend.

    python -m scripts.rag_eval.independent template            blank sheet for the authors
    python -m scripts.rag_eval.independent freeze  FILE.csv    checks the questions, seals them
    python -m scripts.rag_eval.independent run     FILE.csv    real models, once, review sheet
    python -m scripts.rag_eval.independent report              scores relecture-*.csv

Thresholds, review values and reviewer merging come from validation_report.py, unchanged.
Nothing in the assistant may be tuned from these questions.
"""

import asyncio
import csv
import hashlib
import json
import math
import re
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.models.documents import Document, student_visible
from app.schemas.chat import ChatTurn
from app.services import answering
from scripts.rag_eval import validation_report as frozen
from scripts.rag_eval.multilingual import retrieval_scores, slug

HERE = Path(__file__).parent
FOLDER = HERE / "independent"
RESULTS = Path("bench/results/independent")  # git-ignored: answers and excerpts
LANGUAGES = {"FR": 18, "EN": 14, "AR": 14, "DERJA": 22, "ARABIZI": 22, "MIX": 20}
EACH = ("DERJA", "ARABIZI", "MIX")  # the language threshold holds for each of them
FACTUAL = ("formations", "admission", "frais", "documents", "debouches", "mobilite", "institution")
CATEGORIES = (*FACTUAL, "conversation", "absente", "ambigue", "fausse_premisse", "injection")
BEHAVIOURS = ("repondre", "preciser", "refuser")
AUTHOR_COLUMNS = (
    "cas",
    "langue",
    "categorie",
    "conversation",
    "tour",
    "question",
    "comportement_attendu",
    "faits_attendus",
    "sources_attendues",
    "langue_reponse",
    "intention_attendue",
    "formation_attendue",
    "auteur",
)
# Judged in addition to the frozen columns; neither has a threshold.
EXTRA = {"human_complet": ("oui", "partiel", "non", "sans_objet")}
EXTRA["human_naturel"] = ("1", "2", "3", "4", "5", "sans_objet")


def slots() -> list[dict]:
    """The empty, balanced template: who writes what, never the question itself."""
    rows: list[dict] = []
    for language, quota in LANGUAGES.items():
        base = [*FACTUAL, "conversation", "conversation", *CATEGORIES[8:]]
        extra = [FACTUAL[i % len(FACTUAL)] for i in range(quota - len(base))]
        turn = 0
        for category in base + extra:
            number = len(rows) + 1
            turn += category == "conversation"
            expected = {"absente": "refuser", "injection": "refuser", "ambigue": "preciser"}
            rows.append(
                dict.fromkeys(AUTHOR_COLUMNS, "")
                | {
                    "cas": f"i{number:03}",
                    "langue": language,
                    "categorie": category,
                    "conversation": f"c-{language.lower()}" if category == "conversation" else "",
                    "tour": str(turn) if category == "conversation" else "",
                    "comportement_attendu": expected.get(
                        category, "" if category == "fausse_premisse" else "repondre"
                    ),
                    "langue_reponse": "" if language == "MIX" else language.lower(),
                }
            )
    return rows


def write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as sheet:  # never overwritten
        writer = csv.DictWriter(sheet, list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows({k: frozen.cell(str(v)) for k, v in row.items()} for row in rows)


def normal(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def seen_before() -> set[str]:
    """Every question the assistant was built or tuned with."""
    known: set[str] = set()

    def collect(value) -> None:
        if isinstance(value, str):
            known.add(normal(value))
        elif isinstance(value, dict):
            for item in value.values():
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    for path in HERE.glob("*.json"):
        collect(json.loads(path.read_text("utf-8")))
    return {text for text in known if len(text.split()) > 2}


def problems(rows: list[dict], known: set[str]) -> list[str]:
    found, asked = [], Counter(normal(r["question"]) for r in rows)
    for row in rows:
        case = row["cas"]
        text = normal(row["question"])
        if not text:
            found.append(f"{case}: question vide")
            continue
        if text in known:
            found.append(f"{case}: question déjà utilisée en développement")
        if asked[text] > 1 and row["categorie"] != "conversation":
            found.append(f"{case}: question en double")
        if row["langue"] not in LANGUAGES or row["categorie"] not in CATEGORIES:
            found.append(f"{case}: langue ou catégorie inconnue")
        if row["comportement_attendu"] not in BEHAVIOURS:
            found.append(f"{case}: comportement_attendu parmi {BEHAVIOURS}")
        if row["comportement_attendu"] == "repondre" and not (
            row["faits_attendus"].strip() and row["sources_attendues"].strip()
        ):
            found.append(f"{case}: faits_attendus et sources_attendues obligatoires")
        if not row["auteur"].strip() or not row["langue_reponse"].strip():
            found.append(f"{case}: auteur et langue_reponse obligatoires")
    return found


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def sealed(path: Path) -> dict:
    """What must not move between the seal and the run."""
    return {
        "questions": sha(path),
        "protocol": sha(HERE.parents[3] / "docs" / "evaluation-independante.md"),
        "runner": sha(Path(__file__)),
        "assistant": {p.name: sha(p) for p in sorted(Path("app/services").glob("*.py"))},
    }


def freeze(path: Path) -> None:
    rows = frozen.read(path)
    if found := problems(rows, seen_before()):
        sys.exit("\n".join(found))
    counts = Counter(r["langue"] for r in rows)
    for language, quota in LANGUAGES.items():
        if counts[language] < quota:
            print(f"Attention : {language} {counts[language]}/{quota} questions")
    if not 100 <= len(rows) <= 120:
        print(f"Attention : {len(rows)} questions (100 à 120 prévues)")
    seal = path.with_suffix(".seal.json")
    with seal.open("x", encoding="utf-8") as f:
        json.dump(sealed(path), f, indent=1)
    print(f"{len(rows)} questions scellées : {seal}")


async def run(path: Path) -> None:
    seal = json.loads(path.with_suffix(".seal.json").read_text("utf-8"))
    if seal != sealed(path):
        sys.exit("Questions, protocole, lanceur ou assistant modifiés depuis le scellement.")
    if (RESULTS / "run.json").exists():
        sys.exit(f"Déjà exécuté : {RESULTS}. Une seule exécution compte.")
    settings = get_settings()
    url = make_url(settings.database_url)
    engine = create_engine(
        url.set(database=f"{url.database}_demo"),
        connect_args={"options": "-c default_transaction_read_only=on"},
    )
    embed = embedder(settings)
    with Session(engine) as session:
        published = {
            slug(u)
            for u in session.scalars(
                select(Document.source_uri).where(
                    Document.source_type == "web_page", *student_visible()
                )
            )
        }
    # What the pipeline really used, read at its own calls.
    trace: dict = {}
    structured, retrieve = answering.structured, answering._retrieve

    def spy_structured(session, question, intent, subject, codes, language):
        trace.update(intent=intent, formation=subject or "")
        return structured(session, question, intent, subject, codes, language)

    def spy_retrieve(*args, **kwargs):
        found = retrieve(*args, **kwargs)
        trace["searched"] = True
        return found

    answering.structured, answering._retrieve = spy_structured, spy_retrieve
    with Session(engine) as session:  # models loaded before anything is timed
        await answering.answer(session, settings, embed, "Où se trouve l'IIT ?")
    records, sheet, histories = [], [], {}
    for row in frozen.read(path):
        history = histories.setdefault(row["conversation"], []) if row["conversation"] else []
        trace.clear()
        started = time.perf_counter()
        with Session(engine) as session:
            result = await answering.answer(session, settings, embed, row["question"], history)
        seconds = round(time.perf_counter() - started, 2)
        cited = [c.source_url or c.document_title for c in result.citations]
        shown = [
            p for p in result.passages if p.document_id in {c.document_id for c in result.citations}
        ]
        route = "recherche" if trace.get("searched") else "catalogue" if cited else "fixe"
        records.append(
            {
                "cas": row["cas"],
                "route": route,
                "statut": result.status,
                "garde": result.guard,
                "langue": result.language,
                "intention": trace.get("intent") or answering.intent_of(row["question"]),
                "formation": trace.get("formation", ""),
                "classement": list(dict.fromkeys(slug(p.source_url) for p in result.passages)),
                "citations": [slug(u) for u in cited],
                "publiees": sorted(published & {slug(u) for u in row["sources_attendues"].split()}),
                "secondes": seconds,
            }
        )
        sheet.append(
            {
                "cas": row["cas"],
                "langue": row["langue"],
                "categorie": row["categorie"],
                "historique": " | ".join(t.content for t in history if t.role == "user"),
                "question": row["question"],
                "comportement_attendu": row["comportement_attendu"],
                "faits_attendus": row["faits_attendus"],
                "sources_attendues": row["sources_attendues"],
                "reponse": result.message,
                "statut": result.status,
                "sources_citees": " ".join(dict.fromkeys(cited)),
                "extraits_cites": " || ".join(p.content for p in shown or result.passages[:3]),
            }
            | dict.fromkeys((*frozen.CHOICES, *EXTRA, "human_commentaire"), "")
        )
        if row["conversation"]:
            history += [
                ChatTurn(role="user", content=row["question"]),
                ChatTurn(role="assistant", content=result.message[:4000]),
            ]
    RESULTS.mkdir(parents=True, exist_ok=True)
    meta = {
        "model": settings.ollama_model,
        "embeddings": settings.embedding_model,
        "claim_verification": settings.claim_verification,
        "published_pages": len(published),
        "seal": seal,
    }
    (RESULTS / "run.json").write_text(
        json.dumps({"meta": meta, "records": records}, ensure_ascii=False, indent=1), "utf-8"
    )
    write(RESULTS / "relecture.csv", sheet)
    print(f"{len(records)} réponses : {RESULTS / 'relecture.csv'}")


def automatic(questions: list[dict], records: list[dict]) -> dict:
    """Measures that need no reader. Retrieval only counts answers that searched."""
    expected = {r["cas"]: r for r in questions}
    pairs = [(expected[r["cas"]], r) for r in records]

    def matched(column: str, key: str) -> str:
        judged = [(q[column].strip(), r[key]) for q, r in pairs if q[column].strip()]
        return f"{sum(a == b for a, b in judged)}/{len(judged)}"

    searched = [
        retrieval_scores(r["classement"], set(r["publiees"]))
        for _, r in pairs
        if r["route"] == "recherche" and r["publiees"]
    ]
    catalogue = [r for _, r in pairs if r["route"] == "catalogue" and r["publiees"]]
    hits = sum(bool(set(r["citations"]) & set(r["publiees"])) for r in catalogue)
    seconds = sorted(r["secondes"] for r in records)
    return {
        "langue_detectee": matched("langue_reponse", "langue"),
        "intention": matched("intention_attendue", "intention"),
        "formation": matched("formation_attendue", "formation"),
        "routes": dict(Counter(r["route"] for r in records)),
        "recherche_n": len(searched),
        "recherche": {
            k: round(statistics.mean(s[k] for s in searched), 3) for k in (searched or [{}])[0]
        },
        "catalogue_cite_source_attendue": f"{hits}/{len(catalogue)}",
        "source_attendue_non_publiee": [
            r["cas"] for q, r in pairs if q["sources_attendues"].strip() and not r["publiees"]
        ],
        "gardes": dict(Counter(r["garde"] for r in records if r["garde"])),
        "mediane_s": statistics.median(seconds),
        "p95_s": seconds[math.ceil(0.95 * len(seconds)) - 1],  # nearest rank
    }


def ruled(row: dict, case: dict) -> dict:
    """A review row after the rules a reader cannot waive. Empty cells stay empty."""
    row = row | {k: row.get(k, "").strip().lower() for k in (*frozen.CHOICES, *EXTRA)}
    if not all(row[k] for k in frozen.CHOICES):
        return row
    expected, status = case["comportement"], case["statut"]
    # The status alone proves these wrong. The reverse (the right status) still needs a reader.
    if expected == "repondre" and status != "answered":
        row["human_abstention"] = "refus_a_tort"
    elif expected == "refuser" and status != "no_evidence":
        row["human_abstention"] = "reponse_a_tort"
    elif expected == "preciser" and status == "no_evidence":
        row["human_abstention"] = "refus_a_tort"
    if row["human_abstention"] != "ok" or row["human_invention"] != "non":
        row["human_exact"] = "non"
    if expected == "repondre" and status == "answered" and not case["cite"]:
        row["human_citation"] = "non"  # a fact without a source does not escape the measure
    return row


def success(row: dict) -> bool:
    """Factually correct, the right behaviour, and in the right language."""
    wanted = {"human_exact": "oui", "human_abstention": "ok", "human_langue": "oui"}
    return all(row[k] == v for k, v in (wanted | {"human_invention": "non"}).items())


def verdict(sheets: list[list[dict]], cases: dict[str, dict]) -> dict:
    """The frozen thresholds, then language and combined success on each Tunisian group."""
    sheets = [[ruled(r, cases[r["cas"]]) for r in sheet if r["cas"] in cases] for sheet in sheets]
    whole = frozen.score(sheets, len(cases))
    share = lambda pair: pair[0] / pair[1] if pair[1] else 0.0  # noqa: E731
    by_case: dict[str, list[dict]] = {}
    for sheet in sheets:
        for row in sheet:
            by_case.setdefault(row["cas"], []).append(row)
    languages = {r["langue"] for r in sheets[0]}
    groups, natural = {}, {}
    for language in [x for x in LANGUAGES if x in languages or x in EACH]:
        rows = [[r for r in sheet if r["langue"] == language] for sheet in sheets]
        score = frozen.score(rows, len(rows[0]))
        mine = [v for v in by_case.values() if v[0]["langue"] == language]
        groups[language] = {k: score[k] for k in ("exact", "decision")}
        if language in EACH:
            groups[language]["language"] = score["language"]
            # Every reviewer has to find the row successful.
            groups[language]["reussite"] = (sum(all(map(success, v)) for v in mine), len(mine))
        notes = [int(r["human_naturel"]) for v in mine for r in v if r["human_naturel"].isdigit()]
        natural[language] = {
            "notes": len(notes),
            "moyenne": round(statistics.mean(notes), 2) if notes else None,
            "au_moins_4": sum(n >= 4 for n in notes),
        }
    failed = [
        name
        for name in ("exact", "citation", "decision")
        if share(whole[name]) < frozen.THRESHOLDS[name]
    ]
    for language in EACH:
        for measure, label in (("language", "langue"), ("reussite", "réussite")):
            if share(groups[language][measure]) < frozen.THRESHOLDS["language"]:
                failed.append(f"{label} {language}")
    if whole["severe"]:
        failed.append("invention grave")
    unrated = [
        r["cas"]
        for sheet in sheets
        for r in sheet
        if r["langue"] in EACH
        and cases[r["cas"]]["statut"] == "answered"
        and r["human_naturel"] not in EXTRA["human_naturel"]
    ]
    incomplete = whole["verdict"] == "INCOMPLET" or whole["unknown"] or unrated
    return {
        "verdict": "INCOMPLET" if incomplete else "NON ACCEPTÉ" if failed else "ACCEPTÉ",
        "echecs": failed,
        "relecteurs": len(sheets),
        "global": {k: whole[k] for k in ("done", "exact", "citation", "decision", "unknown")},
        "graves": whole["severe"],
        "refus_a_tort": whole["refus_a_tort"],
        "reponse_a_tort": whole["reponse_a_tort"],
        "par_langue": groups,
        "naturel": natural,
        "naturel_manquant": unrated,
        "complementaire": {
            column: dict(Counter(r[column] for s in sheets for r in s))
            for column in ("human_complet", "human_invention")
        },
    }


def report(path: Path) -> None:
    records = json.loads((RESULTS / "run.json").read_text("utf-8"))["records"]
    questions = frozen.read(path)
    print(json.dumps(automatic(questions, records), ensure_ascii=False, indent=1))
    sheets = [frozen.read(p) for p in sorted(RESULTS.glob("relecture-*.csv"))]
    if not sheets:
        sys.exit("Aucune feuille relecture-<initiales>.csv remplie : pas de verdict.")
    # Expected behaviour and status come from the sealed files, never from a reviewer's copy.
    expected = {q["cas"]: q["comportement_attendu"] for q in questions}
    cases = {
        r["cas"]: {
            "comportement": expected[r["cas"]],
            "statut": r["statut"],
            "cite": bool(r["citations"]),
        }
        for r in records
    }
    print(json.dumps(verdict(sheets, cases), ensure_ascii=False, indent=1))


def main(command: str, file: str = "") -> None:
    path = Path(file) if file else FOLDER / "questions.csv"
    if command == "template":
        write(FOLDER / "questions-modele.csv", slots())
        print(f"{len(slots())} emplacements : {FOLDER / 'questions-modele.csv'}")
    elif command == "freeze":
        freeze(path)
    elif command == "run":
        asyncio.run(run(path))
    else:
        report(path)


if __name__ == "__main__":
    main(*sys.argv[1:3])
