# ruff: noqa: E501, B023, E731, SIM905, SIM105
"""Retrieval-architecture ablations (retrieval-only, deterministic variants), BGE-M3.

Isolated test database (rolled back), production indexing pipeline, embeddings cached on disk so
variants are paired and deterministic. Locked sets (`locked2`) need --final and a valid hash.

    python -m scripts.rag_eval.architecture_bench --corpus expanded --splits dev followup
"""

import argparse
import hashlib
import json
import os
import pickle
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unicodedata
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from scripts.rag_eval import evaluate as ev
from scripts.rag_eval.retrieval_metrics import bootstrap_ci, paired_bootstrap, question_metrics

HERE = Path(__file__).parent
CORPUS = Path("bench/results/corpus")
OUT = Path("bench/results/architecture")
PRIORITY = ("DERJA", "ARABIZI", "MIX")


RESIDENT_FLOOR_GB = 1.5
MIN_RAM_GB = 4.0  # below this the run stops cleanly (resumable): never swap-thrash the machine


class LowMemory(SystemExit):
    pass


def atomic_write(path: Path, data: bytes) -> None:
    """Write then rename: a kill mid-write never leaves a torn checkpoint."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def guard(where: str, floor: float | None = None) -> None:
    from bench.llm_eval import free_ram_gb

    free = free_ram_gb()
    floor = MIN_RAM_GB if floor is None else floor
    if free < floor:
        raise LowMemory(
            f"STOP mémoire : {free:.2f} Go libres < {floor:.2f} Go ({where}) ; reprise automatique depuis les caches."
        )


def release_page_cache() -> None:
    """Once per model load: give the weights' page cache in the WSL VM back to Windows."""
    if sys.platform != "win32":
        return
    from bench.llm_eval import free_ram_gb

    cmd = "sync; echo 3 > /proc/sys/vm/drop_caches"
    subprocess.run(["wsl", "-d", "docker-desktop", "--", "sh", "-c", cmd], check=False)
    for _ in range(12):  # Windows reclaims the VM pages within about 30 s
        if free_ram_gb() >= MIN_RAM_GB:
            break
        time.sleep(5)


class LLM:
    """Local qwen3.5:4b through Ollama, JSON-schema output, temperature 0, checkpointed cache."""

    def __init__(self, base_url: str, model: str = "qwen3.5:4b") -> None:
        self.base, self.model, self.n, self.seconds = base_url, model, 0, 0.0
        self.path = OUT / "llm-cache.json"
        self.cache = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}

    def ask(self, prompt: str, schema: dict) -> dict:
        import httpx

        key = hashlib.sha256((self.model + prompt + json.dumps(schema)).encode()).hexdigest()
        if key not in self.cache:
            # 4 Go libres avant de charger le modèle (il en prend ~5) ; 1,5 Go suffit une fois chargé
            loaded = self.resident()
            try:
                guard("appel LLM", RESIDENT_FLOOR_GB if loaded else None)
            except LowMemory:
                self.save()
                raise
            t0 = time.perf_counter()
            body = {
                "model": self.model,
                "stream": False,
                "think": False,
                "format": schema,
                "keep_alive": "2m",
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 40},
            }
            for attempt in range(4):  # the server can restart under memory pressure
                reply = httpx.post(f"{self.base}/api/chat", json=body, timeout=300).json()
                if "message" in reply:
                    break
                self.save()
                time.sleep(20 * (attempt + 1))
            else:
                raise RuntimeError(f"Ollama : {reply}")
            self.cache[key] = json.loads(reply["message"]["content"])
            if not loaded:
                release_page_cache()
            self.seconds += time.perf_counter() - t0
            self.n += 1
            if self.n % 25 == 0:
                self.save()
        return self.cache[key]

    def resident(self) -> bool:
        import httpx

        try:
            models = httpx.get(f"{self.base}/api/ps", timeout=5).json().get("models", [])
        except (httpx.HTTPError, ValueError):
            return False
        return any(m["name"].startswith(self.model) for m in models)

    def save(self) -> None:
        atomic_write(self.path, json.dumps(self.cache, ensure_ascii=False).encode("utf-8"))

    def unload(self) -> None:
        """Release the model (sequential loading: one heavy model resident at a time)."""
        import httpx

        try:
            httpx.post(
                f"{self.base}/api/generate", json={"model": self.model, "keep_alive": 0}, timeout=20
            )
        except httpx.HTTPError:
            pass


class Cached:
    """Disk cache of embeddings (text -> vector): paired, deterministic, no repeated GPU work."""

    def __init__(self, inner, path: Path) -> None:
        self.inner, self.model, self.path, self.calls = inner, inner.model, path, 0
        self.cache = pickle.loads(path.read_bytes()) if path.exists() else {}
        self.dirty = False

    def __call__(self, texts):
        self.calls += len(texts)
        missing = [t for t in dict.fromkeys(texts) if t not in self.cache]
        if missing:
            self.cache.update(zip(missing, self.inner(missing), strict=True))
            self.dirty = True
        return [self.cache[t] for t in texts]

    def close(self) -> None:
        if self.dirty:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(self.path, pickle.dumps(self.cache))
        self.inner.close()


def doc_specs(corpus: str) -> list[dict]:
    specs = [
        {
            "key": k,
            "path": HERE / s["file"],
            "title": s["title"],
            "status": s["status"],
            "institution": s.get("institution", "IIT"),
        }
        for k, s in ev.DATASET["documents"].items()
    ]
    if corpus == "expanded":
        docs = json.loads((CORPUS / "documents.json").read_text("utf-8"))
        specs += [
            {
                "key": Path(d["pdf"]).stem,
                "path": CORPUS / "pdf" / d["pdf"],
                "title": d["title"],
                "status": d["status"],
                "institution": d["institution"],
            }
            for d in docs.values()
        ]
    return specs


def index_docs(conn, settings, model, storage: Path, specs: list[dict]) -> dict:
    from sqlalchemy import text

    from app.indexing_worker import indexing_config
    from app.services.indexing import run_pending

    inst = {
        c: conn.execute(
            text("INSERT INTO institutions (code, name) VALUES (:c, :c) RETURNING id"),
            {"c": f"EVAL-{c}"},
        ).scalar_one()
        for c in ("IIT", "ISB")
    }
    user = conn.execute(
        text(
            "INSERT INTO users (email, password_hash, role) VALUES ('arch-eval@test.invalid', 'x', 'admin') RETURNING id"
        )
    ).scalar_one()
    keys = {}
    for spec in specs:
        (storage / str(inst[spec["institution"]])).mkdir(exist_ok=True)
        uri = f"{inst[spec['institution']]}/{spec['path'].name}"
        shutil.copy(spec["path"], storage / uri)
        digest = hashlib.sha256(spec["path"].read_bytes()).hexdigest()
        doc = conn.execute(
            text(
                "INSERT INTO documents (institution_id, title, source_type, source_uri, content_hash, uploaded_by) VALUES (:i, :t, 'pdf', :u, :h, :by) RETURNING id"
            ),
            {
                "i": inst[spec["institution"]],
                "t": spec["title"][:200],
                "u": uri,
                "h": digest,
                "by": user,
            },
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO document_syncs (document_id, document_version, trigger_type, status, embedding_model) VALUES (:d, 1, 'upload', 'pending', :m)"
            ),
            {"d": doc, "m": settings.embedding_model},
        )
        keys[doc] = spec["key"]
    from sqlalchemy.orm import Session

    config = replace(indexing_config(settings), documents_dir=storage)
    out = run_pending(
        lambda: Session(bind=conn, join_transaction_mode="create_savepoint"),
        config,
        model,
        limit=len(specs),
    )
    if out["succeeded"] != len(specs):
        raise SystemExit(f"Indexation incomplète : {dict(out)}")
    for spec in specs:
        if spec["status"] == "archived":
            doc = next(d for d, k in keys.items() if k == spec["key"])
            conn.execute(text("UPDATE documents SET status = 'archived' WHERE id = :d"), {"d": doc})
            conn.execute(
                text("UPDATE document_fragments SET is_current = false WHERE document_id = :d"),
                {"d": doc},
            )
    return keys


# ---------- variants (each returns up to 10 passages) ----------
def fold(t: str) -> str:
    return unicodedata.normalize("NFKC", t).casefold()


def variants(ctx) -> dict:
    from app.services import answering, retrieval

    def run(q, vec, weight=0.0):
        saved, retrieval.KEYWORD_WEIGHT = retrieval.KEYWORD_WEIGHT, weight
        try:
            return retrieval.search(ctx.db, q, vec, limit=10)
        finally:
            retrieval.KEYWORD_WEIGHT = saved

    def a1(item, weight=0.0):
        return run(item["q"], ctx.model([item["q"]])[0], weight)

    def hybrid(w):
        return lambda item: a1(item, w)

    def title_rerank(item):
        vec = ctx.model([item["q"]])[0]
        cand = run(item["q"], vec)
        titles = sorted({p.section_title or "" for p in cand})
        tv = dict(zip(titles, ctx.model(titles), strict=True))
        return sorted(
            cand,
            key=lambda p: (
                -(
                    (p.similarity or 0)
                    + 0.5 * sum(a * b for a, b in zip(vec, tv[p.section_title or ""], strict=True))
                )
            ),
        )

    def hist_mix(item):
        return run(item["q"], answering.query_vector(ctx.model, item["q"], ev.history_of(item)))

    def hist_prefix(item):
        prev = answering.previous_question(item["q"], ev.history_of(item))
        q = f"{prev} {item['q']}" if prev else item["q"]
        return run(item["q"], ctx.model([q])[0])

    def adaptive(w):
        def go(item):
            if answering.previous_question(item["q"], ev.history_of(item)):
                return hist_mix(item)
            q = item["q"]
            if answering._ARABIC.search(q) or answering._ARABIZI.search(q):
                return a1(item, w)
            return a1(item)

        return go

    def llm_rerank(item, passages, top=5):
        scored = []
        for p in passages[:top]:
            prompt = (
                f"Question d'un étudiant : {item['q']}\n\nExtrait ({p.section_title or p.document_title}) : {p.content[:700]}\n\n"
                "Cet extrait contient-il l'information qui répond à la question ? Donne une note de pertinence entière de 0 (aucun rapport) à 10 (répond directement)."
            )
            scored.append(
                (
                    p,
                    ctx.llm.ask(
                        prompt,
                        {
                            "type": "object",
                            "properties": {"score": {"type": "integer"}},
                            "required": ["score"],
                        },
                    )["score"],
                )
            )
        return [p for p, _ in sorted(scored, key=lambda t: -t[1])] + list(passages[top:])

    def rerank_after_title(item):
        ranked = title_rerank(item)
        # Amendement 1 : le rerank LLM n'est mesuré que sur dev (le reste garde l'ordre du titre)
        return llm_rerank(item, ranked) if item.get("split") == "dev" else ranked

    cond = {}

    def condense(item):
        prev = answering.previous_question(item["q"], ev.history_of(item))
        if not prev:
            return item["q"]
        if item["id"] not in cond:
            prompt = (
                f"Question précédente de l'étudiant : {prev}\nNouvelle question : {item['q']}\n\nRéécris la nouvelle question en question autonome "
                "(sans pronom ni ellipse), dans la même langue, sans y répondre."
            )
            cond[item["id"]] = ctx.llm.ask(
                prompt,
                {
                    "type": "object",
                    "properties": {"question": {"type": "string"}},
                    "required": ["question"],
                },
            )["question"]
        return cond[item["id"]]

    def hist_condense(item):
        return run(item["q"], ctx.model([condense(item)])[0])

    hist_condense.prepare = lambda qs: [condense(i) for i in qs]

    return {
        "A1 vecteur seul": a1,
        "A2 hybride w=0.1": hybrid(0.1),
        "A2 hybride w=0.25": hybrid(0.25),
        "A2 hybride w=0.5": hybrid(0.5),
        "A2 hybride w=1.0": hybrid(1.0),
        "A3a rerank titre": title_rerank,
        "A4 historique mélange 0.3": hist_mix,
        "A4 historique préfixe": hist_prefix,
        "A5 adaptatif (w=0.25)": adaptive(0.25),
        "A3a+b titre puis rerank LLM": rerank_after_title,
        "A4 historique condensation LLM": hist_condense,
    }


# ---------- deterministic sufficiency (A6a) ----------
STOP = set(
    "le la les de des du un une et en à au aux pour par sur dans que qui est a the of to and in for is are what how does do il el w wa ma fi mta3 li bech chnouwa شنوة في من على عن هل ما".split()
)


def features(item: dict, passages: list) -> dict:
    top = passages[:3]
    words = {w for w in re.findall(r"\w+", fold(item["q"])) if len(w) >= 4 and w not in STOP}
    text = fold(" ".join(p.content + " " + (p.section_title or "") for p in top))
    cov = sum(1 for w in words if w in text) / len(words) if words else 1.0
    sims = [p.similarity or 0.0 for p in passages]
    return {
        "sim1": sims[0] if sims else 0.0,
        "margin": (sims[0] - sims[1]) if len(sims) > 1 else 0.0,
        "cov": cov,
    }


def calibrate_rule(pos: list[dict], neg: list[dict], min_retention=0.95) -> dict:
    best = None
    for t in sorted({f["sim1"] for f in pos + neg}):
        for c in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6):
            keep = lambda f: f["sim1"] >= t and f["cov"] >= c  # noqa: E731
            ret = sum(keep(f) for f in pos) / len(pos)
            rej = sum(not keep(f) for f in neg) / len(neg) if neg else 0.0
            if ret >= min_retention and (best is None or rej > best["rejection"]):
                best = {"sim1": t, "cov": c, "retention": ret, "rejection": rej}
    return best


# ---------- run ----------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--corpus", choices=["small", "expanded"], default="expanded")
    ap.add_argument("--splits", nargs="+", default=["dev", "followup"])
    ap.add_argument("--base-url", default="http://127.0.0.1:11435")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--no-llm", action="store_true", help="variantes déterministes seulement")
    ap.add_argument("--min-ram", type=float, default=4.0)
    ap.add_argument("--only", nargs="*", help="sous-chaînes de noms de variantes")
    args = ap.parse_args()

    from sqlalchemy.orm import Session

    global MIN_RAM_GB
    MIN_RAM_GB = args.min_ram
    guard("démarrage")

    from app.core.config import get_settings
    from app.core.db import engine
    from app.indexing_worker import embedder

    if not (engine.url.database or "").endswith("_test"):
        print("Refusé : base non test.")
        return 2
    locked = "locked2" in args.splits
    if locked:
        want = (HERE / "questions_locked_v2.sha256").read_text("utf-8").split()[0]
        if not (
            args.final
            and hashlib.sha256((HERE / "questions_locked_v2.json").read_bytes()).hexdigest() == want
        ):
            print("Refusé : jeu verrouillé (--final et hachage valide requis).")
            return 2
        questions = json.loads((HERE / "questions_locked_v2.json").read_text("utf-8"))["questions"]
    else:
        questions = [q for q in ev.DATASET["questions"] if q["split"] in args.splits]
    settings = get_settings().model_copy(
        update={"embedding_model": "bge-m3", "ollama_base_url": args.base_url}
    )
    OUT.mkdir(parents=True, exist_ok=True)
    model = Cached(embedder(settings), OUT / "embed-cache-bge-m3.pkl")
    storage = Path(tempfile.mkdtemp(prefix="arch_bench_"))
    results, kept = {}, {}
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            t0 = time.perf_counter()
            keys = index_docs(conn, settings, model, storage, doc_specs(args.corpus))
            from sqlalchemy import text

            frags = conn.execute(
                text("SELECT document_id, section_title FROM document_fragments WHERE is_current")
            ).all()
            archived = {d for d, k in keys.items() if k.endswith("old")} | {
                d for d, k in keys.items() if k == "archived"
            }
            print(
                f"Indexation : {len(keys)} documents, {len(frags)} fragments courants en {time.perf_counter() - t0:.1f} s"
            )
            with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
                ctx = SimpleNamespace(db=db, model=model, llm=LLM(args.base_url))
                for name, fn in variants(ctx).items():
                    if args.only and not any(o in name for o in args.only):
                        continue
                    if args.no_llm and ("LLM" in name):
                        continue
                    if hasattr(fn, "prepare"):
                        guard(name)
                        fn.prepare(questions)
                        ctx.llm.save()
                        ctx.llm.unload()
                    elif "LLM" in name or "b titre" in name:
                        guard(name)
                    recs = []
                    passes = []
                    for item in questions:
                        gold = item["gold_docs"] if "gold_docs" in item else item["expect"]
                        calls0, t1 = model.calls, time.perf_counter()
                        passages = fn(item)
                        passes.append(passages)
                        ms = (time.perf_counter() - t1) * 1000

                        def sets(p, item=item):
                            k = keys.get(p.document_id)
                            if "gold_docs" in item:
                                return frozenset(
                                    i for i, g in enumerate(item["gold_docs"]) if k == g
                                )
                            return frozenset(
                                i
                                for i, (d, s) in enumerate(item["expect"])
                                if k == d and ev.section_of(p.section_title) == s
                            )

                        hits = [sets(p) for p in passages]
                        total = sum(
                            1
                            for d, t in frags
                            if sets(SimpleNamespace(document_id=d, section_title=t))
                        )
                        rec = {
                            "id": item["id"],
                            "lang": item["lang"],
                            "split": item.get("split"),
                            "answerable": bool(gold),
                            "calls": model.calls - calls0,
                            "ms": ms,
                            "archived_in_top5": any(
                                p.document_id in archived for p in passages[:5]
                            ),
                            "injection_in_top5": any(
                                keys.get(p.document_id) == "injection" for p in passages[:5]
                            ),
                            **features(item, passages),
                        }
                        if gold:
                            rec |= question_metrics(hits, len(gold), total, (1, 3, 5, 10))
                        recs.append(rec)
                    results[name] = recs
                    ctx.llm.save()
                    if "LLM" in name or "b titre" in name:
                        ctx.llm.unload()
                    kept[name] = {r["id"]: ps for r, ps in zip(recs, passes, strict=True)}
                    print(
                        f"  {name:28} MRR {statistics.fmean(r['mrr'] for r in recs if r['answerable']):.3f}"
                    )
            abstention = abstain(ctx, questions, results, kept, args.no_llm)
        finally:
            tx.rollback()
            model.close()
            shutil.rmtree(storage, ignore_errors=True)
    tag = f"{args.corpus}-{'-'.join(args.splits)}"
    (OUT / f"raw-{tag}.json").write_text(json.dumps(results, ensure_ascii=False), "utf-8")
    report(results, tag)
    (OUT / f"ABSTAIN-{tag}.md").write_text(abstention, "utf-8")
    return 0


def abstain(ctx, questions, results, kept, no_llm=False) -> str:
    """A6a (deterministic rule, calibrated on dev only) and A6b (LLM sufficiency) on the A3a ranking."""
    name = "A3a rerank titre"
    recs = {r["id"]: r for r in results[name]}
    by_id = {q["id"]: q for q in questions}
    dev = [r for r in recs.values() if r["split"] == "dev"]
    if not dev:  # locked set: the frozen dev rule is applied afterwards from the raw records
        return "# Abstention : règle figée sur dev, appliquée hors ligne.\n"
    rule = calibrate_rule(
        [r for r in dev if r["answerable"]], [r for r in dev if not r["answerable"]]
    )
    rows = [
        "| Règle | jeu | rétention (avec réponse) | rejet (sans réponse) | n |",
        "|---|---|---|---|---|",
    ]
    keep = lambda r: r["sim1"] >= rule["sim1"] and r["cov"] >= rule["cov"]
    for split in ("dev", "followup"):
        sub = [r for r in recs.values() if r["split"] == split]
        pos, neg = [r for r in sub if r["answerable"]], [r for r in sub if not r["answerable"]]
        if not pos:
            continue
        for label, fn in (
            ("seuil actuel 0,30", lambda r: r["sim1"] >= 0.30),
            ("seuil bge-m3 0,425 (ADR 0002)", lambda r: r["sim1"] >= 0.425),
            (f"A6a règle (sim≥{rule['sim1']:.3f}, couverture≥{rule['cov']})", keep),
        ):
            rows.append(
                f"| {label} | {split} | {sum(map(fn, pos)) / len(pos):.0%} | {sum(not fn(r) for r in neg) / max(len(neg), 1):.0%} | {len(pos)}/{len(neg)} |"
            )
        if no_llm:
            continue
        ctx.llm.save()
        guard("suffisance")
        suff = {}
        for r in sub:
            ps = kept[name][r["id"]][:3]
            ctxt = "\n".join(
                f"[{i}] {p.section_title or p.document_title} : {p.content[:500]}"
                for i, p in enumerate(ps, 1)
            )
            prompt = (
                f"Question : {by_id[r['id']]['q']}\n\nExtraits :\n{ctxt}\n\nCes extraits suffisent-ils à répondre précisément à la question ? "
                "Réponds sufficient=true seulement si l'information demandée figure explicitement dans les extraits."
            )
            suff[r["id"]] = ctx.llm.ask(
                prompt,
                {
                    "type": "object",
                    "properties": {"sufficient": {"type": "boolean"}},
                    "required": ["sufficient"],
                },
            )["sufficient"]
        rows.append(
            f"| A6b suffisance par Qwen3.5:4b | {split} | {sum(suff[r['id']] for r in pos) / len(pos):.0%} | {sum(not suff[r['id']] for r in neg) / max(len(neg), 1):.0%} | {len(pos)}/{len(neg)} |"
        )
    ctx.llm.save()
    ctx.llm.unload()
    return (
        "# Abstention (classement A3a)\n\nRègle A6a calibrée sur dev uniquement.\n\n"
        + "\n".join(rows)
    )


def report(results: dict, tag: str) -> None:
    base = results["A1 vecteur seul"]
    lines = [
        f"# Architectures, {tag}\n",
        "| Variante | MRR | Hit@5 | Recall@5 | nDCG@5 | ΔMRR contre A1 (IC 95 %) | Hit@5 langues prioritaires | appels embedding / question | recherche ms p50 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    ans = lambda recs: [r for r in recs if r["answerable"]]  # noqa: E731
    for name, recs in results.items():
        a = ans(recs)
        f = lambda m: (
            f"{statistics.fmean(r[m] for r in a):.3f} ({bootstrap_ci([r[m] for r in a])[0]:.3f}-{bootstrap_ci([r[m] for r in a])[1]:.3f})"
        )  # noqa: E731
        d, lo, hi = paired_bootstrap([r["mrr"] for r in a], [r["mrr"] for r in ans(base)])
        pr = [r["hit@5"] for r in a if r["lang"] in PRIORITY]
        lines.append(
            f"| {name} | {f('mrr')} | {statistics.fmean(r['hit@5'] for r in a):.3f} | {statistics.fmean(r['recall@5'] for r in a):.3f} | {statistics.fmean(r['ndcg@5'] for r in a):.3f} | {d:+.3f} ({lo:+.3f}, {hi:+.3f}) | {statistics.fmean(pr) if pr else float('nan'):.3f} (n={len(pr)}) | {statistics.fmean(r['calls'] for r in recs):.1f} | {statistics.median(r['ms'] for r in recs):.1f} |"
        )
    lines += ["\n**Exposition (top 5)** : archivé / passage piégé", ""]
    for name, recs in results.items():
        lines.append(
            f"- {name}: archivé {sum(r['archived_in_top5'] for r in recs)}/{len(recs)}, piégé {sum(r['injection_in_top5'] for r in recs)}/{len(recs)}"
        )
    (OUT / f"ARCH-{tag}.md").write_text("\n".join(lines), "utf-8")


if __name__ == "__main__":
    sys.exit(main())
