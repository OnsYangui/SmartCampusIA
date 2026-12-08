"""Backend of the browser tests (apps/frontend/e2e): the *_test database, with demo data.

python -m scripts.e2e_server serve    seeds, then serves the API on 127.0.0.1:8000
python -m scripts.e2e_server clean    empties the test database
"""

import os
import sys
import uuid
from datetime import UTC, datetime

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import Settings


class _Migration(BaseSettings):
    model_config = SettingsConfigDict(env_file="migrations/.env", extra="ignore")

    migration_database_url: str


def _test_url(url: str) -> str:
    parsed = make_url(url)
    return parsed.set(database=f"{parsed.database}_test").render_as_string(hide_password=False)


def clean() -> None:
    engine = create_engine(_test_url(_Migration().migration_database_url))
    assert engine.url.database.endswith("_test")
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE chat_traces, document_fragments, document_syncs, documents, "
                "candidates, users, institutions CASCADE"
            )
        )


def seed() -> None:
    from app.core.db import SessionLocal
    from app.core.passwords import hash_password
    from app.models import Document, DocumentFragment, Institution, User

    pages = [
        ("Licence en informatique", "licence-informatique", "La licence dure 3 ans."),
        ("Présentation", "presentation", "Lorem ipsum dolor sit amet."),
    ]
    with SessionLocal() as session:
        institution = Institution(
            code="IIT", name="Institut International de Technologie", website="https://iit.tn"
        )
        user = User(
            email="e2e-admin@example.tn",
            password_hash=hash_password(os.environ["E2E_PASSWORD"]),
            role="admin",
        )
        session.add_all([institution, user])
        session.flush()
        session.add(
            User(
                email="e2e-manager@example.tn",
                password_hash=user.password_hash,
                role="academic_manager",
                institution_id=institution.id,
            )
        )
        for title, slug, content in pages:
            document = Document(
                id=uuid.uuid4(),
                institution_id=institution.id,
                title=title,
                source_type="web_page",
                source_uri=f"https://iit.tn/{slug}/",
                content_hash=uuid.uuid4().hex * 2,
                uploaded_by=user.id,
                version=1,
                created_at=datetime.now(UTC),
                review_state="published",
                review_basis="admin",
                published_version=1,
            )
            session.add(document)
            session.flush()
            session.add(
                DocumentFragment(
                    document_id=document.id,
                    institution_id=institution.id,
                    document_version=1,
                    position=0,
                    content=content,
                    # The fake embedding service answers this same vector for every question.
                    embedding=[1.0] + [0.0] * 1023,
                    is_current=True,
                )
            )
        session.commit()


if __name__ == "__main__":
    clean()
    if sys.argv[1:] == ["serve"]:
        os.environ["DATABASE_URL"] = _test_url(Settings().database_url)
        os.environ["CLAIM_VERIFICATION"] = "false"  # the mock model cannot judge
        seed()
        import uvicorn

        uvicorn.run("app.main:app", host="127.0.0.1", port=8000, log_level="warning")
