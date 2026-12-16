"""READ-ONLY follow-up of diag_c4.py : (1) which clause of relevant() drops the evidence fragment of A110 ; (2) retrieval-only hypothesis
'adjacent fragments (position +-1) of retrieved fragments' ; (3) selection hypothesis CHUNKS_PER_DOCUMENT 3 / 4 with the real 4 096-token loop.
No generation (stub), DB read-only, production unchanged (patched only inside this process)."""
import asyncio
import collections
import json
import re
import statistics
import sys
import unicodedata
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
from app.services import knowledge  # noqa: E402

norm = lambda s: re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode())  # noqa: E731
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
CACHE, REC = {}, {}
o_ret, o_render = A._retrieve, A.render_context


def retrieve(session, embed, question, history, intent="other", codes=()):
    k = (question, tuple(t.content for t in history), intent, tuple(codes))
    if k not in CACHE:
        CACHE[k] = o_ret(session, embed, question, history, intent, codes)
    return CACHE[k]


def render(ps):
    REC["last"] = list(ps)
    REC["rel_in"] = REC.get("rel_in")
    return o_render(ps)


o_rel = A.relevant


def relevant(passages, intent, question, subject=None):
    REC["rel_args"] = (list(passages), intent, question, subject)
    return o_rel(passages, intent, question, subject)


async def stub(settings, question, history, summary, context):
    REC["room"] = A.room_for_history(settings, question, summary, context)
    REC["reached"] = True
    return ""


A._retrieve, A.render_context, A.reply, A.relevant = retrieve, render, stub, relevant


def run(qid):
    REC.clear()
    it = items[qid]
    with Session(eng) as se:
        asyncio.run(A.answer(se, S, emb, it["question"], [ChatTurn(**t) for t in it.get("history") or []]))
    return dict(rec=dict(REC))


# (1) A110: which clause of relevant() drops the evidence fragment ?
r = run("A110")
passages, intent, question, subject = r["rec"]["rel_args"]
span = norm(items["A110"]["evidence"])
p = next(x for x in passages if span in norm(x.content))
print("A110 fragment portant la phrase-preuve : section", repr(p.section_title), "| page", (p.source_url or "").split(".tn/")[-1])
print("  intent", intent, "| sujet", subject, "| question internationale :", A.wants_international(question), "| URL de page 'étranger' :", bool(A._ABROAD_PAGE.search((p.source_url or "").split(".tn/")[-1])),
      "| autre programme :", bool(subject and knowledge.is_programme_title(p.document_title) and not knowledge.in_field(p.document_title, subject)),
      "| _CAREER_TEXT (intent programmes) :", bool(intent == "programmes" and A._CAREER_TEXT.search(f"{p.section_title or ''} {p.content}")))
print("  extrait de la phrase-preuve :", items["A110"]["evidence"][:140])

# (2) adjacent fragments, retrieval-only
SQL_NEI = text("select f.id, f.position, f.content from document_fragments f where f.is_current and f.document_id = :d and f.position between :lo and :hi")
cov_base = cov_nei = 0
added = []
c4_cov = {}
with eng.connect() as c:
    for qid in ans:
        run_ = CACHE  # retrieval already cached after first answer(); trigger it
        it = items[qid]
        r = run(qid)
        key = next((k for k in CACHE if k[0] == it["question"] or k[0].startswith(it["question"])), None)
        raw = CACHE.get(key) if key else None
        if not raw:
            continue
        got = {(p.document_id, None): p for p in raw}
        in_raw = any(span_ := norm(it["evidence"]) in norm(p.content) for p in raw)
        extra = []
        seen = {p.fragment_id for p in raw}
        for p in raw:
            if p.fragment_id is None or p.document_id is None:
                continue
            pos = c.execute(text("select position from document_fragments where id=:i"), {"i": p.fragment_id}).scalar()
            for f in c.execute(SQL_NEI, {"d": p.document_id, "lo": pos - 1, "hi": pos + 1}):
                if f.id not in seen:
                    seen.add(f.id)
                    extra.append(f.content)
        in_nei = in_raw or any(norm(it["evidence"]) in norm(t) for t in extra)
        cov_base += in_raw
        cov_nei += in_nei
        added.append(sum(len(t) for t in extra))
        if qid in c4:
            c4_cov[qid] = (in_raw, in_nei)
print("\n(2) FRAGMENTS ADJACENTS (position ±1 des fragments récupérés), récupération seule, 259 questions avec recherche")
print("  phrase-preuve présente : B0", cov_base, "-> +adjacents", cov_nei, "| caractères ajoutés en moyenne", round(statistics.mean(added)), "(à comparer au budget de contexte de 6000)")
print("  C4 (récupérée brute, avec adjacents) :", c4_cov)

# (3) CHUNKS_PER_DOCUMENT 3 / 4 with the real window loop
def final_state(qid):
    r = run(qid)["rec"]
    fin = r.get("last", []) if r.get("reached") else []
    return dict(span=norm(items[qid]["evidence"]) in norm(" ".join(p.content for p in fin)) if items[qid]["type"] == "answerable" else None,
                docs=[p.document_id for p in fin], chars=sum(len(p.content) for p in fin), room=r.get("room"), reached=bool(r.get("reached")))


res = {}
for n in (2, 3, 4):
    A.CHUNKS_PER_DOCUMENT = n
    res[n] = {q: final_state(q) for q in ans + neg}
A.CHUNKS_PER_DOCUMENT = 2
print("\n(3) CHUNKS_PER_DOCUMENT 2 (B0) / 3 / 4 — phrase-preuve dans le contexte final, fenêtre 4 096 tokens appliquée")
for n in (2, 3, 4):
    rs = res[n]
    gain = sum(rs[q]["span"] and not res[2][q]["span"] for q in ans)
    loss = sum(res[2][q]["span"] and not rs[q]["span"] for q in ans)
    rr = [rs[q] for q in ans if rs[q]["reached"]]
    print(f"  {n}: C4 {sum(rs[q]['span'] for q in c4)}/10 | 320: {sum(rs[q]['span'] for q in ans)} (gains {gain}, pertes {loss}) | chars moy {statistics.mean(x['chars'] for x in rr):.0f} | tokens restants moy {statistics.mean(x['room'] for x in rr):.0f} min {min(x['room'] for x in rr)} | docs moy {statistics.mean(len(x['docs']) for x in rr):.2f} | négatifs : contextes modifiés {sum(rs[q]['docs'] != res[2][q]['docs'] or rs[q]['chars'] != res[2][q]['chars'] for q in neg)}/{len(neg)}")
print("  C4 récupérés avec 3 :", [q for q in c4 if res[3][q]["span"]], "| avec 4 :", [q for q in c4 if res[4][q]["span"]])
print("DIAG2-DONE")
