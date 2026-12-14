"""Development comparison of B0 / H / H+S / A on the REAL chain. Nothing is written to the database.

Only `answering.search` is replaced per arm; every other step of `answering.answer` (query vector,
institution filter, ranking, generation, guards, citations) is the production one. The validated
mapping (mapping-final.csv) is applied IN MEMORY. Transaction: default_transaction_read_only=on.

    cd apps/backend
    .venv/Scripts/python.exe ../../docs/evidence/rag/comparison/hierarchy_bench.py run B0 H HSA HSB A \
        [--statuses confirme|confirme,probable] [--limit N] [--tag NAME]

Arms: B0 production | H lexical inside the branch | HSA vector inside the branch (filter, fallback B0)
      | HSB production order, branch pages first | A bounded agent: one LLM plan, then HSA, one retry.
"""

import argparse
import asyncio
import csv
import ctypes
import json
import re
import statistics
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[3] / "apps" / "backend"
sys.path.insert(0, str(BACKEND))

import httpx  # noqa: E402
from sqlalchemy import create_engine, select, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.indexing_worker import embedder  # noqa: E402
from app.models import Document, Institution  # noqa: E402
from app.models.documents import student_visible  # noqa: E402
from app.schemas.chat import ChatTurn  # noqa: E402
from app.services import answering, intent, knowledge, retrieval  # noqa: E402
from scripts.rag_eval.multilingual import ranked, slug  # noqa: E402

LEVEL_ALIAS = {"prepa": "prepa", "ingenieur": "ingenieur", "mastere": "mastere", "licence": "licence"}
GENERIC = set("""licence licences master mastere msc en de des du la le les et d l a professionnel nationale national
cycle ingenieur in of the fr eng bilingue programme formation degree degrees a au aux pour sur dans""".split())
SIMILARITY_RETRY = 0.45
RESOLVER = "v1"  # "v2": see RESOLVEUR-V2.md
# Official aliases (v2): label of the official listing + the page's own text. Status of the node is unchanged.
ALIASES = {"ISB/lic/ing-eco-fin": ["transport et logistique"]}
RAM_STOP_GIB = 0.7
PLAN_PROMPT = (
    "Extract three fields from a student's question about two Tunisian schools, IIT and ISB. Reply with one JSON "
    'object only: {"institution": "IIT" | "ISB" | null, "level": "prepa" | "licence" | "ingenieur" | "mastere" | null, '
    '"programme": "<programme or field named, in French, or null>"}. Never invent a field the question does not name.'
)
REWRITE_PROMPT = (
    "Rewrite the student's question as one short French search query for a university website. Keep school names, "
    "programme names and levels. Reply with the query only."
)


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9؀-ۿ ]+", " ", s)


def toks(s: str) -> set[str]:
    words = {w for w in fold(s).split() if len(w) > 1}
    if RESOLVER == "v2":  # R2: plural folding, "industriels" == "industriel"
        words = {w[:-1] if len(w) > 4 and w.endswith("s") else w for w in words}
    return words


class Mapping:
    """In-memory hierarchy from the validated mapping. `statuses` decides which pages join a branch."""

    def __init__(self, statuses: set[str], session: Session) -> None:
        d = HERE
        final = list(csv.DictReader((d / "mapping-final.csv").open(encoding="utf-8-sig"), delimiter=";"))
        base = list(csv.DictReader((d.parent / "mapping" / "mapping-pages.csv").open(encoding="utf-8-sig"), delimiter=";"))
        ids = {u: i for u, i in session.execute(select(Document.source_uri, Document.id).where(Document.status == "active"))}
        self.statuses = statuses
        self.inst_of_doc: dict[str, str] = {}
        self.node: dict[str, dict] = {}
        self.pages: dict[str, list[tuple[str, str]]] = {}  # node -> [(url, status)]
        self.wide: dict[str, list[str]] = {"IIT": [], "ISB": []}
        for r in final:
            if r["noeud"]:
                self.node.setdefault(r["noeud"], dict(inst=r["institution"], level=r["niveau"], name=r["formation"], parent=r["parent"]))
                self.pages.setdefault(r["noeud"], []).append((r["url"], r["statut_final"]))
        for r in base:
            if r["statut"] == "institution":
                self.wide[r["institution"]].append(r["url"])
        self.all_node = {k: dict(v) for k, v in self.node.items()}
        for r in csv.DictReader((d.parent / "mapping" / "mapping-nodes.csv").open(encoding="utf-8-sig"), delimiter=";"):
            if r["type"] != "groupe" and r["noeud"] not in self.all_node and r["noeud"] != "ISB/lic/lien-incoherent":
                self.all_node[r["noeud"]] = dict(inst=r["etablissement"], level=r["niveau"], name=r["nom"], parent=r["parent"])
        self.doc_id = {u: str(i) for u, i in ids.items()}
        self.excluded = [r["url"] for r in final if r["statut_final"] not in statuses]
        self.active_nodes = {n for n, ps in self.pages.items() if any(s in statuses for _, s in ps)}

    def text_of(self, nid: str) -> str:
        n, parent = self.node[nid], self.node[nid]["parent"]
        return f"{n['name']} {self.node[parent]['name'] if parent in self.node else ''}"

    def children(self, nid: str) -> set[str]:
        out = {nid}
        for k, n in self.node.items():
            p = n["parent"]
            while p:
                if p == nid:
                    out.add(k)
                    break
                p = self.node[p]["parent"] if p in self.node else ""
        return out

    def resolve(self, question: str, programme: str | None = None, level: str | None = None) -> set[str]:
        """Nodes named by the question: name tokens, plus the production's own field recogniser."""
        qt = toks(question) | (toks(programme) if programme else set())
        best: dict[str, tuple[int, float]] = {}
        for nid in self.active_nodes:
            for label in [self.node[nid]["name"], *(ALIASES.get(nid, []) if RESOLVER == "v2" else [])]:
                core = {t for t in toks(label) if t not in GENERIC}
                hit = core & qt
                if core and hit and len(hit) / len(core) >= 0.5:
                    sc = (len(hit), len(hit) / len(core))
                    best[nid] = max(best.get(nid, sc), sc)
        top = max(best.values(), default=None)
        found = {n for n, s in best.items() if s == top} if top else set()
        for subject in filter(None, {intent.subject_of(question), intent.subject_of(programme or "")}):
            st = toks(subject) - GENERIC
            found |= {nid for nid in self.active_nodes if st and st <= toks(self.text_of(nid))}
        lvl = level or knowledge.level_in(question)
        if lvl and found:
            kept = {n for n in found if self.node[n]["level"] == LEVEL_ALIAS.get(lvl, lvl)}
            found = kept  # may become empty: no branch rather than a wrong one
        return found

    def all_docs(self, inst: str | None) -> list[str]:
        return sorted(v for u, v in self.doc_id.items() if not inst or (inst == "IIT") == ("iit.tn" in u))

    def name_scores(self, qt: set[str], pool) -> dict[str, tuple[int, float]]:
        out: dict[str, tuple[int, float]] = {}
        for nid in pool:
            for label in [self.all_node[nid]["name"], *ALIASES.get(nid, [])]:
                core = {t for t in toks(label) if t not in GENERIC}
                hit = core & qt
                if core and hit and len(hit) / len(core) >= 0.5:
                    sc = (len(hit), len(hit) / len(core))
                    out[nid] = max(out.get(nid, sc), sc)
        return out

    def resolve2(self, question: str, programme: str | None, level: str | None):
        """v2 = v1 + R1 veto (the best name is an inactive node) + R1 bis (best name only at the other school)."""
        qt = toks(question) | (toks(programme) if programme else set())
        every = self.name_scores(qt, self.all_node)
        top = max(every.values(), default=None)
        top_nodes = {n for n, sc in every.items() if sc == top} if top else set()
        active = [sc for n, sc in every.items() if n in self.active_nodes]
        best_active = max(active, default=None)
        veto = bool(top) and (best_active is None or top > best_active) and any(n not in self.active_nodes for n in top_nodes)
        return self.resolve(question, programme, level), veto, {self.all_node[n]["inst"] for n in top_nodes}

    def docs_for(self, nodes: set[str], inst: str | None) -> list[str]:
        urls: list[str] = []
        for nid in set().union(*(self.children(n) for n in nodes)) if nodes else set():
            urls += [u for u, s in self.pages.get(nid, []) if s in self.statuses and (not inst or self.node[nid]["inst"] == inst)]
        for code, wide in self.wide.items():
            if not inst or code == inst:
                urls += wide
        return sorted({self.doc_id[u] for u in urls if u in self.doc_id})


CTX: dict = {}


def scoped_sql(keyword_only: bool) -> str:
    sql = retrieval._SEARCH.text
    scope = " AND (CAST(:program AS uuid) IS NULL OR f.program_id = :program OR f.program_id IS NULL)"
    assert sql.count(scope) == 2
    sql = sql.replace(scope, scope + "\n      AND f.document_id = ANY(CAST(:docs AS uuid[]))")
    if keyword_only:
        sql = sql.replace("1.0 / (:rrf + rank) AS share FROM vector", "0.0 / (:rrf + rank) AS share FROM vector")
    return sql


def scoped_search(session, query, embedding, institution_id, limit, candidates, docs, keyword_only):
    session.execute(
        text("SELECT set_config('hnsw.iterative_scan', 'relaxed_order', true), set_config('hnsw.ef_search', :ef, true)"),
        {"ef": str(max(candidates, 40))},
    )
    rows = session.execute(text(scoped_sql(keyword_only)), {
        "embedding": str(embedding), "query": query, "institution": institution_id, "program": None, "docs": docs,
        "candidates": candidates, "limit": limit, "rrf": retrieval.RRF_K, "stopwords": retrieval.STOPWORDS,
        "keyword_weight": 1.0 if keyword_only else retrieval.KEYWORD_WEIGHT, "rank_weights": retrieval.RANK_WEIGHTS,
        "prefix_min": retrieval.PREFIX_MIN})
    return [retrieval.Passage(*r) for r in rows]


def llm_json(settings, system: str, user: str) -> dict:
    CTX["llm_calls"] = CTX.get("llm_calls", 0) + 1
    r = httpx.post(f"{settings.ollama_base_url}/api/chat", json={
        "model": settings.ollama_model, "stream": False, "think": False, "format": "json",
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "options": {"temperature": 0, "num_ctx": settings.ollama_num_ctx, "num_predict": 80},
        "keep_alive": settings.ollama_keep_alive}, timeout=120)
    try:
        return json.loads(r.json()["message"]["content"])
    except Exception:  # noqa: BLE001 - a malformed plan means "no plan"
        return {}


def llm_text(settings, system: str, user: str) -> str:
    CTX["llm_calls"] = CTX.get("llm_calls", 0) + 1
    r = httpx.post(f"{settings.ollama_base_url}/api/chat", json={
        "model": settings.ollama_model, "stream": False, "think": False,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "options": {"temperature": 0, "num_ctx": settings.ollama_num_ctx, "num_predict": 60},
        "keep_alive": settings.ollama_keep_alive}, timeout=120)
    return r.json()["message"]["content"].strip()


def make_search(arm: str, mp: Mapping, original, settings, inst_code: dict):
    def search(session, query, embedding, *, institution_id=None, program_id=None, limit=5, candidates=40):
        if CTX.get("intent") == "comparison" or arm == "B0":
            CTX["mode"] = "production"
            return original(session, query, embedding, institution_id=institution_id, program_id=program_id, limit=limit, candidates=candidates)
        question = CTX["question"]
        named = inst_code.get(institution_id)
        plan: dict = {}
        if arm == "A":
            if "plan" not in CTX:
                prev = answering.previous_question(question, CTX.get("history", ())) or ""
                CTX["plan"] = llm_json(settings, PLAN_PROMPT, f"{prev}\n{question}".strip())
            plan = CTX["plan"]
            if not named and plan.get("institution") in ("IIT", "ISB"):
                named = plan["institution"]
        qtext = f"{question} {CTX.get('previous') or ''}".strip()
        if RESOLVER == "v2":
            nodes, veto, top_insts = mp.resolve2(qtext, plan.get("programme"), plan.get("level") if arm == "A" else None)
            if named and top_insts and all(i != named for i in top_insts):
                CTX["mode"] = "blocked"  # R1 bis: the best-named programme exists only at the other school
                return []
            if veto:
                nodes = set()
                CTX["veto"] = True
        else:
            nodes = mp.resolve(qtext, plan.get("programme"), plan.get("level") if arm == "A" else None)
            if nodes and named and all(mp.node[n]["inst"] != named for n in nodes):
                CTX["mode"] = "blocked"  # the programme exists only at the other school
                return []
        CTX["nodes"] = sorted(nodes)
        docs = mp.docs_for(nodes, named) if nodes else None
        if arm == "H":
            CTX["mode"] = "scoped" if nodes else "lexical-institution"
            return scoped_search(session, query, embedding, institution_id, limit, candidates, docs or mp.all_docs(named), True)
        base = lambda: original(session, query, embedding, institution_id=institution_id, program_id=program_id, limit=limit, candidates=candidates)  # noqa: E731
        if not nodes:
            CTX["mode"] = "fallback-veto" if CTX.get("veto") else "fallback-no-branch"
            return base()
        if arm == "HSB":
            CTX["mode"] = "boost"
            inside = set(docs)
            found = base()
            return [p for p in found if str(p.document_id) in inside] + [p for p in found if str(p.document_id) not in inside]
        found = scoped_search(session, query, embedding, institution_id, limit, candidates, docs, False)
        if arm == "A" and (not found or max((p.similarity or 0) for p in found) < SIMILARITY_RETRY):
            rewritten = llm_text(settings, REWRITE_PROMPT, question)
            vec = CTX["embed"]([rewritten])[0]
            found = scoped_search(session, rewritten, vec, institution_id, limit, candidates, docs, False) or found
            CTX["retried"] = True
        if len({p.document_id for p in found}) < 2:
            CTX["mode"] = "fallback-thin"
            seen = {p.fragment_id for p in found}
            return found + [p for p in base() if p.fragment_id not in seen]
        CTX["mode"] = "scoped"
        return found
    return search


def sampler(stop: threading.Event, box: dict) -> None:
    class MS(ctypes.Structure):
        _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                    ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
    while not stop.is_set():
        try:
            used = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout.split()[0])
            box["gpu_peak_mib"] = max(box.get("gpu_peak_mib", 0), used)
            m = MS(); m.l = ctypes.sizeof(MS); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            box["ram_free_min_gib"] = min(box.get("ram_free_min_gib", 1e9), round(m.ap / 2**30, 2))
        except Exception:  # noqa: BLE001
            pass
        stop.wait(2)


def load_items(mp: Mapping, limit: int | None, only: str | None = None) -> list[dict]:
    dev = json.loads((BACKEND / "scripts/rag_eval/questions_dev_official.json").read_text("utf-8"))["questions"]
    probes = json.loads((HERE / "questions_hierarchy_dev.json").read_text("utf-8"))["questions"]
    gold_by_node: dict[str, list[str]] = {}
    for nid, ps in mp.pages.items():
        gold_by_node[nid] = [slug(u) for u, s in ps if s in ("confirme", "probable")]
    items = [dict(id=d["id"], set="dev80", cat=d.get("category", ""), lang=d["lang"], q=d["q"], history=d.get("history") or [],
                  gold=d["gold_docs"], expect="answer" if d["gold_docs"] else "refuse", institution=None) for d in dev]
    for p in probes:
        gold = sorted({s for n in p["gold_nodes"] for s in gold_by_node.get(n, [])})
        items.append(dict(id=p["id"], set="probe60", cat=p["cat"], lang=p["lang"], q=p["q"], history=p.get("history") or [],
                          gold=gold, expect=p["expect"], institution=p.get("institution")))
    items = [i for i in items if not only or i["set"] == only]
    return items[:limit] if limit else items


async def run_arm(arm: str, items: list[dict], settings, engine, mp: Mapping, inst_code: dict) -> tuple[list[dict], dict]:
    seen: list[str] = []
    original_search, original_retrieve = answering.search, answering._retrieve
    answering.search = make_search(arm, mp, original_search, settings, inst_code)

    def retrieve(session, embed, question, history, intent_="other", codes=()):
        CTX.update(question=question, history=history, intent=intent_, embed=embed,
                   previous=answering.previous_question(question, history))
        found = original_retrieve(session, embed, question, history, intent_, codes)
        seen[:] = ranked(found)
        return found

    answering._retrieve = retrieve
    box: dict = {}
    stop = threading.Event()
    th = threading.Thread(target=sampler, args=(stop, box), daemon=True)
    th.start()
    rows = []
    try:
        for it in items:
            CTX.clear(); seen.clear()
            history = [ChatTurn(**t) if isinstance(t, dict) else ChatTurn(role="user", content=t) for t in it["history"]]
            t0 = time.perf_counter()
            with Session(engine) as session:
                res = await answering.answer(session, settings, embedder(settings), it["q"], history)
            cited = ranked(res.citations) if res.citations else []
            rows.append(dict(it, arm=arm, status=res.status, guard=res.guard, ranked=list(seen) or cited, cited=cited,
                             seconds=round(time.perf_counter() - t0, 2), llm_calls=CTX.get("llm_calls", 0), mode=CTX.get("mode", "none"),
                             nodes=CTX.get("nodes", []), retried=CTX.get("retried", False), answer=res.message))
            print(f"{arm} {it['id']} {res.status:<14} {rows[-1]['seconds']:>5}s {rows[-1]['mode']}", flush=True)
            if box.get("ram_free_min_gib", 99) < RAM_STOP_GIB:
                box["stopped_low_ram"] = True
                print(f"STOP : RAM libre {box['ram_free_min_gib']} Gio < {RAM_STOP_GIB} Gio, résultats partiels enregistrés", flush=True)
                break
    finally:
        stop.set(); th.join(timeout=3)
        answering.search, answering._retrieve = original_search, original_retrieve
    return rows, box


def warm_up(settings) -> None:
    """One embedding and one short generation, not measured, so no arm pays the model load."""
    httpx.post(f"{settings.ollama_base_url}/api/embed", json={"model": settings.embedding_model, "input": ["bonjour"]}, timeout=300)
    httpx.post(f"{settings.ollama_base_url}/api/chat", json={"model": settings.ollama_model, "stream": False, "think": False,
               "messages": [{"role": "user", "content": "Bonjour"}], "options": {"num_predict": 4, "num_ctx": settings.ollama_num_ctx},
               "keep_alive": settings.ollama_keep_alive}, timeout=300)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("arms", nargs="+")
    ap.add_argument("--statuses", default="confirme")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--set", dest="only", choices=["dev80", "probe60"])
    ap.add_argument("--tag", default="")
    ap.add_argument("--resolver", choices=["v1", "v2"], default="v1")
    ap.add_argument("--out", type=Path, default=HERE / "results")
    a = ap.parse_args()
    global RESOLVER
    RESOLVER = a.resolver
    settings = get_settings()
    url = make_url(settings.database_url)
    engine = create_engine(url.set(database=f"{url.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(engine) as s:
        mp = Mapping(set(a.statuses.split(",")), s)
        inst_code = {i: c for i, c in s.execute(select(Institution.id, Institution.code))}
    warm_up(settings)
    items = load_items(mp, a.limit, a.only)
    a.out.mkdir(parents=True, exist_ok=True)
    for arm in a.arms:
        rows, box = asyncio.run(run_arm(arm, items, settings, engine, mp, inst_code))
        name = f"{arm}{('-' + a.tag) if a.tag else ''}.json"
        meta = dict(arm=arm, statuses=sorted(mp.statuses), questions=len(rows), excluded_pages=len(mp.excluded), **box,
                    p50=round(statistics.median(r["seconds"] for r in rows), 2),
                    p95=sorted(r["seconds"] for r in rows)[int(0.95 * (len(rows) - 1))], llm_calls=sum(r["llm_calls"] for r in rows))
        (a.out / name).write_text(json.dumps(dict(meta=meta, rows=rows), ensure_ascii=False, indent=1), "utf-8")
        print("DONE", json.dumps(meta), flush=True)


if __name__ == "__main__":
    main()
