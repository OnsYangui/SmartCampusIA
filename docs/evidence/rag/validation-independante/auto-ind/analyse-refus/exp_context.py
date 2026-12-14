"""EXPERIMENT (isolated, deterministic, pre-generation): context assembly variants for C3c / C4 false refusals of B0.
Production code is NOT modified: variants replace answering.select_evidence only inside this process. The generator is a stub (no LLM
call), the DB is read-only, retrieval outputs are memoised so every variant sees EXACTLY the same retrieved passages. The real pipeline
runs end to end up to the generator call, including the 4 096-token window loop (room_for_history) and render_context.
  V0  B0 control (production select_evidence)
  V1  same, but a passage that exceeds the remaining budget is SKIPPED instead of ending the loop
  V2  up to 2 chunks per document chosen by similarity (B0 keeps the first 2 in arrival order), original loop
  V3  V2 + V1
  V2L literal "2 chunks per document" (arrival order) = what B0 already does (CHUNKS_PER_DOCUMENT = 2): sanity check, must equal V0
    cd apps/backend && .venv/Scripts/python.exe ../../docs/evidence/rag/validation-independante/auto-ind/analyse-refus/exp_context.py
"""
import asyncio
import collections
import json
import re
import statistics
import sys
import unicodedata
from dataclasses import replace
from pathlib import Path

H = Path(__file__).resolve().parent
AI = H.parent
sys.path.insert(0, str(H.parents[5] / "apps" / "backend"))
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.indexing_worker import embedder  # noqa: E402
from app.schemas.chat import ChatTurn  # noqa: E402
from app.services import answering as A  # noqa: E402
from scripts.rag_eval.multilingual import slug  # noqa: E402

ascii_ = lambda s: unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()  # noqa: E731
norm = lambda s: re.sub(r"[^a-z0-9]+", "", ascii_(s))  # noqa: E731
EVENTS = collections.Counter()


def _loop(usable, grouped, skip):
    chosen, used = [], 0
    for p in grouped(usable):
        if len(chosen) == A.MAX_PASSAGES:
            break
        if used + len(p.content) > A.MAX_CONTEXT_CHARS:
            EVENTS["oversize"] += 1
            if skip:
                continue
            break
        chosen.append(p)
        used += len(p.content)
    return chosen


def usable_of(passages):
    return [p for p in passages if not (p.similarity is not None and p.similarity < A.MIN_SIMILARITY) and not A.is_injection(p.content)]


def group(order):
    def g(passages):
        by, firsts = collections.defaultdict(list), []
        for p in passages:
            if p.document_id not in by:
                firsts.append(p.document_id)
            by[p.document_id].append(p)
        out = []
        for d in firsts:
            cs = by[d]
            if order == "similarity":
                cs = sorted(cs, key=lambda c: -(c.similarity if c.similarity is not None else -1))  # stable
            top = cs[: A.CHUNKS_PER_DOCUMENT]
            out.append(replace(top[0], content="\n".join(c.content for c in top)))
        return out
    return g


ORIG = A.select_evidence
VARIANTS = {
    "V0": ORIG,
    "V1": lambda ps: _loop(usable_of(ps), A.one_per_document, True),
    "V2": lambda ps: _loop(usable_of(ps), group("similarity"), False),
    "V3": lambda ps: _loop(usable_of(ps), group("similarity"), True),
    "V2L": lambda ps: _loop(usable_of(ps), group("arrival"), False),
}

items = []
for d in "AB":
    for x in (AI / f"AUTO-IND-{d}.jsonl").open(encoding="utf-8"):
        r = json.loads(x)
        items.append(r)
causes = json.loads((H / "causes-refus.json").read_text("utf-8"))
S = get_settings()
u = make_url(S.database_url)
eng = create_engine(u.set(database=f"{u.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
emb = embedder(S)
CACHE, REC = {}, {}
o_ret = A._retrieve


def retrieve(session, embed, question, history, intent="other", codes=()):
    k = (question, tuple(t.content for t in history), intent, tuple(codes))
    if k not in CACHE:
        CACHE[k] = o_ret(session, embed, question, history, intent, codes)
    return CACHE[k]


o_render = A.render_context


def render(passages):
    REC["last"] = list(passages)
    return o_render(passages)


async def stub(settings, question, history, summary, context):
    REC["room"] = A.room_for_history(settings, question, summary, context)
    REC["context_chars"] = len(context)
    REC["reached"] = True
    return ""


A._retrieve, A.render_context, A.reply = retrieve, render, stub
sel_log = {}


def run(item, name):
    REC.clear()
    sel_log.clear()

    def sel(ps):
        out = VARIANTS[name](ps)
        sel_log["n"] = len(out)
        return out

    A.select_evidence = sel
    hist = [ChatTurn(**t) for t in item.get("history") or []]
    with Session(eng) as se:
        asyncio.run(A.answer(se, S, emb, item["question"], hist))
    final = REC.get("last", []) if REC.get("reached") else []
    return dict(docs=[slug(p.source_url) for p in final], chars=sum(len(p.content) for p in final), room=REC.get("room"), ctx_chars=REC.get("context_chars"),
                popped=(sel_log.get("n", 0) - len(final)) if REC.get("reached") else 0, text=" ".join(ascii_(p.content) for p in final), reached=bool(REC.get("reached")))


res = []
for it in items:
    row = dict(id=it["id"], type=it["type"], lang=it["lang"], per={})
    for name in VARIANTS:
        row["per"][name] = run(it, name)
    res.append(row)
    print(it["id"], flush=True)
A.select_evidence = ORIG
byid = {it["id"]: it for it in items}


def span_in(it, r):
    return norm(it["evidence"]) in norm(r["text"]) if it["type"] == "answerable" else None


def gold_in(it, r):
    return any(g in r["docs"] for g in it["expected_slugs"]) if it["type"] == "answerable" else None


out = []
for row in res:
    it = byid[row["id"]]
    c = {n: dict(span=span_in(it, r), gold=gold_in(it, r), docs=r["docs"], chars=r["chars"], room=r["room"], popped=r["popped"], reached=r["reached"]) for n, r in row["per"].items()}
    if it["type"] == "unanswerable":
        for n, r in row["per"].items():
            c[n]["facet_in_ctx"] = bool(re.search(it["facet_absence_pattern"], r["text"], re.I))
    if it["type"] == "wrong_institution":
        pp = slug(it["programme_page"])
        for n in row["per"]:
            c[n]["prog_page_in"] = pp in c[n]["docs"]
    out.append(dict(id=row["id"], type=it["type"], lang=it["lang"], per=c))
(H / "exp-context-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), "utf-8")

grp = {"C3c": [i for i, v in causes.items() if v.startswith("C3c")], "C4": [i for i, v in causes.items() if v.startswith("C4")]}
ans = [r for r in out if r["type"] == "answerable"]
grp["autres refusées (C0,C1,C3a,C5,C6)"] = [i for i in causes if i not in grp["C3c"] + grp["C4"]]
grp["toutes avec réponse (320)"] = [r["id"] for r in ans]
O = {r["id"]: r for r in out}
V = list(VARIANTS)
print("\nÉQUIVALENCE V2L = V0 (CHUNKS_PER_DOCUMENT déjà à 2) sur", len(out), "questions :", sum(r["per"]["V2L"]["docs"] == r["per"]["V0"]["docs"] and r["per"]["V2L"]["chars"] == r["per"]["V0"]["chars"] for r in out))
print("\nphrase-preuve dans le contexte final (réussites)")
print(f"{'groupe':42s} n   " + "  ".join(f"{v:>4s}" for v in V) + " | page attendue :" + " ".join(f"{v:>4s}" for v in V))
for g, ids in grp.items():
    print(f"{g:42s} {len(ids):3d} " + "  ".join(f"{sum(O[i]['per'][v]['span'] for i in ids):4d}" for v in V) + " |                 " + " ".join(f"{sum(O[i]['per'][v]['gold'] for i in ids):4d}" for v in V))
print("\nrégressions parmi les 320 (phrase-preuve présente en V0, perdue ailleurs) / gains :")
for v in V[1:]:
    print(f"  {v}: pertes {sum(O[i]['per']['V0']['span'] and not O[i]['per'][v]['span'] for i in grp['toutes avec réponse (320)'])}  gains {sum((not O[i]['per']['V0']['span']) and O[i]['per'][v]['span'] for i in grp['toutes avec réponse (320)'])}")
print("\ncontexte (réponses attendues, questions où la recherche a lieu) : chars moyens / tokens restants min / truncatures (passages retirés par la fenêtre 4096) / documents moyens")
for v in V:
    rs = [O[r["id"]]["per"][v] for r in ans if O[r["id"]]["per"][v]["reached"]]
    print(f"  {v:3s} n={len(rs)} chars {statistics.mean(x['chars'] for x in rs):6.0f} | room min {min(x['room'] for x in rs):5d} moy {statistics.mean(x['room'] for x in rs):6.0f} | fenêtre tronquée sur {sum(x['popped'] > 0 for x in rs)} | docs {statistics.mean(len(x['docs']) for x in rs):.2f}")
print("\nTÉMOINS NÉGATIFS (120 : 80 sans réponse + 40 mauvais établissement)")
neg = [r for r in out if r["type"] != "answerable"]
for v in V[1:]:
    ch = [r for r in neg if r["per"][v]["docs"] != r["per"]["V0"]["docs"] and r["per"][v]["reached"]]
    added = [len(set(r["per"][v]["docs"]) - set(r["per"]["V0"]["docs"])) for r in neg]
    print(f"  {v}: contextes modifiés {len(ch)}/{len(neg)} | documents ajoutés au total {sum(added)} | facette absente du corpus présente dans le contexte {sum(r['per'][v].get('facet_in_ctx', False) for r in neg)} | page du programme (vrai établissement) dans le contexte : V0 {sum(r['per']['V0'].get('prog_page_in', False) for r in neg)} -> {sum(r['per'][v].get('prog_page_in', False) for r in neg)} | chars moyens {statistics.mean(r['per'][v]['chars'] for r in neg):.0f} (V0 {statistics.mean(r['per']['V0']['chars'] for r in neg):.0f})")
print("\nplafond (n'importe quelle sélection) : phrase-preuve présente parmi les passages après preferred() — C3c 7/13, C4 4/10 (rejeu précédent)")
print("événements de dépassement de budget par variante (tous appels) :", dict(EVENTS))
print("EXP-DONE")
