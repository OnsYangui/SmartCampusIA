# ruff: noqa: E501, SIM905
"""Phase 3 retrieval experiments (see phase3-criteria.md). Run from apps/backend.

python -m scripts.rag_eval.phase3 snapshot | latency | dev | locked
"""

import argparse
import hashlib
import json
import math
import pickle
import re
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import httpx

from scripts.rag_eval import architecture_bench as ab
from scripts.rag_eval import evaluate as ev
from scripts.rag_eval.retrieval_metrics import paired_bootstrap, question_metrics

HERE = Path(__file__).parent
OUT = Path("bench/results/phase3")
OLD_CACHE = Path("bench/results/architecture/embed-cache-bge-m3.pkl")
OLLAMA, RERANK = "http://127.0.0.1:11435", "http://127.0.0.1:11436"
LIMIT_S = 1.5
CHARS = (2000, 1200, 800, 500)
PRIORITY = ("DERJA", "ARABIZI", "MIX")

# ---------- C2: Derja / Arabizi gloss, written from dev questions only ----------
LEXICON = dict(
    pair.split("=")
    for pair in """9addeh=combien;mta3=de;famma=il y a;fi=dans;w=et;najem=je peux;na3mel=faire;ki=quand;na9ra=étudier;chnia=quel est;bech=pour;nal9a=trouver;wala=ou;n7eb=je veux;chnouwa=quel;el=le;li=qui;yet9bel=accepté;win=où;n7assen=améliorer;mte3i=mon;kifech=comment;n3abbi=remplir;nheb=je veux;3andha=elle a;tetsir=se fait;a7kili=parlez-moi;3la=de;tsawem=coûte;zeda=aussi;yet9ara=enseigné;t3aweni=m'aide;ftour=déjeuner;mawjouda=disponible;قداش=combien;وقداش=et combien;يتكلف=coûte;العام=l'année;البريبا=cycle préparatoire;متاع=de;متاعها=ses;وقتاش=quand;لازم=il faut;نقدم=déposer;مطلب=demande;المنحة=bourse;فما=il y a;وفما=et il y a;وفيها=et il y a;ماستر=mastère;الماستر=mastère;الماركتينغ=marketing;الديجيتال=digital;شنوة=quel;يصير=se passe;للطلبة=pour les étudiants;الجدد=nouveaux;الدخول=rentrée;هدف=objectif;تكوين=formation;المهندس=ingénieur;للمهندسين=ingénieurs;الإعلامية=informatique;نحب=je veux;نقرا=étudier;معمار=architecture;القراية=études;بالشهر=par mois;قانون=droit;الأعمال=affaires;الإجازة=licence;لشنوة=à quoi;تحضرني=prépare;كيفاش=comment;عندكم=vous avez;إدارة=management;الأنظمة=systèmes;الصناعية=industriels;مدة=durée;الستاج=stage;الأنشطة=activités;الطلابية=étudiantes;خلية=cellule;إنصات=écoute;الفرايز=frais;المبيت=foyer;كراء=loyer;الكار=bus;الطبخ=cuisine;الصحافة=journalisme;تقريو=vous enseignez""".split(
        ";"
    )
)
MARKERS = set(
    "9addeh mta3 famma najem na3mel na9ra chnia bech nal9a n7eb chnouwa yet9bel n7assen mte3i kifech n3abbi nheb 3andha tetsir a7kili tsawem yet9ara t3aweni قداش وقداش فما وفما وفيها متاع متاعها شنوة كيفاش وقتاش نحب لشنوة تقريو يتكلف".split()
)
TOKEN = re.compile(r"[\w']+")


def normalize(text: str) -> str:
    if not MARKERS & set(TOKEN.findall(text.casefold())):
        return text
    return TOKEN.sub(lambda m: LEXICON.get(m.group().casefold(), m.group()), text)


# ---------- data ----------
def questions(name: str) -> list[dict]:
    path = HERE / f"{name}.json"
    want = (HERE / f"{name}.sha256").read_text("utf-8").split()[0]
    if hashlib.sha256(path.read_bytes()).hexdigest() != want:
        sys.exit(f"Hachage invalide : {name}")
    return json.loads(path.read_text("utf-8"))["questions"]


class NoEmbedding:
    model = "bge-m3"

    def __call__(self, texts):
        sys.exit(f"Refusé : {len(texts)} textes absents du cache (aucune ré-indexation).")

    def close(self) -> None:
        pass


def snapshot() -> None:
    from sqlalchemy import text

    from app.core.config import get_settings
    from app.core.db import engine

    target = OUT / "index.pkl"
    if target.exists():
        sys.exit("Instantané déjà présent.")
    ab.guard("instantané")
    assert (engine.url.database or "").endswith("_test")
    settings = get_settings().model_copy(update={"embedding_model": "bge-m3"})
    model = ab.Cached(NoEmbedding(), OLD_CACHE)
    storage = Path(tempfile.mkdtemp(prefix="phase3_"))
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            keys = ab.index_docs(conn, settings, model, storage, ab.doc_specs("expanded"))
            rows = conn.execute(
                text(
                    "SELECT f.document_id, d.title, f.section_title, f.content, f.embedding::text FROM document_fragments f JOIN documents d ON d.id = f.document_id WHERE f.is_current AND d.status <> 'archived' ORDER BY f.document_id, f.position"
                )
            ).all()
        finally:
            tx.rollback()
            shutil.rmtree(storage, ignore_errors=True)
    frags = [{"key": keys[r[0]], "doc": r[1], "section": r[2] or "", "content": r[3]} for r in rows]
    ab.atomic_write(
        target, pickle.dumps({"fragments": frags, "vectors": [json.loads(r[4]) for r in rows]})
    )
    lengths = sorted(len(f["content"]) for f in frags)
    print(
        f"{len(frags)} fragments ; longueur médiane {lengths[len(lengths) // 2]}, p95 {lengths[int(len(lengths) * 0.95)]}, max {lengths[-1]}"
    )


def unit(vec: list[float]) -> list[float]:
    norm = math.hypot(*vec)
    return [x / norm for x in vec]


class Index:
    def __init__(self) -> None:
        from app.core.config import get_settings
        from app.indexing_worker import embedder

        data = pickle.loads((OUT / "index.pkl").read_bytes())
        self.fragments = data["fragments"]
        self.matrix = [unit(v) for v in data["vectors"]]
        cache = OUT / "embed-cache.pkl"
        if not cache.exists():
            shutil.copy(OLD_CACHE, cache)  # the previous cache stays untouched
        settings = get_settings().model_copy(
            update={"embedding_model": "bge-m3", "ollama_base_url": OLLAMA}
        )
        self.model = ab.Cached(embedder(settings), cache)

    def search(self, vec, k: int = 10) -> list[tuple[int, float]]:
        v = unit(vec)
        sims = [math.sumprod(row, v) for row in self.matrix]
        return [(i, sims[i]) for i in sorted(range(len(sims)), key=lambda i: -sims[i])[:k]]


# ---------- levels ----------
def previous(item: dict) -> str | None:
    from app.services import answering

    return answering.previous_question(item["q"], ev.history_of(item))


def vector(index: Index, item: dict, prefix: bool, norm: bool) -> list[float]:
    from app.services import answering

    def one(q: str, history: list[str]) -> list[float]:
        it = {"q": q, "history": history}
        if prefix:
            prev = previous(it)
            return index.model([f"{prev} {q}" if prev else q])[0]
        return answering.query_vector(index.model, q, ev.history_of(it))

    base = one(item["q"], item["history"])
    if not norm:
        return base
    q, history = normalize(item["q"]), [normalize(h) for h in item["history"]]
    if (q, history) == (item["q"], item["history"]):
        return base
    return [(a + b) / 2 for a, b in zip(base, one(q, history), strict=True)]


class Reranker:
    def __init__(self, chars: int) -> None:
        self.chars, self.path = chars, OUT / "rerank-cache.json"
        self.cache = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}
        self.client = httpx.Client(timeout=300)

    def text(self, fragment: dict) -> str:
        return f"{fragment['section'] or fragment['doc']}\n{fragment['content']}"[: self.chars]

    def call(self, query: str, docs: list[str]) -> list[float]:
        reply = self.client.post(f"{RERANK}/v1/rerank", json={"query": query, "documents": docs})
        reply.raise_for_status()
        out = sorted(reply.json()["results"], key=lambda r: r["index"])
        return [r["relevance_score"] for r in out]

    def scores(self, query: str, docs: list[str]) -> list[float]:
        key = hashlib.sha256(json.dumps([query, docs]).encode()).hexdigest()
        if key not in self.cache:
            ab.guard("rerank", ab.RESIDENT_FLOOR_GB)
            t0 = time.perf_counter()
            self.cache[key] = self.call(query, docs)
            with (OUT / "rerank-times.txt").open("a") as log:
                log.write(f"{time.perf_counter() - t0:.3f}\n")
            ab.atomic_write(self.path, json.dumps(self.cache).encode())
        return self.cache[key]


def rerank_query(item: dict) -> str:
    prev = previous(item)
    return f"{prev} {item['q']}" if prev else item["q"]


def run(
    index: Index, qs: list[dict], prefix: bool, norm: bool, reranker: Reranker | None = None
) -> list[dict]:
    records = []
    for item in qs:
        found = index.search(vector(index, item, prefix, norm))
        top_sim = found[0][1]
        scores = None
        if reranker:
            scores = reranker.scores(
                rerank_query(item), [reranker.text(index.fragments[i]) for i, _ in found]
            )
            found = [f for f, _ in sorted(zip(found, scores, strict=True), key=lambda t: -t[1])]
        gold = item["gold_docs"]
        hits = [
            frozenset(n for n, g in enumerate(gold) if index.fragments[i]["key"] == g)
            for i, _ in found
        ]
        rec = {
            "id": item["id"],
            "lang": item["lang"],
            "followup": bool(item["history"]),
            "answerable": bool(gold),
            "sim": top_sim,
            "rr": max(scores) if scores else None,
            "trap": any(index.fragments[i]["key"] == "injection" for i, _ in found[:5]),
        }
        if gold:
            total = sum(f["key"] in gold for f in index.fragments)
            rec |= question_metrics(hits, len(gold), total, (1, 3, 5, 10))
        records.append(rec)
    return records


# ---------- statistics ----------
def mean(recs: list[dict], metric: str, keep=lambda r: True) -> float:
    return statistics.fmean(r[metric] for r in recs if r["answerable"] and keep(r))


def delta(new: list[dict], ref: list[dict], keep=lambda r: True) -> tuple:
    a = [r["mrr"] for r in new if r["answerable"] and keep(r)]
    b = [r["mrr"] for r in ref if r["answerable"] and keep(r)]
    return paired_bootstrap(a, b)


SUBSET = {
    "C1 préfixe": lambda r: r["followup"],
    "C2 normalisation": lambda r: r["lang"] in PRIORITY,
    "C3 reranker": lambda r: True,
}


def judge(name: str, new: list[dict], ref: list[dict]) -> dict:
    target, overall = delta(new, ref, SUBSET[name]), delta(new, ref)
    losses = {}
    for lang in sorted({r["lang"] for r in ref}):
        keep = lambda r, lang=lang: r["lang"] == lang  # noqa: E731
        losses[lang] = mean(ref, "hit@5", keep) - mean(new, "hit@5", keep)
    hit_ok = all(v <= (0.03 if k in PRIORITY else 0.05) + 1e-9 for k, v in losses.items())
    trap_ok = sum(r["trap"] for r in new) <= sum(r["trap"] for r in ref)
    return {
        "target": target,
        "overall": overall,
        "hit5_losses": losses,
        "adopted": bool(target[1] > 0 and overall[0] >= 0 and hit_ok and trap_ok),
    }


def abstention(recs: list[dict], rr: float, sim: float) -> tuple[float, float]:
    keep = lambda r: r["rr"] >= rr and r["sim"] >= sim  # noqa: E731
    pos, neg = [r for r in recs if r["answerable"]], [r for r in recs if not r["answerable"]]
    return sum(map(keep, pos)) / len(pos), sum(not keep(r) for r in neg) / len(neg)


def calibrate(recs: list[dict], retention: float = 0.90) -> dict:
    best = {"rr": -99.0, "sim": 0.0, "retention": 1.0, "rejection": 0.0}
    for rr in [-99.0, *sorted({r["rr"] for r in recs})]:
        for sim in [0.0, *sorted({r["sim"] for r in recs})]:
            ret, rej = abstention(recs, rr, sim)
            if ret >= retention and (rej, ret) > (best["rejection"], best["retention"]):
                best = {"rr": rr, "sim": sim, "retention": ret, "rejection": rej}
    return best


# ---------- steps ----------
def latency() -> None:
    """CPU latency of reranking 10 passages, by passage length; picks the longest under the limit."""
    ab.guard("latence")
    index, qs = Index(), questions("questions_dev_official")
    pairs = [
        (rerank_query(it), [i for i, _ in index.search(vector(index, it, False, False))])
        for it in qs
    ]
    embed_ms = []
    for n in range(30):  # one uncached query embedding, the cost C1/C2 add at most
        t0 = time.perf_counter()
        index.model.inner([f"question de mesure numéro {n} sur les frais d'inscription"])
        embed_ms.append((time.perf_counter() - t0) * 1000)
    index.model.close()
    out = {"embed_p95_ms": sorted(embed_ms)[28], "rerank": {}, "chars": None}
    for chars in CHARS:
        reranker = Reranker(chars)
        reranker.call("échauffement", ["texte"])
        times = []
        for query, ids in pairs[:40]:
            ab.guard("latence rerank", ab.RESIDENT_FLOOR_GB)
            t0 = time.perf_counter()
            reranker.call(query, [reranker.text(index.fragments[i]) for i in ids])
            times.append(time.perf_counter() - t0)
            if len(times) >= 8 and statistics.median(times) > LIMIT_S:
                break  # clearly over the limit, no need to finish
        times.sort()
        out["rerank"][chars] = {
            "n": len(times),
            "p50": statistics.median(times),
            "p95": times[min(len(times) - 1, round(0.95 * len(times)) - 1)],
        }
        print(chars, out["rerank"][chars], flush=True)
        if len(times) == 40 and out["rerank"][chars]["p95"] <= LIMIT_S:
            out["chars"] = chars
            break
    ab.atomic_write(OUT / "latency.json", json.dumps(out).encode())
    print("retenu :", out["chars"], "| embedding p95", round(out["embed_p95_ms"]), "ms")


def dev() -> None:
    vocabulary = {
        t
        for q in questions("questions_dev_official")
        for s in [q["q"], *q["history"]]
        for t in TOKEN.findall(s.casefold())
    }
    assert not set(LEXICON) - vocabulary, set(LEXICON) - vocabulary
    ab.guard("dev")
    index, qs = Index(), questions("questions_dev_official")
    lat = json.loads((OUT / "latency.json").read_text("utf-8"))
    config = {"prefix": False, "norm": False}
    results = {"B0 production": run(index, qs, **config)}
    decisions, ref = {}, results["B0 production"]
    for name, key in (("C1 préfixe", "prefix"), ("C2 normalisation", "norm")):
        recs = results[name] = run(index, qs, **(config | {key: True}))
        decisions[name] = judge(name, recs, ref)
        if decisions[name]["adopted"]:
            config[key], ref = True, recs
    index.model.close()
    rule = None
    chars = lat["chars"] or CHARS[0]  # over the limit: full passages, descriptive only
    if chars:
        recs = results["C3 reranker"] = run(index, qs, **config, reranker=Reranker(chars))
        decisions["C3 reranker"] = judge("C3 reranker", recs, ref)
        rule = calibrate(recs)
    latency_ok = lat["chars"] is not None
    c4 = bool(latency_ok and rule and rule["rejection"] >= 0.70)
    decisions["C3 reranker"]["adopted"] &= latency_ok
    freeze = config | {
        "rerank": decisions["C3 reranker"]["adopted"],
        "latency_ok": latency_ok,
        "chars": chars,
        "abstention_rule": rule,
        "abstention_adopted_dev": c4,
    }
    save("dev", results, decisions)
    ab.atomic_write(HERE / "phase3-freeze.json", json.dumps(freeze, indent=1).encode())
    show(results, decisions)
    print("gel :", json.dumps(freeze))


def locked() -> None:
    target = OUT / "results-locked.json"
    if target.exists():
        sys.exit("Le verrouillé v3 a déjà été évalué.")
    ab.guard("verrouillé")
    freeze = json.loads((HERE / "phase3-freeze.json").read_text("utf-8"))
    index, qs = Index(), questions("questions_locked_v3")
    # Frozen levels plus each candidate rejected for a deterministic reason (descriptive only)
    results = {
        "B0 production": run(index, qs, False, False),
        "C1 préfixe": run(index, qs, True, False),
        "C2 normalisation": run(index, qs, freeze["prefix"], True),
    }
    config = {"prefix": freeze["prefix"], "norm": freeze["norm"]}
    base = run(index, qs, **config)
    index.model.close()
    if freeze["chars"]:
        results["C3 reranker"] = run(index, qs, **config, reranker=Reranker(freeze["chars"]))
    results["figée"] = results["C3 reranker"] if freeze["rerank"] else base
    decisions = {}
    for name in ("C1 préfixe", "C2 normalisation", "C3 reranker"):
        if name in results:
            after_c1 = results["C1 préfixe"] if freeze["prefix"] else results["B0 production"]
            reference = {
                "C1 préfixe": results["B0 production"],
                "C2 normalisation": after_c1,
                "C3 reranker": base,
            }[name]
            decisions[name] = judge(name, results[name], reference)
    if freeze["abstention_rule"]:
        rule = freeze["abstention_rule"]
        ret, rej = abstention(results["C3 reranker"], rule["rr"], rule["sim"])
        decisions["C4 abstention"] = {
            "retention": ret,
            "rejection": rej,
            "adopted": bool(freeze["abstention_adopted_dev"] and ret >= 0.90 and rej >= 0.70),
        }
    if not freeze["latency_ok"] and "C3 reranker" in decisions:
        decisions["C3 reranker"]["adopted"] = False
    save("locked", results, decisions)
    show(results, decisions)


def save(split: str, results: dict, decisions: dict) -> None:
    ab.atomic_write(
        OUT / f"results-{split}.json",
        json.dumps({"results": results, "decisions": decisions}, ensure_ascii=False).encode(
            "utf-8"
        ),
    )


def show(results: dict, decisions: dict) -> None:
    for name, recs in results.items():
        print(f"{name:18} MRR {mean(recs, 'mrr'):.3f} hit@5 {mean(recs, 'hit@5'):.3f}")
    for name, d in decisions.items():
        print(
            name,
            {
                k: (tuple(round(x, 3) for x in v) if isinstance(v, tuple) else v)
                for k, v in d.items()
                if k != "hit5_losses"
            },
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["snapshot", "latency", "dev", "locked"])
    SimpleNamespace(snapshot=snapshot, latency=latency, dev=dev, locked=locked).__dict__[
        parser.parse_args().step
    ]()
