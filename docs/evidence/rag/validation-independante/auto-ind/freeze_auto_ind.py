"""Freeze AUTO-IND (draws A, B, snapshot, expected evidence, sensitivity list, evaluation config). No benchmark, no Git.
    python freeze_auto_ind.py          # verify SHA256-DATASET.txt + validation, then write FIGE-AUTO-IND.json (refuses to overwrite)
    python freeze_auto_ind.py --check  # recompute and compare; exit 1 on any difference
Hashes cover working-tree bytes. Expected evidence (evidence, expected_urls) lives inside AUTO-IND-A/B.jsonl."""
import datetime
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VI = HERE.parent
CMP = HERE.parents[1] / "comparison"
VERSION = "AUTO-IND-v1"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
CORE = ["AUTO-IND-A.jsonl", "AUTO-IND-B.jsonl", "pages.jsonl", "SNAPSHOT-SHA256.txt", "SENSIBILITE-exclusion-faits-equivalents.json",
        "LIMITES-METHODOLOGIQUES.md", "MANIFESTE-GENERATION.json", "SHA256-DATASET.txt", "VALIDATION-AUTO-IND.json", "quarantaine-B.jsonl",
        "audit-croise-A-B.json", "A-FROZEN.sha256", "AUTO-IND-D.jsonl"]
EVAL = [f"{CMP.name}/{n}" for n in ("hierarchy_bench.py", "report.py", "CRITERES-COMPARAISON.md", "RESOLVEUR-V2.md", "questions_hierarchy_dev.json")]


def current() -> dict:
    snap = {p.name: sha(p) for p in sorted((HERE / "snapshots").glob("*.html"))}
    return {"dataset": {n: sha(HERE / n) for n in CORE}, "snapshot_html": snap,
            "evaluation_config": {n: sha(CMP.parent / n) for n in EVAL},
            "FIGE-V2.json": sha(VI / "FIGE-V2.json")}


def counts() -> dict:
    out = {}
    for d in "ABD":
        rows = [json.loads(x) for x in (HERE / f"AUTO-IND-{d}.jsonl").open(encoding="utf-8")]
        out[d] = {"total": len(rows), "par_type": {t: sum(r["type"] == t for r in rows) for t in ("answerable", "unanswerable", "wrong_institution")}}
    return out


if __name__ == "__main__":
    out = HERE / "FIGE-AUTO-IND.json"
    if "--check" in sys.argv:
        old = json.loads(out.read_text("utf-8"))
        now = current()
        bad = [f"{k}/{n}" for k in ("dataset", "snapshot_html", "evaluation_config") for n, h in now[k].items() if old["hachages"][k].get(n) != h]
        bad += [] if old["hachages"]["FIGE-V2.json"] == now["FIGE-V2.json"] else ["FIGE-V2.json"]
        print("GEL INTACT" if not bad else f"GEL ROMPU : {bad}")
        sys.exit(1 if bad else 0)
    if out.exists():
        sys.exit("FIGE-AUTO-IND.json existe déjà : refus d'écraser.")
    listed = dict(l.split("  ", 1)[::-1] for l in (HERE / "SHA256-DATASET.txt").read_text("utf-8").splitlines() if l.strip())
    wrong = [n for n, h in listed.items() if not (HERE / n).is_file() or sha(HERE / n) != h]
    if wrong or len(listed) != 30:
        sys.exit(f"SHA256-DATASET.txt : {len(listed)} entrées, écarts {wrong}")
    val = json.loads((HERE / "VALIDATION-AUTO-IND.json").read_text("utf-8"))
    c = counts()
    assert c["A"]["total"] == 220 and c["B"]["total"] == 220 and c["D"]["total"] == 13, c
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    data = {"version": VERSION, "gele_le": now, "etat": "gelé avant tout benchmark ; origine des questions = IA (non humaine)",
            "comptes": c, "diagnostic_D": "13/20 — séparé, hors jeu principal, quota non relâché",
            "limite_documentee": "29 questions de B à faits équivalents à A (SENSIBILITE-exclusion-faits-equivalents.json) : conservées, pas une règle de rejet",
            "seuils_evaluation": "inchangés : voir CRITERES-COMPARAISON.md (hachage ci-dessous) et FIGE-V2.json",
            "verification_sha256_dataset": f"{len(listed)}/30 entrées conformes", "hachages": current()}
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    print("GELÉ", VERSION, now, "| 30/30 hachages conformes |", c)
