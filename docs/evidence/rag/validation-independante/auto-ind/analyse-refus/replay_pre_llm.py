"""Read-only diagnostic replay of the DETERMINISTIC pre-LLM stages of production answering.answer() for the 320 answerable AUTO-IND
questions. The generator call (answering.reply) is replaced by a stub: NO text generation, NO benchmark, nothing written to the DB.
Production functions are unchanged; wrappers only RECORD the output of relevant() / preferred() / select_evidence().
Why: saved benchmark traces only keep the raw retrieval ranking; they cannot show whether the expected page survived the filters.
    cd apps/backend && .venv/Scripts/python.exe ../../docs/evidence/rag/validation-independante/auto-ind/analyse-refus/replay_pre_llm.py
"""
import asyncio
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parents[4] / "apps" / "backend"))
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.indexing_worker import embedder  # noqa: E402
from app.schemas.chat import ChatTurn  # noqa: E402
from app.services import answering  # noqa: E402
from scripts.rag_eval.multilingual import slug  # noqa: E402

norm = lambda s: re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode())  # noqa: E731
items = {}
for d in "AB":
    for x in (HERE / f"AUTO-IND-{d}.jsonl").open(encoding="utf-8"):
        r = json.loads(x)
        if r["type"] == "answerable":
            items[r["id"]] = r
S = get_settings()
u = make_url(S.database_url)
eng = create_engine(u.set(database=f"{u.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
REC: dict = {}
o_ret, o_rel, o_pref, o_sel, o_reply = answering._retrieve, answering.relevant, answering.preferred, answering.select_evidence, answering.reply


def sl(ps):
    return [slug(p.source_url) for p in ps]


def retrieve(*a, **k):
    out = o_ret(*a, **k)
    REC["raw"] = out
    return out


def relevant(passages, intent, question, subject=None):
    out = o_rel(passages, intent, question, subject)
    REC.update(rel=out, intent=intent, subject=subject, asked=question)
    return out


def preferred(passages, subject, level):
    out = o_pref(passages, subject, level)
    REC["pref"] = out
    return out


def select_evidence(passages):
    out = o_sel(passages)
    REC["evid"] = out
    return out


async def no_llm(*a, **k):
    REC["llm_called"] = True
    return ""


answering._retrieve, answering.relevant, answering.preferred, answering.select_evidence, answering.reply = retrieve, relevant, preferred, select_evidence, no_llm
emb = embedder(S)
out = []
for qid, it in items.items():
    REC.clear()
    hist = [ChatTurn(**t) for t in it.get("history") or []]
    with Session(eng) as se:
        res = asyncio.run(answering.answer(se, S, emb, it["question"], hist))
    gold = set(it["expected_slugs"])
    span = norm(it["evidence"])
    stage = {}
    for k in ("raw", "rel", "pref", "evid"):
        ps = REC.get(k)
        stage[k] = None if ps is None else dict(n=len(ps), gold_in=any(g in set(sl(ps)) for g in gold), span_in=any(span in norm(p.content) for p in ps),
                                                 gold_sims=[round(p.similarity, 3) if p.similarity is not None else None for p in ps if slug(p.source_url) in gold],
                                                 top_sim=max([p.similarity or 0 for p in ps], default=None))
    out.append(dict(id=qid, lang=it["lang"], intent=REC.get("intent"), subject=REC.get("subject"), retrieval_ran="raw" in REC, llm_stage_reached=bool(REC.get("llm_called")),
                    replay_status_stub=res.status, replay_guard=res.guard, stage=stage))
    print(qid, REC.get("intent"), "raw" in REC, REC.get("llm_called", False), flush=True)
(HERE / "analyse-refus" / "replay-pre-llm.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), "utf-8")
print("REPLAY-DONE", len(out))
