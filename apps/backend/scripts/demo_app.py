"""Runs the API on a separate preview database, `<database>_demo`, never the development one.

    python -m scripts.demo_app load     demo accounts and catalogue, then the unflagged web pages
                                        of bench/results/corpus with their cached vectors
    python -m scripts.demo_app serve    the API on 127.0.0.1:8000 over that database

Create the database once (see docs/installation.md). Loading it is a preview for manual testing,
not a publication: the development database is not touched.
"""

import os
import pickle
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

from app.core.config import Settings

CORPUS = Path("bench/results/corpus_v2")


def _point_to_demo() -> None:
    url = make_url(Settings().database_url)
    demo = url.set(database=f"{url.database}_demo")
    os.environ["DATABASE_URL"] = demo.render_as_string(hide_password=False)
    os.environ["DOCUMENTS_DIR"] = str(Path("bench/results/demo-documents").resolve())


def load() -> None:
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.core.db import SessionLocal, engine
    from app.indexing_worker import indexing_config
    from app.models import User
    from app.seed import enable_demo_login, ensure_seed_allowed, seed_demo, seed_reference
    from app.services.web_pages import CachedVectors, apply_pages, plan_pages

    assert engine.url.database.endswith("_demo")
    settings = get_settings()
    ensure_seed_allowed(settings, allow_test_database=False)
    if settings.demo_password is None:
        sys.exit("Définir DEMO_PASSWORD dans apps/backend/.env")
    with engine.begin() as connection:
        seed_reference(connection)
        seed_demo(connection)
        enable_demo_login(connection, settings.demo_password.get_secret_value())
    index = pickle.loads(Path("bench/results/phase3/index.pkl").read_bytes())  # our own file
    vectors = {
        (f"{f['section']}\n{f['content']}" if f["section"] else f["content"]): list(map(float, v))
        for f, v in zip(index["fragments"], index["vectors"], strict=True)
    }
    with SessionLocal() as session:
        approved = {p.url for p in plan_pages(session, CORPUS) if not p.issues}
        admin = session.scalar(select(User.id).where(User.role == "admin"))
        outcome = apply_pages(
            session,
            CORPUS,
            approved,
            admin,
            indexing_config(settings),
            CachedVectors(settings.embedding_model, vectors),
            settings.document_max_bytes,
            preview=True,
        )
    print(f"pages : {outcome}")


if __name__ == "__main__":
    _point_to_demo()
    if sys.argv[1:] == ["load"]:
        load()
    else:
        import uvicorn

        uvicorn.run("app.main:app", host="127.0.0.1", port=8000)
