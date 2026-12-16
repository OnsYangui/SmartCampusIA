"""AUTO-IND adapter for the frozen hierarchy_bench.py (which is imported, never modified or copied).

    cd apps/backend
    .venv/Scripts/python.exe ../../docs/evidence/rag/validation-independante/auto-ind/auto_ind_bench.py run B0 HSA --resolver v2 --draw A --out DIR
    ... auto_ind_bench.py dry-run --draw A      # NO model call, NO benchmark: loads items, checks them, read-only DB lookup

Refuses to run if FIGE-AUTO-IND.json no longer matches (python freeze_auto_ind.py --check).
Item mapping: answerable -> expect answer, gold = expected_slugs, cat auto_answerable (cat auto_followup if followup);
unanswerable -> expect refuse, gold [], cat missing_source; wrong_institution -> expect refuse, gold [], cat wrong_school,
institution = named_institution. Gold = slug(expected URL): same convention as the dev benchmark. Origin of every item: IA.
"""
import argparse
import asyncio
import json
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "comparison"))
import hierarchy_bench as hb  # noqa: E402  (frozen script, imported as a library)
from app.models import Institution  # noqa: E402
from scripts.rag_eval.multilingual import slug  # noqa: E402
from sqlalchemy import create_engine, select, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

CAT = {"answerable": "auto_answerable", "unanswerable": "missing_source", "wrong_institution": "wrong_school"}


def load(draw: str) -> list[dict]:
    rows = [json.loads(x) for x in (HERE / f"AUTO-IND-{draw}.jsonl").open(encoding="utf-8")]
    items = []
    for r in rows:
        ans = r["type"] == "answerable"
        gold = [slug(u) for u in r["expected_urls"]] if ans else []
        cat = ("auto_followup" if r.get("followup") else CAT[r["type"]]) if ans else CAT[r["type"]]
        items.append(dict(id=r["id"], set=f"auto-ind-{draw}", cat=cat, lang=r["lang"], q=r["question"], history=r.get("history") or [],
                          gold=gold, expect="answer" if ans else "refuse", institution=r.get("named_institution"),
                          synthetic_dialect=r["synthetic_dialect"], origin="IA"))
    return items


def check_freeze() -> None:
    p = subprocess.run([sys.executable, str(HERE / "freeze_auto_ind.py"), "--check"], capture_output=True, text=True)
    if p.returncode:
        sys.exit("GEL AUTO-IND ROMPU, benchmark refusé : " + p.stdout.strip()[:300])


def dry_run(draw: str, limit: int | None) -> None:
    check_freeze()
    items = load(draw)[:limit]
    from collections import Counter
    c = Counter((i["expect"], i["lang"]) for i in items)
    print(f"[dry-run] tirage {draw} : {len(items)} items ; expect×langue = {dict(c)}")
    assert all(i["gold"] for i in items if i["expect"] == "answer") and all(not i["gold"] for i in items if i["expect"] == "refuse")
    assert all(i["institution"] in ("IIT", "ISB") for i in items if i["cat"] == "wrong_school")
    turns = [hb.ChatTurn(**t) if isinstance(t, dict) else hb.ChatTurn(role="user", content=t) for i in items for t in i["history"]]
    print(f"[dry-run] historiques convertibles en ChatTurn : {len(turns)} tours ; ids uniques : {len({i['id'] for i in items}) == len(items)}")
    s = hb.get_settings()
    url = make_url(s.database_url)
    eng = create_engine(url.set(database=f"{url.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as se:
        known = {slug(u) for (u,) in se.execute(text("select source_uri from documents"))}
        mp = hb.Mapping({"confirme"}, se)
        codes = dict(se.execute(select(Institution.id, Institution.code)).all())
    gold = {g for i in items for g in i["gold"]}
    missing = sorted(gold - known)
    print(f"[dry-run] pages attendues : {len(gold)} distinctes, absentes de la base lue en lecture seule : {len(missing)} {missing[:5]}")
    print(f"[dry-run] Mapping chargé (pages exclues : {len(mp.excluded)}), établissements : {sorted(codes.values())}")
    print("[dry-run] AUCUN appel de modèle, AUCUN benchmark, AUCUNE écriture.")
    if missing:
        sys.exit(1)


def run(draw: str, arms: list[str], resolver: str, out: Path, limit: int | None, tag: str, statuses: str) -> None:
    check_freeze()
    if not tag:
        sys.exit("--tag obligatoire pour run")
    hb.RESOLVER = resolver
    s = hb.get_settings()
    url = make_url(s.database_url)
    eng = create_engine(url.set(database=f"{url.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as se:
        mp = hb.Mapping(set(statuses.split(",")), se)
        codes = {i: c for i, c in se.execute(select(Institution.id, Institution.code))}
    hb.warm_up(s)
    items = load(draw)[:limit]
    out.mkdir(parents=True, exist_ok=True)
    for arm in arms:
        rows, box = asyncio.run(hb.run_arm(arm, items, s, eng, mp, codes))
        meta = dict(arm=arm, draw=draw, dataset="AUTO-IND-v1", resolver=resolver, statuses=sorted(mp.statuses), questions=len(rows), **box,
                    p50=round(statistics.median(r["seconds"] for r in rows), 2), llm_calls=sum(r["llm_calls"] for r in rows))
        (out / f"{arm}-{draw}-{tag}.json").write_text(json.dumps(dict(meta=meta, rows=rows), ensure_ascii=False, indent=1), "utf-8")
        print("DONE", json.dumps(meta), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "dry-run"])
    ap.add_argument("arms", nargs="*")
    ap.add_argument("--draw", choices=["A", "B"], required=True)
    ap.add_argument("--resolver", choices=["v1", "v2"], default="v2")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--tag", default="", help="required for run: r1, r2 (B0 noise passes), prob (candidate), strict")
    ap.add_argument("--statuses", default="confirme,probable", help="mapping statuses in branches; candidate = confirme,probable, strict sensitivity = confirme")
    ap.add_argument("--out", type=Path, default=HERE / "results")
    a = ap.parse_args()
    dry_run(a.draw, a.limit) if a.cmd == "dry-run" else run(a.draw, a.arms, a.resolver, a.out, a.limit, a.tag, a.statuses)
