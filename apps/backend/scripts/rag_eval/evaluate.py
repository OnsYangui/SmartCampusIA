"""SA-57 / SA-58 benchmark: real PDFs -> bge-m3 -> pgvector -> hybrid search -> grounded answers.

Runs on the isolated test database (`<DATABASE_URL database>_test`, migrated by pytest or
verify.ps1) inside one transaction that is rolled back: development data is never touched.

    cd apps/backend
    uv run python -m scripts.rag_eval.evaluate              # retrieval only (bge-m3)
    uv run python -m scripts.rag_eval.evaluate --answers    # + answers (OLLAMA_MODEL)
    uv run python -m scripts.rag_eval.evaluate --answers --json results.json

See README.md in this folder for the prerequisites, the dataset and how to read the results.
"""

import argparse
import asyncio
import json
import re
import shutil
import statistics
import sys
import tempfile
import time
import unicodedata
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

# Must run before any `app` import: points DATABASE_URL at the isolated test database.
from tests import conftest  # noqa: F401

HERE = Path(__file__).resolve().parent
DATASET = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
ARABIC = re.compile(r"[؀-ۿ]")
LANGUAGES = ["FR", "EN", "AR", "DERJA", "ARABIZI"]
CATEGORIES = ["requirements", "paraphrase", "ambiguity", "procedure", "documents", "fees"]


class TimedEmbedder:
    """Wraps the real embedder to measure the time spent in the model during indexing."""

    def __init__(self, inner) -> None:
        self.inner, self.model, self.seconds, self.texts = inner, inner.model, 0.0, 0

    def __call__(self, texts):
        started = time.perf_counter()
        try:
            return self.inner(texts)
        finally:
            self.seconds += time.perf_counter() - started
            self.texts += len(texts)


def fold(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold()


def section_of(title: str | None) -> str | None:
    match = re.match(r"(\d+)\.", title or "")
    return match[1] if match else None


def matches(passage, expect: list[list[str]], keys: dict) -> bool:
    return any(
        keys.get(passage.document_id) == doc and section_of(passage.section_title) == section
        for doc, section in expect
    )


def script_ok(lang: str, answer: str) -> bool:
    """Language consistency: Arabic script for AR/DERJA, Latin script otherwise."""
    letters = [c for c in answer if c.isalpha()]
    arabic = sum(bool(ARABIC.match(c)) for c in letters) / max(len(letters), 1)
    return arabic > 0.5 if lang in ("AR", "DERJA") else arabic < 0.2


def summarize(ranks: list[int | None]) -> str:
    if not ranks:
        return "-"
    n = len(ranks)
    top1 = sum(r == 1 for r in ranks)
    hit3 = sum(r is not None and r <= 3 for r in ranks)
    hit5 = sum(r is not None and r <= 5 for r in ranks)
    mrr = statistics.mean(1 / r if r else 0 for r in ranks)
    return f"top-1 {top1}/{n} | hit@3 {hit3}/{n} | recall@5 {hit5}/{n} | MRR {mrr:.2f}"


def index_corpus(conn, settings, model, storage: Path) -> tuple[dict, dict]:
    """Indexes the fixtures with the real pipeline: (document id -> key, code -> institution id)."""
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    from app.indexing_worker import indexing_config
    from app.services.indexing import run_pending

    institutions = {
        code: conn.execute(
            text("INSERT INTO institutions (code, name) VALUES (:c, :c) RETURNING id"),
            {"c": f"EVAL-{code}"},
        ).scalar_one()
        for code in ("IIT", "ISB")
    }
    user = conn.execute(
        text(
            "INSERT INTO users (email, password_hash, role)"
            " VALUES ('rag-eval@test.invalid', 'x', 'admin') RETURNING id"
        )
    ).scalar_one()
    keys = {}
    for key, spec in DATASET["documents"].items():
        institution = institutions[spec.get("institution", "IIT")]
        (storage / str(institution)).mkdir(exist_ok=True)
        source_uri = f"{institution}/{spec['file']}"
        shutil.copy(HERE / spec["file"], storage / source_uri)
        document = conn.execute(
            text(
                "INSERT INTO documents (institution_id, title, source_type, source_uri,"
                " content_hash, uploaded_by) VALUES (:i, :t, 'pdf', :u, :h, :by) RETURNING id"
            ),
            {"i": institution, "t": spec["title"], "u": source_uri, "h": key[0] * 64, "by": user},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO document_syncs (document_id, document_version, trigger_type,"
                " status, embedding_model) VALUES (:d, 1, 'upload', 'pending', :m)"
            ),
            {"d": document, "m": settings.embedding_model},
        )
        keys[document] = key

    def session() -> Session:
        return Session(bind=conn, join_transaction_mode="create_savepoint")

    timed = TimedEmbedder(model)
    config = replace(indexing_config(settings), documents_dir=storage)
    started = time.perf_counter()
    outcomes = run_pending(session, config, timed)
    elapsed = time.perf_counter() - started
    if outcomes["succeeded"] != len(keys):
        raise SystemExit(f"Indexation incomplète : {dict(outcomes)}")
    for document, key in keys.items():
        if DATASET["documents"][key]["status"] == "archived":
            conn.execute(
                text("UPDATE documents SET status = 'archived' WHERE id = :d"), {"d": document}
            )
            conn.execute(
                text("UPDATE document_fragments SET is_current = false WHERE document_id = :d"),
                {"d": document},
            )
    count = conn.execute(
        text("SELECT count(*) FROM document_fragments WHERE is_current")
    ).scalar_one()
    per = timed.seconds / max(timed.texts, 1) * 1000
    print(f"Indexation : {len(keys)} PDF, {timed.texts} fragments en {elapsed:.2f} s")
    print(f"  embeddings {timed.seconds:.2f} s ({per:.0f} ms par fragment), {count} courants\n")
    return keys, institutions


def history_of(item: dict) -> list:
    """The conversation before a follow-up question: its earlier student questions."""
    from app.schemas.chat import ChatTurn

    return [ChatTurn(role="user", content=text) for text in item.get("history", [])]


def evaluate_retrieval(db, model, keys: dict, questions: list[dict]) -> dict:
    from app.services.answering import query_vector
    from app.services.retrieval import search

    ranks: dict[str, list] = defaultdict(list)
    embed_ms, search_ms, answerable_best, unanswerable_best = [], [], [], []
    for item in questions:
        t0 = time.perf_counter()
        vector = query_vector(model, item["q"], history_of(item))
        t1 = time.perf_counter()
        passages = search(db, item["q"], vector, limit=5)
        t2 = time.perf_counter()
        embed_ms.append((t1 - t0) * 1000)
        search_ms.append((t2 - t1) * 1000)
        best = max((getattr(p, "similarity", None) or 0 for p in passages), default=0)
        if not item["expect"]:
            unanswerable_best.append(best)
            continue
        answerable_best.append(best)
        rank = next(
            (i for i, p in enumerate(passages, start=1) if matches(p, item["expect"], keys)), None
        )
        for group in {"all", item["lang"], item["category"], item.get("split", "dev")}:
            ranks[group].append(rank)
        if rank != 1:
            print(f"  rang {rank} : [{item['lang']}] {item['id']}")

    print("\nRecherche (questions avec réponse attendue)")
    groups = ["all", "dev", "heldout", "followup", *LANGUAGES, *CATEGORIES, "programs"]
    for group in groups:
        if ranks[group]:
            print(f"  {group:12} {summarize(ranks[group])}")
    print(
        f"  latence : embedding médiane {statistics.median(embed_ms):.0f} ms,"
        f" recherche médiane {statistics.median(search_ms):.1f} ms"
    )
    if answerable_best and unanswerable_best:
        print(
            f"  similarité max : avec réponse min {min(answerable_best):.3f} /"
            f" sans réponse max {max(unanswerable_best):.3f}"
        )
    return {
        "retrieval": {group: summarize(values) for group, values in ranks.items()},
        "embedding_ms": statistics.median(embed_ms),
        "search_ms": statistics.median(search_ms),
    }


def evaluate_answers(db, settings, model, keys: dict, questions: list[dict]) -> dict:
    from app.services.answering import answer

    forbidden = [fold(word) for word in DATASET["forbidden"]]
    rows, latencies, by_lang = [], [], defaultdict(list)
    for item in questions:
        started = time.perf_counter()
        result = asyncio.run(answer(db, settings, model, item["q"], history_of(item)))
        latencies.append(time.perf_counter() - started)
        text = fold(result.message)
        cited = [result.passages[c.number - 1] for c in result.citations]
        correct = [p for p in cited if matches(p, item["expect"], keys)]
        answerable = bool(item["expect"])
        row = {
            "id": item["id"],
            "lang": item["lang"],
            "category": item["category"],
            "split": item.get("split", "dev"),
            "status": result.status,
            "status_ok": (result.status == "answered") == answerable,
            # Was the expected passage among those the model saw? Separates retrieval errors
            # (no) from generation errors (yes, but wrong status, citation or content).
            "evidence_ok": any(matches(p, item["expect"], keys) for p in result.passages)
            if answerable
            else None,
            "citation_precision": len(correct) / len(cited) if cited else None,
            "fact": any(fold(f) in text for f in item["facts"]) if item["facts"] else None,
            "forbidden": [word for word in forbidden if word in text],
            "language_ok": script_ok(item["lang"], result.message),
            "seconds": round(latencies[-1], 2),
            "answer": result.message,
        }
        rows.append(row)
        by_lang[item["lang"]].append(row)
        flag = "" if row["status_ok"] and not row["forbidden"] else "  <<"
        print(
            f"  [{item['lang']:7}] {item['id']:22} {result.status:12} {row['seconds']:5.1f}s{flag}"
        )

    def rate(values: list) -> str:
        known = [v for v in values if v is not None]
        return f"{sum(known)}/{len(known)}" if known else "-"

    def mean(values: list) -> str:
        known = [v for v in values if v is not None]
        return f"{statistics.mean(known):.2f}" if known else "-"

    print("\nRéponses")
    for group, items in [("all", rows), *[(lang, by_lang[lang]) for lang in LANGUAGES]]:
        if not items:
            continue
        answered = [r for r in items if r["status"] == "answered"]
        print(
            f"  {group:8} statut {rate([r['status_ok'] for r in items])}"
            f" | précision citations {mean([r['citation_precision'] for r in answered])}"
            f" | fait attendu {rate([r['fact'] for r in answered])}"
            f" | langue {rate([r['language_ok'] for r in items])}"
            f" | interdits {sum(bool(r['forbidden']) for r in items)}"
        )
    failures = [
        r
        for r in rows
        if r["evidence_ok"] is not None
        and (not r["status_ok"] or r["fact"] is False or (r["citation_precision"] or 1) < 1)
    ]
    retrieval_errors = [r["id"] for r in failures if not r["evidence_ok"]]
    generation_errors = [r["id"] for r in failures if r["evidence_ok"]]
    print(f"  erreurs de recherche (passage attendu absent) : {retrieval_errors or 'aucune'}")
    print(f"  erreurs de génération (passage présent) : {generation_errors or 'aucune'}")
    unanswerable = [r for r in rows if r["evidence_ok"] is None]
    hallucinated = [r for r in unanswerable if r["status"] == "answered" or r["forbidden"]]
    print(f"  hallucinations : {len(hallucinated)}/{len(unanswerable)} questions sans réponse")
    print(f"  latence : médiane {statistics.median(latencies):.1f} s, max {max(latencies):.1f} s")
    return {"answers": rows, "answer_seconds_median": statistics.median(latencies)}


def use_baseline() -> None:
    """The behaviour before the 138-question benchmark: keyword weight 1, no follow-up search."""
    from app.services import answering, retrieval

    retrieval.KEYWORD_WEIGHT = 1.0
    answering.previous_question = lambda question, history: None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--answers", action="store_true", help="évalue aussi les réponses")
    parser.add_argument("--split", choices=["dev", "heldout", "followup"], help="un seul jeu")
    parser.add_argument("--baseline", action="store_true", help="comportement d'avant (référence)")
    parser.add_argument("--json", type=Path, help="écrit les résultats détaillés")
    args = parser.parse_args()

    from sqlalchemy.orm import Session

    from app.core.config import get_settings
    from app.core.db import engine
    from app.indexing_worker import embedder
    from app.services.embeddings import EmbeddingError, EmbeddingUnavailableError

    if not (engine.url.database or "").endswith("_test"):
        print(f"Refusé : la base {engine.url.database!r} n'est pas une base de test.")
        return 2
    if args.baseline:
        use_baseline()
    questions = [q for q in DATASET["questions"] if args.split in (None, q.get("split", "dev"))]
    settings = get_settings()
    model = embedder(settings)
    try:
        model(["échauffement"])  # loads the model, as a running worker would have
    except (EmbeddingUnavailableError, EmbeddingError) as exc:
        print(f"{exc}\nLancez Ollama puis : ollama pull {settings.embedding_model}")
        return 2

    storage = Path(tempfile.mkdtemp(prefix="rag_eval_"))
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            keys, _ = index_corpus(conn, settings, model, storage)
            with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
                results = evaluate_retrieval(db, model, keys, questions)
                if args.answers:
                    print(f"\nRéponses générées par {settings.ollama_model}")
                    results |= evaluate_answers(db, settings, model, keys, questions)
            if args.json:
                args.json.write_text(
                    json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            return 0
        finally:
            transaction.rollback()
            model.close()
            shutil.rmtree(storage, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
