"""Freeze the H+S resolver v2 evaluation setup and verify it later. No benchmark is run, no Git is used.

    python freeze_v2.py            # write FIGE-V2.json + FIGE-V2.sha256 (refuses to overwrite an existing freeze)
    python freeze_v2.py --check    # recompute and compare; exit 1 on any difference
Hashes cover the working-tree bytes (the project has uncommitted files), so they are valid without a commit.
"""
import hashlib
import json
import platform
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CMP = "docs/evidence/rag/comparison"
FILES = [
    f"{CMP}/hierarchy_bench.py", f"{CMP}/report.py", f"{CMP}/analysis_v2.py", f"{CMP}/run_v2.sh", f"{CMP}/run_all.sh",
    f"{CMP}/RESOLVEUR-V2.md", f"{CMP}/CRITERES-COMPARAISON.md", f"{CMP}/mapping-final.csv",
    f"{CMP}/questions_hierarchy_dev.json", f"{CMP}/RESULTS.md", f"{CMP}/summary.json",
    "docs/evidence/rag/mapping/mapping-nodes.csv", "docs/evidence/rag/mapping/build_mapping.py",
    "apps/backend/app/services/retrieval.py", "apps/backend/app/services/answering.py",
    "apps/backend/app/services/intent.py", "apps/backend/app/services/knowledge.py",
    "apps/backend/app/core/config.py", "apps/backend/uv.lock",
    "apps/backend/scripts/rag_eval/questions_dev_official.json", "apps/backend/scripts/rag_eval/multilingual.py",
    "apps/backend/scripts/rag_eval/retrieval_metrics.py",
] + [f"{CMP}/results/{n}.json" for n in ("B0-r1", "B0-r2", "H", "HSA", "HSB", "A", "HSA-probable", "HSA-v2", "HSB-v2", "HSA-probable-v2")]
SECRET = ("password", "secret", "key", "token", "url", "dsn", "credential")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def config() -> dict:
    sys.path.insert(0, str(ROOT / "apps" / "backend"))
    from app.core.config import get_settings

    s = get_settings()
    cfg = {k: v for k, v in s.model_dump().items() if not any(w in k.lower() for w in SECRET)}
    models = {}
    try:  # Ollama model digests, read-only endpoint
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r:
            models = {m["name"]: m.get("digest", "")[:16] for m in json.load(r).get("models", [])}
    except Exception as e:  # noqa: BLE001
        models = {"indisponible": str(e)[:80]}
    return {"settings_non_secrets": cfg, "ollama_models": models, "python": platform.python_version(), "os": platform.platform(),
            "bench": {"resolver": "v2", "arms": ["HSA", "HSB", "HSA --statuses confirme,probable"], "bootstrap": "4000 tirages, graine 42",
                      "relecture_echantillon": "15 + 15, graine 42"}}


def current() -> dict:
    return {"files": {f: (sha(ROOT / f) if (ROOT / f).is_file() else "ABSENT") for f in FILES}}


if __name__ == "__main__":
    out = HERE / "FIGE-V2.json"
    if "--check" in sys.argv:
        old = json.loads(out.read_text("utf-8"))["files"]
        now = current()["files"]
        bad = [f for f in old if old[f] != now.get(f)]
        print("GEL INTACT" if not bad else "GEL ROMPU : " + ", ".join(bad))
        sys.exit(1 if bad else 0)
    if out.exists():
        sys.exit("FIGE-V2.json existe déjà : gel non écrasé (le supprimer explicitement pour refaire un gel).")
    data = current() | config()
    absent = [f for f, h in data["files"].items() if h == "ABSENT"]
    if absent:
        sys.exit(f"fichiers absents : {absent}")
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (HERE / "FIGE-V2.sha256").write_text("".join(f"{h}  {f}\n" for f, h in data["files"].items()), encoding="utf-8")
    print(f"gel écrit : {len(data['files'])} fichiers")
