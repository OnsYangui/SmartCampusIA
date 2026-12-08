"""Retrieval-only embedding benchmark (no generation LLM).

Run: python -m scripts.rag_eval.embedding_bench

Same corpus, chunker, indexing pipeline, gold matching and vector search as production, in the
isolated test database (rolled back). Only the embedding model changes (all candidates are 1024-d,
so the vector column is untouched). Held-out and follow-up questions need --final, a criteria file
whose SHA-256 matches `embedding-criteria.sha256`, and a threshold calibrated on dev beforehand.
"""

import argparse
import hashlib
import json
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from scripts.rag_eval import evaluate as ev
from scripts.rag_eval.retrieval_metrics import (
    apply_threshold,
    calibrate_threshold,
    mean_by,
    question_metrics,
)

HERE = Path(__file__).parent
OUT = Path("bench/results/embeddings")
TASK = "Given a question about university admissions, retrieve the passages that answer it"
CANDIDATES = {
    "bge-m3": {"tag": "bge-m3", "query": "", "doc": ""},
    "qwen3-embedding-0.6b": {
        "tag": "qwen3-embedding:0.6b",
        "query": f"Instruct: {TASK}\nQuery:",
        "doc": "",
    },
    "arctic-embed2": {"tag": "snowflake-arctic-embed2:568m", "query": "query: ", "doc": ""},
}
KS = (1, 3, 5, 10)


class Prefixed:
    """Adds the model's query / document prefix; `mode` is switched after indexing."""

    def __init__(self, inner, query: str, doc: str) -> None:
        self.inner, self.model, self.prefix = inner, inner.model, doc
        self.query, self.doc = query, doc

    def use(self, mode: str) -> None:
        self.prefix = self.query if mode == "query" else self.doc

    def __call__(self, texts):
        return self.inner([self.prefix + t for t in texts])

    def close(self) -> None:
        self.inner.close()


def criteria_ok() -> bool:
    want = (HERE / "embedding-criteria.sha256").read_text("utf-8").split()[0]
    return hashlib.sha256((HERE / "embedding-criteria.md").read_bytes()).hexdigest() == want


def unload(base_url: str, tag: str) -> None:
    import httpx

    httpx.post(
        f"{base_url}/api/embed", json={"model": tag, "input": "x", "keep_alive": 0}, timeout=60
    )


def run_once(conn, settings, spec, questions, container) -> dict:
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    from app.indexing_worker import embedder
    from app.services.answering import query_vector
    from app.services.retrieval import search
    from bench.llm_eval import Sampler, gpu_used_mib

    base_mib = gpu_used_mib()
    sampler = Sampler(container)
    sampler.start()
    model = Prefixed(embedder(settings), spec["query"], spec["doc"])
    model(["échauffement"])  # loads the model, as a running worker would
    time.sleep(1.5)
    loaded_mib = gpu_used_mib() - base_mib  # nvidia-smi delta: noisy (other GPU users)
    import httpx

    ps = httpx.get(f"{settings.ollama_base_url}/api/ps", timeout=30).json()["models"]
    resident = next(
        (m["size_vram"] / 2**20 for m in ps if m["name"].startswith(spec["tag"].split(":")[0])), 0
    )
    storage = Path(tempfile.mkdtemp(prefix="emb_bench_"))
    transaction = conn.begin()
    try:
        t0 = time.perf_counter()
        keys, _ = ev.index_corpus(conn, settings, model, storage)
        index_s = time.perf_counter() - t0
        fragments = conn.execute(
            text("SELECT document_id, section_title FROM document_fragments WHERE is_current")
        ).all()
        model.use("query")
        records, embed_ms, search_ms = [], [], []
        with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
            for item in questions:
                a = time.perf_counter()
                vector = query_vector(model, item["q"], ev.history_of(item))
                b = time.perf_counter()
                passages = search(db, item["q"], vector, limit=10)
                c = time.perf_counter()
                embed_ms.append((b - a) * 1000)
                search_ms.append((c - b) * 1000)
                expect = item["expect"]

                def gold_of(p, expect=expect):
                    return frozenset(
                        i
                        for i, (doc, sec) in enumerate(expect)
                        if keys.get(p.document_id) == doc and ev.section_of(p.section_title) == sec
                    )

                hits = [gold_of(p) for p in passages]
                total = sum(
                    1
                    for doc_id, title in fragments
                    if gold_of(SimpleNamespace(document_id=doc_id, section_title=title))
                )
                rec = {k: item[k] for k in ("id", "lang", "category", "split")}
                rec["top1_similarity"] = (passages[0].similarity or 0.0) if passages else 0.0
                rec["answerable"] = bool(expect)
                if expect:
                    rec |= question_metrics(hits, len(expect), total, KS)
                records.append(rec)
    finally:
        transaction.rollback()
        sampler.stop.set()
        model.close()
        shutil.rmtree(storage, ignore_errors=True)
    unload(settings.ollama_base_url, spec["tag"])
    return {
        "records": records,
        "index_s": index_s,
        "fragments": len(fragments),
        "embed_ms_p50": statistics.median(embed_ms),
        "embed_ms_p95": sorted(embed_ms)[int(0.95 * len(embed_ms)) - 1],
        "search_ms_p50": statistics.median(search_ms),
        "vram_peak_mib": sampler.vram,
        "vram_delta_mib": max(sampler.vram - base_mib, loaded_mib),
        "ollama_vram_mib": resident,
        "container_ram_mib": sampler.ram,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--models", nargs="+", default=list(CANDIDATES), choices=list(CANDIDATES))
    ap.add_argument("--split", choices=["dev", "heldout", "followup", "codeswitch"], default="dev")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--base-url", default="http://127.0.0.1:11435")
    ap.add_argument("--container", default="smartcampus-bench-llm")
    ap.add_argument("--final", action="store_true", help="required for heldout and followup")
    args = ap.parse_args()

    from app.core.config import get_settings
    from app.core.db import engine
    from bench.llm_eval import ensure_memory

    if not (engine.url.database or "").endswith("_test"):
        print("Refusé : base non test.")
        return 2
    if args.split != "dev" and not (args.final and criteria_ok()):
        print("Refusé : held-out/followup demandent --final et des critères au hachage valide.")
        return 2
    if args.split == "codeswitch":
        questions = json.loads((HERE / "questions_codeswitch.json").read_text("utf-8"))["questions"]
    else:
        questions = [q for q in ev.DATASET["questions"] if q["split"] == args.split]
    OUT.mkdir(parents=True, exist_ok=True)
    for name in args.models:
        spec = CANDIDATES[name]
        thr_file = OUT / f"{name}-threshold-dev.json"
        if args.split != "dev" and not thr_file.exists():
            print(f"Refusé : seuil de {name} non calibré sur dev.")
            return 2
        settings = get_settings().model_copy(
            update={"embedding_model": spec["tag"], "ollama_base_url": args.base_url}
        )
        runs = []
        for rep in range(1, args.reps + 1):
            ensure_memory(3.0)
            with engine.connect() as conn:
                runs.append(run_once(conn, settings, spec, questions, args.container))
            print(f"{name} rep {rep}/{args.reps} : index {runs[-1]['index_s']:.1f} s")
        ans = [[r for r in run["records"] if r["answerable"]] for run in runs]
        neg = [[r for r in run["records"] if not r["answerable"]] for run in runs]
        mean_pos = [
            statistics.fmean(rs[i]["top1_similarity"] for rs in ans) for i in range(len(ans[0]))
        ]
        mean_neg = [
            statistics.fmean(rs[i]["top1_similarity"] for rs in neg) for i in range(len(neg[0]))
        ]
        if args.split == "dev":
            cal = calibrate_threshold(mean_pos, mean_neg)
            thr_file.write_text(json.dumps(cal, indent=2), "utf-8")
        else:
            cal = json.loads(thr_file.read_text("utf-8"))
            cal |= {"applied": apply_threshold(mean_pos, mean_neg, cal["threshold"])}
        summary = {
            "model": name,
            "tag": spec["tag"],
            "split": args.split,
            "reps": args.reps,
            "n_answerable": len(ans[0]),
            "n_unanswerable": len(neg[0]),
            "threshold": cal,
            "metrics": {
                m: {
                    g: statistics.fmean(v[g] for v in [mean_by(rs, m, "lang") for rs in ans])
                    for g in mean_by(ans[0], m, "lang")
                }
                for m in (
                    "mrr",
                    "ndcg@5",
                    "ndcg@10",
                    *[f"{x}@{k}" for x in ("hit", "recall", "precision") for k in KS],
                )
            },
            "index_s": statistics.median(r["index_s"] for r in runs),
            "fragments": runs[0]["fragments"],
            "embed_ms_p50": statistics.median(r["embed_ms_p50"] for r in runs),
            "embed_ms_p95": statistics.median(r["embed_ms_p95"] for r in runs),
            "search_ms_p50": statistics.median(r["search_ms_p50"] for r in runs),
            "vram_delta_mib": max(r["vram_delta_mib"] for r in runs),
            "ollama_vram_mib": max(r["ollama_vram_mib"] for r in runs),
            "container_ram_mib": max(r["container_ram_mib"] for r in runs),
            "dimension": 1024,
            "identical_rankings_across_reps": all(
                [r["mrr"] for r in ans[0]] == [r["mrr"] for r in other] for other in ans[1:]
            ),
        }
        (OUT / f"{name}-{args.split}.json").write_text(
            json.dumps({"summary": summary, "runs": runs}, ensure_ascii=False), "utf-8"
        )
        print(
            json.dumps(
                {
                    k: summary[k]
                    for k in ("model", "split", "index_s", "embed_ms_p50", "vram_delta_mib")
                }
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
