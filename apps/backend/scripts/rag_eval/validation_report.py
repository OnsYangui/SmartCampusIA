"""Human validation of the Qwen answers (docs/validation-humaine.md). Run from apps/backend.

python -m scripts.rag_eval.validation_report --prepare   # builds the review sheet once
python -m scripts.rag_eval.validation_report             # scores relecture-*.csv
"""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
FOLDER = HERE / "validation-qwen"
ANSWERS = HERE / "resultats-e2e-2026-12-07"
# Allowed values; the citation and the refusal are judged on their own.
CHOICES = {
    "human_exact": ("oui", "partiel", "non"),
    "human_langue": ("oui", "partiel", "non"),
    "human_invention": ("non", "mineure", "grave"),
    "human_citation": ("oui", "partiel", "non", "sans_objet"),
    "human_abstention": ("ok", "refus_a_tort", "reponse_a_tort"),
}
HUMAN = (*CHOICES, "human_commentaire")
# Frozen before the review (validation-criteria.sha256); a serious invention always rejects.
THRESHOLDS = {"exact": 0.85, "language": 0.80, "citation": 0.90, "decision": 0.90}


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def cell(text: str) -> str:
    """A spreadsheet must show model text, never run it as a formula."""
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


def prepare() -> None:
    target = FOLDER / "relecture.csv"
    if target.exists():
        sys.exit("La feuille existe déjà.")
    cases = {c["case"]: c for c in json.loads((ANSWERS / "contexts.json").read_text("utf-8"))}
    corpus = json.loads(Path("bench/results/corpus/documents.json").read_text("utf-8"))
    urls = {Path(d["pdf"]).stem: d["source_url"] for d in corpus.values()}
    rows = read(ANSWERS / "relecture-humaine-qwen.csv")
    for row in rows:
        cited = row["sources_citees"].split()
        passages = cases[row["cas"]]["passages"]
        shown = [p for p in passages if p["key"] in cited] or passages[:3]
        label = "" if cited else "(aucune citation ; 3 premiers extraits) "
        row["extraits_cites"] = label + " || ".join(p["content"] for p in shown)
        row["urls"] = " ".join(dict.fromkeys(urls.get(p["key"], p["key"]) for p in shown))
    columns = [c for c in rows[0] if c not in HUMAN] + list(HUMAN)
    FOLDER.mkdir(exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, columns, delimiter=";")
        writer.writeheader()
        writer.writerows({k: cell(v) for k, v in row.items()} for row in rows)
    print(f"{len(rows)} lignes : {target}")


def score(sheets: list[list[dict]], expected: int = 81) -> dict:
    """Several reviewers: "oui" needs all of them, one reported problem is enough."""
    merged: dict[str, list[dict]] = {}
    for sheet in sheets:
        for row in sheet:
            values = {k: row.get(k, "").strip().lower() for k in CHOICES}
            merged.setdefault(row["cas"], []).append(row | values)
    unknown = [
        f"{case} {key}={r[key]}"
        for case, rows in merged.items()
        for r in rows
        for key, allowed in CHOICES.items()
        if r[key] and r[key] not in allowed
    ]
    done = {
        case: rows
        for case, rows in merged.items()
        if len(rows) == len(sheets) and all(r[k] in CHOICES[k] for r in rows for k in CHOICES)
    }

    def agreed(cases: list, key: str, good: str = "oui") -> tuple[int, int]:
        return sum(all(r[key] == good for r in rows) for rows in cases), len(cases)

    def reported(key: str, value: str) -> list[str]:
        return [case for case, rows in done.items() if any(r[key] == value for r in rows)]

    cited = [
        rows for rows in done.values() if any(r["human_citation"] != "sans_objet" for r in rows)
    ]
    result = {
        "done": len(done),
        "unknown": unknown,
        "exact": agreed(list(done.values()), "human_exact"),
        "language": agreed(
            [r for r in done.values() if r[0]["langue"] in ("DERJA", "ARABIZI", "MIX")],
            "human_langue",
        ),
        "citation": agreed(cited, "human_citation"),
        "decision": agreed(list(done.values()), "human_abstention", "ok"),
        "severe": reported("human_invention", "grave"),
        "refus_a_tort": reported("human_abstention", "refus_a_tort"),
        "reponse_a_tort": reported("human_abstention", "reponse_a_tort"),
    }
    share = lambda pair: pair[0] / pair[1] if pair[1] else 0.0  # noqa: E731
    if not len(done) == len(merged) == expected:
        result["verdict"] = "INCOMPLET"
    elif result["severe"] or any(
        share(result[key]) < minimum for key, minimum in THRESHOLDS.items()
    ):
        result["verdict"] = "NON CONFIRMÉ"
    else:
        result["verdict"] = "CONFIRMÉ"
    return result


def report() -> None:
    sheets = [read(p) for p in sorted(FOLDER.glob("relecture-*.csv"))]
    if not sheets:
        sys.exit("Aucune feuille relecture-<initiales>.csv remplie.")
    r = score(sheets)
    print(f"Relecteurs : {len(sheets)} ; lignes complètes : {r['done']}/81")
    for problem in r["unknown"]:
        print("Valeur non reconnue :", problem)
    print(f"Exactes : {r['exact'][0]}/{r['exact'][1]} (seuil 85 %)")
    print(f"Langue derja/arabizi/mixte : {r['language'][0]}/{r['language'][1]} (seuil 80 %)")
    print(f"Inventions graves : {len(r['severe'])} {' '.join(r['severe'])}")
    print(f"Citations correctes : {r['citation'][0]}/{r['citation'][1]} (seuil 90 %)")
    print(f"Décisions répondre/refuser : {r['decision'][0]}/{r['decision'][1]} (seuil 90 %)")
    for key, label in (("refus_a_tort", "Refus à tort"), ("reponse_a_tort", "Réponses à tort")):
        print(f"{label} : {len(r[key])} {' '.join(r[key])}")
    print("Verdict :", r["verdict"])


if __name__ == "__main__":
    prepare() if "--prepare" in sys.argv else report()
