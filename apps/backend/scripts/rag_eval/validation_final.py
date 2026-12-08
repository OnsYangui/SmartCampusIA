"""Review sheet of the FINAL application's answers, judged with the frozen criteria.

python -m scripts.rag_eval.validation_final --prepare   (Ollama up, corpus in the *_test database)
python -m scripts.rag_eval.validation_final             report from relecture-<initiales>.csv

The 81 questions, columns and thresholds are those of validation_report.py, which is imported
unchanged. Nothing may be tuned from these answers.
"""

import asyncio
import csv
import json
import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.schemas.chat import ChatTurn
from app.services.answering import answer
from scripts.e2e_server import _test_url
from scripts.rag_eval import validation_report as frozen

FOLDER = frozen.HERE / "validation-final"


async def prepare() -> None:
    target = FOLDER / "relecture.csv"
    if target.exists():
        sys.exit("La feuille existe déjà.")
    settings = get_settings()
    contexts = (frozen.ANSWERS / "contexts.json").read_text("utf-8")
    items = {c["case"]: c["item"] for c in json.loads(contexts)}
    rows = frozen.read(frozen.FOLDER / "relecture.csv")
    embed = embedder(settings)
    with Session(create_engine(_test_url(settings.database_url))) as session:
        for row in rows:
            history = [
                ChatTurn(role="user", content=t) if isinstance(t, str) else ChatTurn(**t)
                for t in items[row["cas"]].get("history") or []
            ]
            result = await answer(session, settings, embed, row["question"], history)
            cited = {c.fragment_id for c in result.citations}
            shown = [p for p in result.passages if p.fragment_id in cited] or result.passages[:3]
            row["reponse"] = result.message
            row["statut"] = result.status
            row["sources_citees"] = " ".join(
                dict.fromkeys(c.document_title for c in result.citations)
            )
            label = "" if cited else "(aucune citation ; 3 premiers extraits) "
            row["extraits_cites"] = label + " || ".join(p.content for p in shown)
            row["urls"] = " ".join(dict.fromkeys(p.source_url or p.document_title for p in shown))
    FOLDER.mkdir(exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as sheet:
        writer = csv.DictWriter(sheet, list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows({k: frozen.cell(v) for k, v in row.items()} for row in rows)
    print(f"{len(rows)} lignes : {target}")


if __name__ == "__main__":
    if "--prepare" in sys.argv:
        asyncio.run(prepare())
    else:
        frozen.FOLDER = FOLDER
        frozen.report()
