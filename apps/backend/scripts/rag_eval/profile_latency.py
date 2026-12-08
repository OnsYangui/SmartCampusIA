"""Latency profile of one answer, stage by stage, on the real models (test database, rolled back).

    cd apps/backend
    uv run python -m scripts.rag_eval.profile_latency

For each Ollama setting (context window, answer budget): embedding, search, prompt building, model
load, prompt evaluation (time to first token), generation, and whether answers stay reliable
(valid JSON, right status, not cut by the token budget). Then the real time to first token with
streaming, and how much of the model sits on the GPU.
"""

import json
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

# Must run before any `app` import: points DATABASE_URL at the isolated test database.
from scripts.rag_eval import evaluate as ev

SETTINGS = [(4096, 512), (3072, 512), (2048, 512), (4096, 256)]  # (num_ctx, num_predict)
SAMPLE = [  # every language, answerable and not
    "prepa-fr", "lic-en", "ing-ar", "prepa-derja", "docs-arabizi", "proc-fr", "discount-en",
    "h-trk-fr1", "h-isb-acc-ar", "h-amb-4", "none-amount-fr", "h-none-az1",
]  # fmt: skip


def main() -> int:
    import httpx
    from sqlalchemy.orm import Session

    from app.core.config import get_settings
    from app.core.db import engine
    from app.indexing_worker import embedder
    from app.services.answering import (
        REPLY_IN,
        language_of,
        parse_answer,
        select_evidence,
    )
    from app.services.chat import build_request
    from app.services.retrieval import render_context, search

    settings = get_settings()
    model = embedder(settings)
    model(["échauffement"])
    items = [q for q in ev.DATASET["questions"] if q["id"] in SAMPLE]
    storage = Path(tempfile.mkdtemp(prefix="rag_prof_"))
    client = httpx.Client(base_url=settings.ollama_base_url, timeout=180)
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            ev.index_corpus(conn, settings, model, storage)
            with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
                prepared = []
                stages = {"embedding": [], "recherche": [], "prompt": []}
                for item in items:
                    t0 = time.perf_counter()
                    vector = model([item["q"]])[0]
                    t1 = time.perf_counter()
                    passages = search(db, item["q"], vector, limit=8)
                    t2 = time.perf_counter()
                    evidence = select_evidence(passages)
                    context = render_context(evidence) + "\n\n" + REPLY_IN[language_of(item["q"])]
                    body = build_request(settings, item["q"], [], None, context)
                    t3 = time.perf_counter()
                    for key, value in zip(stages, (t1 - t0, t2 - t1, t3 - t2), strict=True):
                        stages[key].append(value * 1000)
                    prepared.append((item, evidence, body))
                print(
                    "Avant le modèle (médianes) : "
                    + ", ".join(f"{k} {statistics.median(v):.1f} ms" for k, v in stages.items())
                )

                for num_ctx, num_predict in SETTINGS:
                    rows = []
                    for item, evidence, body in prepared:
                        request = json.loads(json.dumps(body))
                        request["options"] |= {"num_ctx": num_ctx, "num_predict": num_predict}
                        started = time.perf_counter()
                        data = client.post("/api/chat", json=request).json()
                        wall = time.perf_counter() - started
                        result = parse_answer(data["message"]["content"], evidence, item["q"])
                        rows.append(
                            {
                                "wall": wall,
                                "load": data.get("load_duration", 0) / 1e9,
                                "prompt_tokens": data.get("prompt_eval_count", 0),
                                "prompt": data.get("prompt_eval_duration", 0) / 1e9,
                                "tokens": data.get("eval_count", 0),
                                "generation": data.get("eval_duration", 0) / 1e9,
                                "cut": data.get("done_reason") == "length",
                                "ok": (result.status == "answered") == bool(item["expect"]),
                            }
                        )
                    ps = client.get("/api/ps").json().get("models", [])
                    qwen = next((m for m in ps if m["name"] == settings.ollama_model), {})
                    gpu = qwen.get("size_vram", 0) / max(qwen.get("size", 1), 1)

                    def med(key, rows=rows):
                        return statistics.median(r[key] for r in rows)

                    speed = sum(r["tokens"] for r in rows) / sum(r["generation"] for r in rows)
                    print(
                        f"num_ctx {num_ctx} / num_predict {num_predict} : total {med('wall'):.1f} s"
                        f" | chargement {med('load'):.2f} s | prompt {med('prompt_tokens'):.0f}"
                        f" tokens en {med('prompt'):.2f} s | génération {med('tokens'):.0f}"
                        f" tokens en {med('generation'):.2f} s ({speed:.1f} tok/s)"
                        f" | coupées {sum(r['cut'] for r in rows)} | statut juste"
                        f" {sum(r['ok'] for r in rows)}/{len(rows)} | GPU {gpu:.0%}"
                    )

                # Real time to first token with streaming, at the configured setting.
                firsts = []
                for _, _, body in prepared:
                    request = body | {"stream": True}
                    started = time.perf_counter()
                    with client.stream("POST", "/api/chat", json=request) as response:
                        for line in response.iter_lines():
                            if line and json.loads(line).get("message", {}).get("content"):
                                firsts.append(time.perf_counter() - started)
                                break
                print(
                    f"Premier token en streaming (num_ctx {settings.ollama_num_ctx}) :"
                    f" médiane {statistics.median(firsts):.2f} s, max {max(firsts):.2f} s"
                )
        finally:
            transaction.rollback()
            model.close()
            client.close()
            shutil.rmtree(storage, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
