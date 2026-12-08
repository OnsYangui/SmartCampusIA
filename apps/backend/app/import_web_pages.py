"""T17 — Import of official web pages in two steps, run by an operator.

    uv run python -m app.import_web_pages plan <dossier> revue.csv
    (a manager writes "oui" in the column "publier" of the pages to import)
    uv run python -m app.import_web_pages apply <dossier> revue.csv --user <email> [--vectors f]

Imported pages wait for review on /documents: nothing reaches students before publication.

<dossier> holds `documents.json` and `pdf/`. `--vectors` is an optional JSON file of vectors
already computed ({text: vector}); pages without them are indexed later by the worker.
"""

import argparse
import csv
import json
from dataclasses import asdict, fields
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.indexing_worker import indexing_config
from app.models import Institution, User
from app.services.web_pages import CachedVectors, Page, apply_pages, plan_pages


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("plan", "apply"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("--user", help="e-mail du compte qui publie (apply)")
    parser.add_argument("--vectors", type=Path)
    args = parser.parse_args()
    settings = get_settings()

    with SessionLocal() as session:
        if args.command == "plan":
            rows = plan_pages(session, args.folder, settings.document_max_pages)
            with args.review.open("w", encoding="utf-8-sig", newline="") as target:
                columns = [f.name for f in fields(Page)] + ["publier"]
                writer = csv.DictWriter(target, columns, delimiter=";")
                writer.writeheader()
                for row in rows:
                    # A spreadsheet must show a page title, never run it as a formula.
                    cells = asdict(row)
                    if cells["title"].startswith(("=", "+", "-", "@")):
                        cells["title"] = "'" + cells["title"]
                    writer.writerow(cells | {"publier": ""})
            print(f"{len(rows)} pages à relire : {args.review}")
            return
        user = session.scalar(select(User).where(User.email == args.user))
        if user is None or user.role not in ("admin", "academic_manager"):
            parser.error("--user doit désigner un administrateur ou un responsable académique")
        with args.review.open(encoding="utf-8-sig", newline="") as source:
            approved = {
                r["url"]
                for r in csv.DictReader(source, delimiter=";")
                if r["publier"].strip().lower() == "oui"
            }
        if user.institution_id is not None:  # a manager publishes for their institution only
            code = session.scalar(
                select(Institution.code).where(Institution.id == user.institution_id)
            )
            pages = plan_pages(session, args.folder, settings.document_max_pages)
            approved &= {p.url for p in pages if p.institution == code}
        vectors = json.loads(args.vectors.read_text("utf-8")) if args.vectors else {}
        outcomes = apply_pages(
            session,
            args.folder,
            approved,
            user.id,
            indexing_config(settings),
            CachedVectors(settings.embedding_model, vectors),
            settings.document_max_bytes,
        )
        print(f"{len(approved)} pages importées, à publier sur /documents ; résultats : {outcomes}")


if __name__ == "__main__":
    main()
