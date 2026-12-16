"""READ-ONLY diagnosis of the 10 C4 cases (evidence-bearing chunk not in B0's context) + retrieval-only hypotheses (no generation).
Production code and DB untouched: the SAME production SQL (retrieval.search) is re-run with other parameters inside this process only.
    cd apps/backend && .venv/Scripts/python.exe ../../docs/evidence/rag/validation-independante/auto-ind/analyse-refus/diag_c4.py"""
import asyncio
import json
import re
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
from app.services import retrieval as R  # noqa: E402

norm = lambda s: re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode())  # noqa: E731
items = {}
for d in "AB":
    for x in (AI / f"AUTO-IND-{d}.jsonl").open(encoding="utf-8"):
        r = json.loads(x)
        if r["type"] == "answerable":
            items[r["id"]] = r
causes = json.loads((H / "causes-refus.json").read_text("utf-8"))
c4 = [i for i, v in causes.items() if v.startswith("C4")]
S = get_settings()
u = make_url(S.database_url)
eng = create_engine(u.set(database=f"{u.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
emb = embedder(S)
print("PARAMÈTRES RÉELS : chunk_max_chars =", S.chunk_max_chars, "(caractères) | chunk_overlap_chars =", S.chunk_overlap_chars, "(caractères) | embedding =", S.embedding_model,
      "| SEARCH_LIMIT*2 =", A.SEARCH_LIMIT * 2, "fragments | candidats HNSW/mot-clé = 40 | RRF_K =", R.RRF_K, "| KEYWORD_WEIGHT =", R.KEYWORD_WEIGHT, "| MIN_SIMILARITY =", A.MIN_SIMILARITY, "| CHUNKS_PER_DOCUMENT =", A.CHUNKS_PER_DOCUMENT)
CALLS, RAW = [], {}
o_search, o_ret = R.search, A._retrieve


def spy(session, query, emb_, *, institution_id=None, program_id=None, limit=5, candidates=40):
    CALLS.append(dict(query=query, emb=emb_, inst=institution_id, prog=program_id, limit=limit, cand=candidates))
    return o_search(session, query, emb_, institution_id=institution_id, program_id=program_id, limit=limit, candidates=candidates)


def ret(*a, **k):
    out = o_ret(*a, **k)
    RAW["raw"] = out
    return out


async def stub(*a, **k):
    return ""


A.search, A._retrieve, A.reply = spy, ret, stub
captured = {}
for qid, it in items.items():
    CALLS.clear()
    RAW.clear()
    with Session(eng) as se:
        asyncio.run(A.answer(se, S, emb, it["question"], [ChatTurn(**t) for t in it.get("history") or []]))
    main = next((c for c in CALLS if c["limit"] == A.SEARCH_LIMIT * 2), None)
    captured[qid] = dict(call=main, raw=list(RAW.get("raw", [])), n_calls=len(CALLS))
A.search, A._retrieve = o_search, o_ret
print("questions avec appel de recherche principal (limite 16) :", sum(c["call"] is not None for c in captured.values()), "/", len(captured))

FRAGS = text("""select f.id, f.position, f.page_number, f.section_title, f.content, f.is_current, d.status, d.published_version is not null as pub,
  1 - (f.embedding <=> CAST(:v AS vector)) as sim from document_fragments f join documents d on d.id=f.document_id
  where d.source_uri in (:a,:b) and d.source_type='web_page' order by f.position""")
RANKQ = text("""select id, sim, rk from (select f.id, 1-(f.embedding <=> CAST(:v AS vector)) sim, row_number() over (order by f.embedding <=> CAST(:v AS vector)) rk
  from document_fragments f where f.is_current and f.document_id in (select id from documents where published_version is not null)
  and (CAST(:inst AS uuid) is null or f.institution_id = :inst)) t where id = any(CAST(:ids AS uuid[]))""")
print("\n=== DIAGNOSTIC PAR CAS C4 ===")
verdicts = {}
with eng.connect() as c:
    for qid in c4:
        it, cap = items[qid], captured[qid]
        call = cap["call"]
        v = str(call["emb"])
        span = norm(it["evidence"])
        g = it["expected_slugs"][0]
        url = "https://" + g.replace("__", "/")
        fr = c.execute(FRAGS, {"v": v, "a": url + "/", "b": url}).all()
        cur = [f for f in fr if f.is_current]
        hold = [f for f in cur if span in norm(f.content)]
        pair = [(a.position, b.position) for a, b in zip(cur, cur[1:], strict=False) if span in norm(a.content + b.content) and span not in norm(a.content) and span not in norm(b.content)]
        ids = [str(f.id) for f in cur]
        rk = {str(r.id): (r.sim, r.rk) for r in c.execute(RANKQ, {"v": v, "inst": call["inst"], "ids": ids})}
        retrieved = {p.fragment_id: i for i, p in enumerate(cap["raw"], 1)}
        sims16 = [p.similarity for p in cap["raw"] if p.similarity is not None]
        dochits = [(f.position, round(rk[str(f.id)][0], 3), rk[str(f.id)][1], retrieved.get(f.id)) for f in cur if f.id in retrieved]
        ev = [(f.position, round(rk[str(f.id)][0], 3), rk[str(f.id)][1], retrieved.get(f.id), f.is_current and f.pub and f.status == "active") for f in hold]
        if not hold and not pair:
            cause = "ABSENT de l'index"
        elif not hold:
            cause = f"FRAGMENTÉE sur la frontière des fragments {pair}"
        elif all(e[3] is None for e in ev):
            cause = "PRÉSENTE mais NON RÉCUPÉRÉE (hors des 16 premiers fragments)"
        else:
            cause = "RÉCUPÉRÉE mais écartée au regroupement (hors des 2 fragments gardés pour le document)"
        verdicts[qid] = cause
        print(f"\n{qid} [{it['lang']}] {it['question'][:80]}")
        print(f"  page {g} : {len(cur)} fragments courants ; phrase-preuve ({len(it['evidence'])} car.) dans fragments (position, sim, rang global, rang récupéré, éligible) : {ev}")
        print(f"  fragments de la page récupérés (position, sim, rang global, rang récupéré) : {dochits} | similarité du 16e fragment : {round(min(sims16), 3) if sims16 else None}")
        print(f"  longueur fragments de la page (car.) min/max : {min(len(f.content) for f in cur)}/{max(len(f.content) for f in cur)} | -> {cause}")
import collections  # noqa: E402

print("\nRÉPARTITION C4 :", dict(collections.Counter(verdicts.values())))

print("\n=== HYPOTHÈSES DE RECHERCHE SEULE (même SQL de production, autres paramètres, sans génération) ===")
variants = {"B0 (16, mot-clé 0)": (16, 0.0), "H-A limite 32": (32, 0.0), "H-B mot-clé 0,5": (16, 0.5), "H-C mot-clé 1,0": (16, 1.0)}
out = {n: {} for n in variants}
for name, (lim, kw) in variants.items():
    R.KEYWORD_WEIGHT = kw
    with Session(eng) as se:
        for qid, it in items.items():
            call = captured[qid]["call"]
            if call is None:
                continue
            ps = R.search(se, call["query"], call["emb"], institution_id=call["inst"], program_id=call["prog"], limit=lim, candidates=call["cand"])
            out[name][qid] = (any(span_ok := norm(it["evidence"]) in norm(p.content) for p in ps), any(R is None or p.source_url and A.slug(p.source_url) in set(it["expected_slugs"]) for p in ps) if hasattr(A, "slug") else None)
R.KEYWORD_WEIGHT = 0.0
print(f"{'variante':22s} span récupérée (C4 /10) | span récupérée (320 avec recherche) | pertes vs B0 | gains vs B0")
base = out["B0 (16, mot-clé 0)"]
for n, o in out.items():
    print(f"{n:22s} {sum(o[i][0] for i in c4 if i in o):4d}                    | {sum(v[0] for v in o.values()):4d} / {len(o)}                     | {sum(base[i][0] and not o[i][0] for i in o):3d}          | {sum(o[i][0] and not base[i][0] for i in o):3d}")
print("(le plafond pratique pour passer en contexte reste la sélection : récupération ≠ contexte)")
json.dump(dict(parametres=dict(chunk_max_chars=S.chunk_max_chars, overlap=S.chunk_overlap_chars), verdicts=verdicts), open(H / "diag-c4.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DIAG-DONE")
