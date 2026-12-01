"""SA-43 to SA-46 benchmark: real PDF -> pypdf -> chunking -> bge-m3 (Ollama) -> pgvector -> search.

Runs on the isolated test database (`<DATABASE_URL database>_test`, migrated by pytest or
verify.ps1) inside one transaction that is rolled back: development data is never touched.

    cd apps/backend
    uv run python -m scripts.rag_eval.evaluate

See README.md in this folder for the prerequisites and how to read the results.
"""

import re
import shutil
import statistics
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

# Must run before any `app` import: points DATABASE_URL at the isolated test database.
from tests import conftest  # noqa: F401

HERE = Path(__file__).resolve().parent
PDF = HERE / "conditions.pdf"

# Four programs, the same question in four languages; the answer is the section numbered N.
QUERIES: dict[int, list[tuple[str, str]]] = {
    1: [
        ("FR", "Quel bac faut-il pour entrer en classe préparatoire à l'IIT ?"),
        ("EN", "Which baccalaureate is required for the IIT preparatory cycle?"),
        ("AR", "ما هي الباكالوريا المطلوبة للدخول إلى المرحلة التحضيرية؟"),
        ("Arabizi", "chnowa el bac elli lezem bech nodkhol el prepa fi IIT ?"),
    ],
    2: [
        ("FR", "Quelles sont les conditions pour la licence en informatique à l'IIT ?"),
        ("EN", "What are the requirements for the computer science bachelor at IIT?"),
        ("AR", "ما هي شروط التسجيل في الإجازة في الإعلامية؟"),
        ("Arabizi", "nheb naqra licence informatique fi IIT, chnowa les conditions ?"),
    ],
    3: [
        ("FR", "Peut-on entrer en cycle ingénieur informatique avec une licence ?"),
        ("EN", "Can I join the computer engineering cycle with a bachelor's degree?"),
        ("AR", "هل يمكن الدخول إلى مرحلة المهندس في الإعلامية بشهادة إجازة؟"),
        ("Arabizi", "najem nodkhol cycle ingenieur informatique b licence ?"),
    ],
    4: [
        ("FR", "Qui peut s'inscrire en licence de gestion à l'ISB ?"),
        ("EN", "Who can enroll in the ISB management bachelor?"),
        ("AR", "من يمكنه التسجيل في الإجازة في التصرف؟"),
        ("Arabizi", "chkoun ynajem ysajel fi licence gestion fi ISB ?"),
    ],
}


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


def program_of(section: str | None) -> int | None:
    match = re.match(r"(\d)\.", section or "")
    return int(match[1]) if match else None


def scores(ranks: list[int | None]) -> str:
    top1 = sum(rank == 1 for rank in ranks)
    hit3 = sum(rank is not None and rank <= 3 for rank in ranks)
    mrr = statistics.mean(1 / rank if rank else 0 for rank in ranks)
    return f"top-1 {top1}/{len(ranks)} | hit@3 {hit3}/{len(ranks)} | MRR {mrr:.2f}"


def main() -> int:
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    from app.core.config import get_settings
    from app.core.db import engine
    from app.indexing_worker import embedder, indexing_config
    from app.services.embeddings import EmbeddingError, EmbeddingUnavailableError
    from app.services.indexing import run_pending
    from app.services.retrieval import search

    if not (engine.url.database or "").endswith("_test"):
        print(f"Refusé : la base {engine.url.database!r} n'est pas une base de test.")
        return 2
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
            institution = conn.execute(
                text("INSERT INTO institutions (code, name) VALUES ('EVAL', 'Eval') RETURNING id")
            ).scalar_one()
            user = conn.execute(
                text(
                    "INSERT INTO users (email, password_hash, role)"
                    " VALUES ('rag-eval@test.invalid', 'x', 'admin') RETURNING id"
                )
            ).scalar_one()
            source_uri = f"{institution}/conditions.pdf"
            (storage / str(institution)).mkdir()
            shutil.copy(PDF, storage / source_uri)
            document = conn.execute(
                text(
                    "INSERT INTO documents (institution_id, title, source_type, source_uri,"
                    " content_hash, uploaded_by) VALUES (:i, 'Conditions d''admission (test)',"
                    " 'pdf', :u, repeat('0', 64), :by) RETURNING id"
                ),
                {"i": institution, "u": source_uri, "by": user},
            ).scalar_one()
            conn.execute(
                text(
                    "INSERT INTO document_syncs (document_id, document_version, trigger_type,"
                    " status, embedding_model) VALUES (:d, 1, 'upload', 'pending', :m)"
                ),
                {"d": document, "m": settings.embedding_model},
            )

            def session() -> Session:
                return Session(bind=conn, join_transaction_mode="create_savepoint")

            config = replace(indexing_config(settings), documents_dir=storage)
            timed = TimedEmbedder(model)
            started = time.perf_counter()
            outcomes = run_pending(session, config, timed, limit=1)
            indexing = time.perf_counter() - started
            if outcomes["succeeded"] != 1:
                print(f"Indexation en échec : {dict(outcomes)}")
                return 1
            fragments = conn.execute(
                text(
                    "SELECT count(*) FROM document_fragments WHERE document_id = :d AND is_current"
                ),
                {"d": document},
            ).scalar_one()
            per_fragment = timed.seconds / max(timed.texts, 1) * 1000
            print(f"Modèle {model.model}, {fragments} fragments indexés en {indexing:.2f} s")
            print(f"  embeddings : {timed.seconds:.2f} s ({per_fragment:.0f} ms par fragment)\n")

            ranks: dict[str, list[int | None]] = defaultdict(list)
            embed_ms: dict[str, list[float]] = defaultdict(list)
            search_ms: dict[str, list[float]] = defaultdict(list)
            with session() as db:
                for expected, questions in QUERIES.items():
                    for language, question in questions:
                        t0 = time.perf_counter()
                        vector = model([question])[0]
                        t1 = time.perf_counter()
                        passages = search(db, question, vector, institution_id=institution)
                        t2 = time.perf_counter()
                        found = [program_of(p.section_title) for p in passages]
                        rank = found.index(expected) + 1 if expected in found else None
                        ranks[language].append(rank)
                        embed_ms[language].append((t1 - t0) * 1000)
                        search_ms[language].append((t2 - t1) * 1000)
                        pages = [p.page_number for p in passages[:3]]
                        top3 = ", ".join(
                            f"{n}/p{page}" for n, page in zip(found[:3], pages, strict=True)
                        )
                        print(f"  [{language:7}] formation {expected} : rang {rank}  ({top3})")

            print("\nLangue   | pertinence                         | embedding | recherche")
            for language, values in ranks.items():
                print(
                    f"{language:8} | {scores(values):34} |"
                    f" {statistics.median(embed_ms[language]):6.0f} ms |"
                    f" {statistics.median(search_ms[language]):6.1f} ms"
                )
            every = [rank for values in ranks.values() for rank in values]
            print(f"{'Total':8} | {scores(every):34} |")
            return 0
        finally:
            transaction.rollback()
            model.close()
            shutil.rmtree(storage, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
