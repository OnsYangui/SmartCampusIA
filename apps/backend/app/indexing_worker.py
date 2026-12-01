"""SA-43 — Worker that indexes the queued documents (the « planificateur » of SA-14 §3).

Runs inside the API on a background thread (INDEXING_INTERVAL_SECONDS, 0 to disable), so the
upload request returns at once; or by hand from apps/backend:

    uv run python -m app.indexing_worker                 # one pass over the queue
    uv run python -m app.indexing_worker --retry-failed  # requeue the documents that failed
    uv run python -m app.indexing_worker --reindex       # requeue everything (model change)

Several processes may run at the same time: a synchronisation is claimed by one only.
"""

import argparse
import logging
from datetime import timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import Settings, get_settings
from app.services.embeddings import OllamaEmbedder
from app.services.indexing import IndexingConfig, queue_reindex, run_pending

logger = logging.getLogger(__name__)


def indexing_config(settings: Settings) -> IndexingConfig:
    return IndexingConfig(
        documents_dir=settings.documents_dir,
        max_pages=settings.document_max_pages,
        chunk_max_chars=settings.chunk_max_chars,
        chunk_overlap_chars=settings.chunk_overlap_chars,
        stale_after=timedelta(minutes=settings.indexing_stale_minutes),
    )


def embedder(settings: Settings) -> OllamaEmbedder:
    return OllamaEmbedder(
        settings.ollama_base_url,
        settings.embedding_model,
        batch_size=settings.embedding_batch_size,
        timeout_seconds=settings.embedding_timeout_seconds,
    )


def run_once(settings: Settings, embed: OllamaEmbedder) -> dict[str, int]:
    from app.core.db import SessionLocal

    outcomes = run_pending(SessionLocal, indexing_config(settings), embed)
    if any(outcomes.values()):
        logger.info("Indexing pass: %s", dict(outcomes))
    return dict(outcomes)


def _safe_run(settings: Settings, embed: OllamaEmbedder) -> None:
    try:
        run_once(settings, embed)
    except Exception:  # the database may be down; the next tick tries again
        logger.exception("Indexing pass failed")


def start_scheduler(settings: Settings) -> BackgroundScheduler | None:
    if settings.indexing_interval_seconds == 0:
        return None
    scheduler = BackgroundScheduler(daemon=True)
    scheduler.add_job(
        _safe_run,
        "interval",
        seconds=settings.indexing_interval_seconds,
        args=[settings, embedder(settings)],  # one embedder: its connection stays open
        max_instances=1,
        coalesce=True,
        id="document-indexing",
    )
    scheduler.start()
    return scheduler


def main() -> None:
    parser = argparse.ArgumentParser(description="Indexe les documents officiels en attente.")
    requeue = parser.add_mutually_exclusive_group()
    requeue.add_argument("--retry-failed", action="store_true", help="relance les échecs")
    requeue.add_argument(
        "--reindex", action="store_true", help="réindexe tout (changement de modèle)"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    settings = get_settings()
    if args.retry_failed or args.reindex:
        from app.core.db import SessionLocal

        with SessionLocal() as session:
            mode = "failed" if args.retry_failed else "all"
            queued = queue_reindex(session, settings.embedding_model, mode)
        print(f"{queued} synchronisation(s) ajoutée(s) à la file")
    embed = embedder(settings)
    try:
        print(run_once(settings, embed))
    finally:
        embed.close()


if __name__ == "__main__":
    main()
