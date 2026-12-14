"""EXPERIMENT (isolated, deterministic, pre-generation): bounded adjacent-chunk context for B0. Production, DB and frozen files untouched.
Control = production select_evidence (top-16 retrieval, 2 chunks/document, <= 5 documents, 6 000 characters, real 4 096-token window loop).
Variants add the chunks at position -1 / +1 of the chunks B0 already selected, ONLY for the first K documents of B0's context (K = 1 or 2),
ONLY into the budget B0 leaves unused: characters <= 6 000 - B0 chars AND tokens <= (tokens still free in B0's real window - SAFETY).
Order (recorded, deterministic): documents in B0 order; within a document, selected chunks in arrival order, for each chunk position-1 then
position+1; a candidate that does not fit is skipped, the next is tried. Added text is appended to the document's own passage, so numbering,
citations and the number of documents are unchanged. Neighbours skip the similarity threshold but not the injection filter.
PRE-DECLARED GO RULE (before any result): on the 320 answerable questions net span gain >= 8 AND C4 gain >= 3/10 AND 0 span losses AND
0 documents lost vs B0 AND 0 extra window truncations AND context <= 6 000 chars AND, on the 120 negatives, no facet text and no
vrai-établissement programme page newly in context.
    cd apps/backend && .venv/Scripts/python.exe ../../docs/evidence/rag/validation-independante/auto-ind/analyse-refus/exp_adjacent.py"""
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
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.indexing_worker import embedder  # noqa: E402
from app.schemas.chat import ChatTurn  # noqa: E402
from app.services import answering as A  # noqa: E402
from app.services.chat import estimate_tokens  # noqa: E402
from scripts.rag_eval.multilingual import slug  # noqa: E402

SAFETY = 30
ascii_ = lambda s: unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()  # noqa: E731
norm = lambda s: re.sub(r"[^a-z0-9]+", "", ascii_(s))  # noqa: E731
items = {}
for d in "AB":
    for x in (AI / f"AUTO-IND-{d}.jsonl").open(encoding="utf-8"):
        r = json.loads(x)
        items[r["id"]] = r
ans = [i for i, r in items.items() if r["type"] == "answerable"]
neg = [i for i, r in items.items() if r["type"] != "answerable"]
c4 = [i for i, v in json.loads((H / "causes-refus.json").read_text("utf-8")).items() if v.startswith("C4")]
S = get_settings()
u = make_url(S.database_url)
eng = create_engine(u.set(database=f"{u.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
emb = embedder(S)
CACHE, REC, CUR, POS, LOG = {}, {}, {}, {}, {}
con = eng.connect()
o_ret, o_render, ORIG = A._retrieve, A.render_context, A.select_evidence


def retrieve(session, embed, question, history, intent="other", codes=()):
    k = (question, tuple(t.content for t in history), intent, tuple(codes))
    if k not in CACHE:
        CACHE[k] = o_ret(session, embed, question, history, intent, codes)
    return CACHE[k]


def render(ps):
    REC["last"] = list(ps)
    return o_render(ps)


async def stub(settings, question, history, summary, context):
    REC["room"] = A.room_for_history(settings, question, summary, context)
    REC["reached"] = True
    return ""


def position(fid):
    if fid not in POS:
        POS[fid] = con.execute(text("select position from document_fragments where id=:i"), {"i": fid}).scalar()
    return POS[fid]


def neighbour(doc, pos):
    return con.execute(text("select position, content from document_fragments where document_id=:d and position=:p and is_current"), {"d": doc, "p": pos}).first()


def make(K):
    def select(passages):
        ctrl = ORIG(passages)
        REC["sel_n"] = len(ctrl)
        if K == 0 or not ctrl:
            return ctrl
        by = collections.OrderedDict()
        for p in passages:  # arrival order of usable chunks (same filters as select_evidence)
            if (p.similarity is not None and p.similarity < A.MIN_SIMILARITY) or A.is_injection(p.content):
                continue
            by.setdefault(p.document_id, []).append(p)
        chars_left = A.MAX_CONTEXT_CHARS - sum(len(p.content) for p in ctrl)
        tokens_left = (CUR.get("room0") if CUR.get("room0") is not None else -999) - SAFETY
        out, added = list(ctrl), []
        for idx, p in enumerate(ctrl[:K]):
            chunks = by[p.document_id][: A.CHUNKS_PER_DOCUMENT]
            have = {position(c.fragment_id) for c in chunks}
            cands = []
            for c in chunks:
                for q in (position(c.fragment_id) - 1, position(c.fragment_id) + 1):
                    if q >= 0 and q not in have and q not in cands:
                        cands.append(q)
            extra = []
            for q in cands:
                row = neighbour(p.document_id, q)
                if row is None or A.is_injection(row.content):
                    continue
                t = row.content
                if len(t) + 1 > chars_left or estimate_tokens(t) + 2 > tokens_left:
                    continue
                chars_left -= len(t) + 1
                tokens_left -= estimate_tokens(t) + 2
                extra.append(t)
                added.append((idx, q, len(t)))
            if extra:
                out[idx] = replace(p, content=p.content + "\n" + "\n".join(extra))
        REC["added"] = added
        return out
    return select


A._retrieve, A.render_context, A.reply = retrieve, render, stub


def run(qid, K):
    REC.clear()
    A.select_evidence = make(K)
    it = items[qid]
    with Session(eng) as se:
        asyncio.run(A.answer(se, S, emb, it["question"], [ChatTurn(**t) for t in it.get("history") or []]))
    fin = REC.get("last", []) if REC.get("reached") else []
    text_ = " ".join(ascii_(p.content) for p in fin)
    d = dict(docs=[slug(p.source_url) for p in fin], chars=sum(len(p.content) for p in fin), room=REC.get("room"), reached=bool(REC.get("reached")),
             popped=(REC.get("sel_n", 0) - len(fin)) if REC.get("reached") else 0, added=REC.get("added", []), added_chars=sum(a[2] for a in REC.get("added", [])))
    if it["type"] == "answerable":
        d["span"] = norm(it["evidence"]) in norm(text_)
    if it["type"] == "unanswerable":
        d["facet"] = bool(re.search(it["facet_absence_pattern"], text_, re.I))
    if it["type"] == "wrong_institution":
        d["prog"] = slug(it["programme_page"]) in d["docs"]
    return d


R = {k: {} for k in (0, 1, 2)}
for qid in items:
    R[0][qid] = run(qid, 0)
    CUR["room0"] = R[0][qid]["room"]
    for K in (1, 2):
        R[K][qid] = run(qid, K)
    print(qid, flush=True)
A.select_evidence = ORIG
json.dump(R, open(H / "exp-adjacent-results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
N = {0: "B0 (contrôle)", 1: "A1 (top-1 doc)", 2: "A2 (top-2 docs)"}
print("\nRÈGLE GO déclarée à l'avance : gain net >= 8 sur 320 ET C4 >= 3/10 ET 0 perte ET 0 document perdu ET 0 troncature de fenêtre en plus ET <= 6000 car. ET négatifs sans facette ni page du programme nouvelles")
print(f"\n{'':16s} {'C4 /10':>7s} {'320 span':>9s} {'gains':>6s} {'pertes':>7s} {'docs perdus':>12s} {'tronc. fenêtre +':>17s} {'car. max':>9s} {'car. moy':>9s} {'ajouté moy':>11s} {'tokens libres min':>18s}")
for K in (0, 1, 2):
    r = R[K]
    rr = [r[q] for q in ans if r[q]["reached"]]
    lost = sum(len(set(R[0][q]["docs"]) - set(r[q]["docs"])) for q in ans + neg)
    ex = sum(r[q]["popped"] > R[0][q]["popped"] for q in ans + neg)
    print(f"{N[K]:16s} {sum(r[q]['span'] for q in c4):7d} {sum(r[q]['span'] for q in ans):9d} {sum(r[q]['span'] and not R[0][q]['span'] for q in ans):6d} {sum(R[0][q]['span'] and not r[q]['span'] for q in ans):7d} {lost:12d} {ex:17d} {max(x['chars'] for x in rr):9d} {statistics.mean(x['chars'] for x in rr):9.0f} {statistics.mean(x['added_chars'] for x in rr):11.0f} {min(x['room'] for x in rr):18d}")
print("\nTÉMOINS NÉGATIFS (120)")
for K in (1, 2):
    r = R[K]
    ch = [q for q in neg if r[q]["docs"] != R[0][q]["docs"] or r[q]["chars"] != R[0][q]["chars"]]
    print(f"  {N[K]}: contextes modifiés {len(ch)}/120 | caractères ajoutés moy {statistics.mean(r[q]['added_chars'] for q in neg):.0f} | facette absente du corpus dans le contexte {sum(r[q].get('facet', False) for q in neg)} | page du programme (vrai établissement) B0 {sum(R[0][q].get('prog', False) for q in neg)} -> {sum(r[q].get('prog', False) for q in neg)}")
print("\nLES 10 CAS C4 (phrase-preuve dans le contexte final ; positions ajoutées par document d'ordre)")
for q in c4:
    print(f"  {q} [{items[q]['lang']}] B0 {R[0][q]['span']} | A1 {R[1][q]['span']} {[(a[0], a[1]) for a in R[1][q]['added']]} | A2 {R[2][q]['span']} {[(a[0], a[1]) for a in R[2][q]['added']]} | tokens libres B0 {R[0][q]['room']}")
print("\nGAINS HORS C4 (A2) :", [q for q in ans if R[2][q]["span"] and not R[0][q]["span"] and q not in c4])
print("EXP-DONE")
