# ruff: noqa: E501
"""Dataset of the Tunisian LoRA pilot (SA-57/58). Only public, licensed or synthetic data.

    python -m scripts.finetune.dataset fetch    public rows, pinned revisions (a few MB)
    python -m scripts.finetune.dataset sheets   authoring and review sheets for Tunisians
    python -m scripts.finetune.dataset build    train / validation / test + upload folder

Everything is written under bench/results/finetune/ (ignored by Git). A Tunisian grounded example
enters the dataset only when a person has approved it: see `approved`.
"""

import csv
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

from scripts.finetune import scenarios
from scripts.rag_eval import independent, tunisian_poc
from scripts.rag_eval.validation_report import cell

OUT = Path("bench/results/finetune")
HERE = Path(__file__).parent
SOURCES = {
    "syrine": ("Syrinesmati/tunisian-question-response-dataset", "1ae283f9d0d3271727bdd45c145d94e5eb80c1b8", "CC BY 4.0"),
    "aya": ("CohereLabs/aya_dataset", "f9ea04583f02a8f86404ff6c58bf75fe637df8a2", "Apache-2.0"),
}  # fmt: skip
TARGET = {"conversation": 300, "retention-public": 100, "retention-grounded": 150, "derja": 350, "arabizi": 300}  # fmt: skip
DERJA_SYSTEM = "أنت مساعد تونسي. جاوب بالدارجة التونسية."
# Style only. Knowledge categories are left out, and so are advice and emotional support: their
# samples give medical and legal advice.
CATEGORIES = {"student_life", "everyday_conversation"}
SENSITIVE = re.compile(r"دواء|دوا|طبيب|مرض|وجيعة|حامل|محامي|انتحار|médicament|docteur", re.I)
LEAKED = re.compile(
    r"[a-z]+_[a-z]+|\*\*|\$|[Ѐ-ӿ一-鿿]|(?<!\w)(?:وخا|ديال|دابا|بزاف|كاين|دلوقتي|عايز|ازاي|هيك|شلون)(?!\w)"
)
PERSONAL = re.compile(
    r"[\w.+-]+@[\w-]+\.\w+|(?<![\w])@\w{3,}|https?://|(?<!\d)(?:\+216[\s.]?)?\d{2}[\s.]?\d{3}[\s.]?\d{3}(?!\d)"
)
REAL_SCHOOLS = re.compile(
    r"\bIIT\b|\bISB\b|iit\.ens|isb\.ens|Institut International de Technologie|International School of Business",
    re.I,
)


def get(url: str) -> tuple[dict, str]:
    for attempt in range(5):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "dataset-client"})
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response), response.headers.get("X-Revision") or ""
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503) or attempt == 4:
                raise
            time.sleep(10 * (attempt + 1))
    raise AssertionError("unreachable")


def fetch() -> None:
    raw = OUT / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    base = "https://datasets-server.huggingface.co"
    rows = []
    name, revision, _ = SOURCES["syrine"]
    for offset in range(0, 25000, 250):
        data, served = get(
            f"{base}/rows?dataset={name}&config=default&split=train&offset={offset}&length=100"
        )
        if served and served != revision:
            sys.exit(f"{name} changed: {served} instead of {revision}. Review before using it.")
        rows += [r["row"] for r in data["rows"]]
    (raw / "syrine.json").write_text(json.dumps(rows, ensure_ascii=False), "utf-8")
    name, revision, _ = SOURCES["aya"]
    aya = []
    for language in ("French", "English", "Standard Arabic"):
        where = urllib.parse.quote(f"\"language\"='{language}'")
        data, served = get(
            f"{base}/filter?dataset={name}&config=default&split=train&where={where}&length=100"
        )
        if served and served != revision:
            sys.exit(f"{name} changed: {served} instead of {revision}. Review before using it.")
        aya += [r["row"] for r in data["rows"]]
    (raw / "aya.json").write_text(json.dumps(aya, ensure_ascii=False), "utf-8")
    print("syrine", len(rows), "| aya", len(aya))


def clean(question: str, answer: str, longest: int = 900) -> bool:
    both = f"{question}\n{answer}"
    return bool(question.strip() and 20 <= len(answer) <= longest) and not (PERSONAL.search(both) or REAL_SCHOOLS.search(both))  # fmt: skip


def public_examples() -> list[dict]:
    syrine = json.loads((OUT / "raw/syrine.json").read_text("utf-8"))
    aya = json.loads((OUT / "raw/aya.json").read_text("utf-8"))
    chosen = []
    for row in syrine:
        q, a = row["instruction"].strip(), row["response"].strip()
        # Figures in a style example would teach unverified facts.
        if (
            row["category"] in CATEGORIES
            and clean(q, a)
            and not LEAKED.search(a)
            and not SENSITIVE.search(f"{q} {a}")
            and not re.search(r"\d{2,}", a)
        ):
            chosen.append(("conversation", "syrine", q, a, DERJA_SYSTEM))
    for row in aya:
        q, a = row["inputs"].strip(), row["targets"].strip()
        if clean(q, a):
            chosen.append(("retention-public", "aya", q, a, None))
    examples = []
    for part, source, q, a, system in sorted(chosen, key=lambda x: digest(x[2])):
        if sum(e["part"] == part for e in examples) >= TARGET[part]:
            continue
        turns = [{"role": "system", "content": system}] if system else []
        examples.append({
            "id": f"{source}-{digest(q)[:10]}", "group": f"{source}-{digest(q)[:10]}", "part": part,
            "source": SOURCES[source][0], "licence": SOURCES[source][2],
            "authorship": "synthetic (LLM), reviewed by natives per its card" if source == "syrine" else "human (Aya annotators)",
            "question": q, "messages": [*turns, {"role": "user", "content": q}, {"role": "assistant", "content": a}],
        })  # fmt: skip
    return examples


def retention_grounded() -> list[dict]:
    examples = []
    for number in range(TARGET["retention-grounded"]):
        case = scenarios.scenario(number)
        language = ("fr", "en", "ar")[(number // len(scenarios.KINDS) + number) % 3]
        question, answer, history = scenarios.texts(case, language)
        examples.append({
            "id": f"{case['id']}-{language}", "group": case["id"], "part": "retention-grounded",
            "source": "scenarios.py", "licence": "project", "authorship": "synthetic (template)",
            "question": question, "messages": scenarios.messages(case, question, answer, history),
        })  # fmt: skip
    return examples


SHEET = ("id", "lot", "type", "style", "informations_a_utiliser", "reference_fr", "question", "reponse", "historique_question", "historique_reponse", "auteur", "relecteur", "verdict", "commentaire")  # fmt: skip
# Scenario numbers: retention 0-149, derja 1000+, arabizi 2000+, judge 9000+. Never shared.
FIRST = {"derja": 1000, "arabizi": 2000}


def sheet_row(part: str, index: int) -> dict:
    case = scenarios.scenario(FIRST[part] + index)
    french_question, french_answer, french_history = scenarios.texts(case, "fr")
    draft = part == "derja"
    question, answer, history = scenarios.texts(case, "derja") if draft else ("", "", [])
    return {
        "id": f"{case['id']}-{part}",
        "lot": index // 50 + 1,
        "type": case["kind"],
        "style": ("mélange tunisien-français" if index % 3 == 0 else "derja")
        if draft
        else "arabizi",
        "informations_a_utiliser": "\n---\n".join(p.content for p in scenarios.passages(case)),
        "reference_fr": "\n".join(
            [
                *(f"({r}) {t}" for r, t in french_history),
                f"Q : {french_question}",
                f"R : {french_answer}",
            ]
        ),
        "question": question,
        "reponse": answer,
        "historique_question": history[0][1] if history else "",
        "historique_reponse": history[1][1] if history else "",
        "auteur": "brouillon Claude" if draft else "",
        "relecteur": "",
        "verdict": "",
        "commentaire": "",
    }


def sheets() -> None:
    folder = OUT / "contributions"
    folder.mkdir(parents=True, exist_ok=True)
    for part in ("derja", "arabizi"):
        path = folder / f"{part}.csv"
        if path.exists():
            print("kept (never overwritten):", path)
            continue
        with path.open("w", encoding="utf-8-sig", newline="") as sheet:
            writer = csv.DictWriter(sheet, SHEET, delimiter=";")
            writer.writeheader()
            writer.writerows(
                {k: cell(str(v)) for k, v in sheet_row(part, i).items()}
                for i in range(TARGET[part])
            )
        print("written:", path, TARGET[part], "rows")


def problems(row: dict, part: str) -> list[str]:
    """Why an approved row cannot be used: a changed fact or citation, or the wrong script."""
    case = scenarios.scenario(int(row["id"][2:6]))
    _, french, _ = scenarios.texts(case, "fr")
    question, answer = row["question"].strip(), row["reponse"].strip()
    found = []
    if not question or not answer:
        return ["question ou réponse vide"]
    if set(re.findall(r"\[\d+\]", answer)) != set(re.findall(r"\[\d+\]", french)):
        found.append("citations différentes de la référence")
    figures = tunisian_poc.numbers(answer)
    if not tunisian_poc.numbers(french) <= figures:
        found.append("chiffre manquant")
    if figures - tunisian_poc.numbers(french):
        found.append("chiffre ajouté")
    arabic, latin = len(re.findall(r"[ء-ي]", question)), len(re.findall(r"[a-zA-Z]", question))
    if part == "arabizi" and arabic:
        found.append("arabizi attendu en lettres latines")
    if part == "derja" and arabic == 0 and latin:
        found.append("derja attendue en lettres arabes (mots français permis)")
    if PERSONAL.search(f"{question} {answer}") or REAL_SCHOOLS.search(f"{question} {answer}"):
        found.append("donnée personnelle ou établissement réel")
    return found


def approved(row: dict, part: str) -> bool:
    """A person said yes: the reviewer of a draft, or a reviewer other than the Arabizi author."""
    author, reviewer = row["auteur"].strip().lower(), row["relecteur"].strip().lower()
    return row["verdict"].strip().lower() == "ok" and bool(author and reviewer) and author != reviewer and "claude" not in reviewer  # fmt: skip


def contributed() -> tuple[list[dict], Counter]:
    examples, report = [], Counter()
    for part in ("derja", "arabizi"):
        path = OUT / f"contributions/{part}.csv"
        if not path.exists():
            continue
        with path.open(encoding="utf-8-sig", newline="") as sheet:
            for row in csv.DictReader(sheet, delimiter=";"):
                if not approved(row, part):
                    report[f"{part}: en attente"] += 1
                    continue
                if issues := problems(row, part):
                    report[f"{part}: rejeté ({issues[0]})"] += 1
                    continue
                case = scenarios.scenario(int(row["id"][2:6]))
                history = []
                if row["historique_question"].strip():
                    history = [
                        ("user", row["historique_question"].strip()),
                        ("assistant", row["historique_reponse"].strip()),
                    ]
                examples.append({
                    "id": row["id"], "group": case["id"], "part": part, "source": "contributions", "licence": "project",
                    "authorship": "human" if part == "arabizi" else "synthetic draft, corrected and approved by a human",
                    "question": row["question"].strip(),
                    "messages": scenarios.messages(case, row["question"].strip(), row["reponse"].strip(), history),
                })  # fmt: skip
                report[f"{part}: retenu"] += 1
    return examples, report


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def split_of(group: str) -> str:
    """By scenario, so two wordings of one case never end up on both sides."""
    place = int(digest(group)[:8], 16) % 100
    return "test" if place < 5 else "validation" if place < 15 else "train"


def evaluation_questions() -> set[str]:
    known = independent.seen_before() | {
        independent.normal(e["q"]) for e in tunisian_poc.examples()
    }
    frozen = independent.HERE / "independent/questions.csv"
    if frozen.exists():  # the acceptance questions, once written: never in training
        with frozen.open(encoding="utf-8-sig", newline="") as sheet:
            known |= {
                independent.normal(r["question"]) for r in csv.DictReader(sheet, delimiter=";")
            }
    return known - {""}


def build() -> None:
    mine, report = contributed()
    examples = public_examples() + retention_grounded() + mine
    forbidden = evaluation_questions()
    kept, seen = [], set()
    for example in examples:
        text = independent.normal(example["question"])
        everything = " ".join(m["content"] for m in example["messages"] if m["role"] != "system")
        key = digest(everything)
        if text in forbidden:
            report["écarté: question d'évaluation"] += 1
        elif key in seen:
            report["écarté: doublon"] += 1
        else:
            seen.add(key)
            kept.append(example)
    splits = {
        name: [e for e in kept if split_of(e["group"]) == name]
        for name in ("train", "validation", "test")
    }
    folder = OUT / "dataset"
    upload = OUT / "upload"
    for target in (folder, upload):
        target.mkdir(parents=True, exist_ok=True)
    manifest = {
        "sources": SOURCES,
        "targets": TARGET,
        "counts": {},
        "sha256": {},
        "report": dict(report),
    }
    for name, rows in splits.items():
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        (folder / f"{name}.jsonl").write_text(text, "utf-8", newline="\n")
        manifest["counts"][name] = dict(Counter(r["part"] for r in rows))
        manifest["sha256"][name] = digest(text)
        if name != "test":  # the test split stays here
            (upload / f"{name}.jsonl").write_text(text, "utf-8", newline="\n")
    (upload / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8"
    )
    shutil.copy(HERE / "requirements-kaggle.txt", upload)
    missing = {p: n - sum(e["part"] == p for e in kept) for p, n in TARGET.items()}
    print(json.dumps(manifest["counts"], ensure_ascii=False), "\nreport", dict(report), "\nmissing to target", {p: n for p, n in missing.items() if n > 0})  # fmt: skip


if __name__ == "__main__":
    {"fetch": fetch, "sheets": sheets, "build": build}[sys.argv[1]]()
