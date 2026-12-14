"""Tunisian generation proof of concept. Development only; nothing here is used by the application.

    python -m scripts.rag_eval.tunisian_poc facts   Qwen: today's answers and the verified French
    python -m scripts.rag_eval.tunisian_poc gemma   candidate model on llama-server :8089
    python -m scripts.rag_eval.tunisian_poc score   composition, automatic checks, review sheet

A = today's application. B = Tunisian sentences composed from the fields of record answers
(DRAFT wording, not validated by a Tunisian). C = Gemma 4 E4B + Tunisian adapter rewriting the
same verified French answer; D = the same without the adapter. Word lists show which language came out, not whether it is natural.
"""

# ruff: noqa: E501, SIM905  (Tunisian sentences and word lists read better as text)
import asyncio
import csv
import json
import random
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

import httpx
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.schemas.chat import ChatTurn
from app.services import answering, verification
from scripts.rag_eval.derja_generation import TUNISIAN
from scripts.rag_eval.validation_report import cell

OUT = Path("bench/results/tunisian-poc")
SERVER = "http://127.0.0.1:8089"

# topic: (kind, French question, French history, [(question, history) in derja, arabizi, mixed])
TOPICS = {
    "frais-civil": (
        "frais",
        "Quels sont les frais du génie civil à l'IIT ?",
        None,
        [
            ("العام في génie civil في IIT بقداش يطلع؟", None),
            ("el 3am fi genie civil f IIT b9addech yetla3 ?", None),
            ("les frais متاع génie civil في IIT قداش؟", None),
        ],
    ),
    "frais-archi": (
        "frais",
        "Quels sont les frais de l'architecture à l'IIT ?",
        None,
        [
            ("قداش لازمني نخلص باش نقرا architecture في IIT؟", None),
            ("9addech lazemni nkhalles bech na9ra architecture f IIT ?", None),
            ("n7eb na3ref les tarifs mta3 architecture à l'IIT", None),
        ],
    ),
    "liste-info": (
        "formations",
        "Quelles formations en informatique à l'IIT ?",
        None,
        [
            ("شنوة التكوينات متاع الإعلامية الموجودة في IIT؟", None),
            ("chnowa les formations mta3 informatique elli f IIT ?", None),
            ("فما des licences في informatique في IIT؟", None),
        ],
    ),
    "liste-droit": (
        "formations",
        "Quelles formations en droit à l'ISB ?",
        None,
        [
            ("نحب نقرا قانون في ISB، شنوة فما؟", None),
            ("n7eb na9ra droit fi ISB, chnowa famma ?", None),
            ("c'est quoi les parcours متاع droit في ISB؟", None),
        ],
    ),
    "admission": (
        "admission",
        "Comment se passe l'admission au cycle ingénieur à l'IIT ?",
        None,
        [
            ("كيفاش يقبلوا الطلبة في cycle ingénieur متاع IIT؟", None),
            ("kifech ye9blou el talaba fel cycle ingenieur mta3 IIT ?", None),
            ("l'admission لل cycle ingénieur في IIT كيفاش تصير؟", None),
        ],
    ),
    "documents": (
        "documents",
        "Quels documents fournir pour l'inscription en architecture ?",
        None,
        [
            ("شنوة الأوراق اللي نحضرهم باش نسجل في architecture؟", None),
            ("chnowa el wra9 elli n7adherhom bech nsajjel fi architecture ?", None),
            ("le dossier d'inscription متاع architecture فيه شنوة؟", None),
        ],
    ),
    "debouches": (
        "libre",
        "Quels sont les débouchés de la mécatronique ?",
        None,
        [
            ("اللي يقرا mécatronique وين ينجم يخدم من بعد؟", None),
            ("elli ya9ra mecatronique win ynajem yekhdem mba3d ?", None),
            ("les débouchés متاع mécatronique شنوة هوما؟", None),
        ],
    ),
    "mobilite": (
        "libre",
        "Peut-on faire un échange Erasmus à l'ISB ?",
        None,
        [
            ("طالب في ISB ينجم يمشي يقرا برا مع Erasmus؟", None),
            ("talib fi ISB ynajem yemchi ya9ra barra m3a Erasmus ?", None),
            ("فما possibilité d'échange Erasmus في ISB؟", None),
        ],
    ),
    "suivi-frais": (
        "suivi",
        "Et les frais ?",
        "Je veux étudier le génie informatique à l'IIT",
        [
            ("وبقداش؟", "نحب نقرا génie informatique في IIT"),
            ("w b9addech ?", "n7eb na9ra genie informatique f IIT"),
            ("و les frais؟", "نحب نقرا génie informatique في IIT"),
        ],
    ),
    "suivi-metiers": (
        "suivi",
        "Et les débouchés ?",
        "Parlez-moi de la licence logistique à l'ISB",
        [
            ("ومن بعد وين نخدم؟", "احكيلي على licence logistique في ISB"),
            ("w mba3d win nekhdem ?", "a7kili 3la licence logistique f ISB"),
            ("و les débouchés متاعها؟", "احكيلي على licence logistique في ISB"),
        ],
    ),
    "absente": (
        "refus",
        "L'ISB a-t-il une résidence universitaire ?",
        None,
        [
            ("فما مبيت للطلبة متاع ISB؟", None),
            ("famma foyer lel talaba mta3 ISB ?", None),
            ("ISB عندها résidence universitaire؟", None),
        ],
    ),
    "ambigue": (
        "precision",
        "Quels sont les frais ?",
        None,
        [("قداش المعاليم؟", None), ("9addech el frais ?", None), ("les frais قداش؟", None)],
    ),
}
STYLES = ("derja", "arabizi", "mix")

KEEP = (
    "خلي الأرقام والمبالغ وأسماء التكوينات والمؤسسات بالفرنسية كيما هي، وخلي [n] في بلاصتها. "
    "ما تزيد حتى معلومة."
)
SYSTEM = {
    "derja": "أنت مساعد توجيه جامعي تونسي. عاود قول المعلومة بالدارجة التونسية بالحروف العربية. "
    + KEEP,
    "arabizi": (
        "Enti conseiller d'orientation tounsi. 3awed 9oul el ma3louma bel tounsi b 7rouf latinia "
        "(arabizi). Khalli el ar9am, el montants, asami el formations w el établissements kima "
        "homa, w khalli [n] fi blasethom. Ma tzid 7atta ma3louma."
    ),
}
INSTEAD = {
    "no_evidence": "Aucune information officielle sur ce point : dis-le et conseille de contacter l'établissement.",
    "clarification": "Il manque l'établissement, la formation et l'année : demande-les.",
}


def examples() -> list[dict]:
    return [
        {"id": f"{topic}-{style}", "topic": topic, "kind": kind, "style": style, "q": q, "h": h}
        for topic, (kind, _, _, versions) in TOPICS.items()
        for style, (q, h) in zip(STYLES, versions, strict=True)
    ]


def turns(history: str | None) -> list[ChatTurn]:
    return [ChatTurn(role="user", content=history)] if history else []


async def facts() -> None:
    settings = get_settings()
    url = make_url(settings.database_url)
    engine = create_engine(
        url.set(database=f"{url.database}_demo"),
        connect_args={"options": "-c default_transaction_read_only=on"},
    )
    embed = embedder(settings)

    async def ask(question: str, history: str | None) -> dict:
        started = time.perf_counter()
        with Session(engine) as session:
            result = await answering.answer(session, settings, embed, question, turns(history))
        return {
            "text": result.message,
            "status": result.status,
            "seconds": round(time.perf_counter() - started, 2),
        }

    french = {t: await ask(v[1], v[2]) for t, v in TOPICS.items()}
    rows = []
    for item in examples():
        reply = answering.language_of(item["q"])
        rows.append(
            item
            | {"reply": "arabizi" if reply == "arabizi" else "derja"}
            | {"source": french[item["topic"]], "A": await ask(item["q"], item["h"])}
        )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "facts.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    print(
        "examples",
        len(rows),
        "| French source status:",
        {t: f["status"] for t, f in french.items()},
    )


def material(row: dict) -> str:
    """What C may say: the verified French answer, or why there is none (links left out)."""
    source = row["source"]
    if source["status"] in INSTEAD:
        return INSTEAD[source["status"]]
    return re.sub(r"https?://\S+", "", source["text"]).strip()


def memory() -> dict:
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    free = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return {"vram_mib": int(gpu), "free_ram_gb": round(int(free) / 1024**2, 2)}


def chat(client: httpx.Client, system: str, user: str, limit: int = 700) -> dict:
    started = time.perf_counter()
    response = client.post(
        "/v1/chat/completions",
        json={
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": limit,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    response.raise_for_status()
    data = response.json()
    return {
        "text": (data["choices"][0]["message"].get("content") or "").strip(),
        "seconds": round(time.perf_counter() - started, 2),
        "tokens_per_s": round(data.get("timings", {}).get("predicted_per_second", 0), 1),
        "cut": data["choices"][0]["finish_reason"] == "length",
    }


def gemma() -> None:
    rows = json.loads((OUT / "facts.json").read_text("utf-8"))
    samples = [memory()]
    with httpx.Client(base_url=SERVER, timeout=600) as client:
        # The same examples with the adapter (C) and without it (D): same server, same weights.
        for variant, scale in (("C", 1.0), ("D", 0.0)):
            client.post("/lora-adapters", json=[{"id": 0, "scale": scale}]).raise_for_status()
            for number, row in enumerate(rows):
                user = f"Question : {row['q']}\nInformation vérifiée :\n{material(row)}"
                row[variant] = chat(client, SYSTEM[row["reply"]], user)
                if number % 6 == 0:
                    samples.append(memory())
                    if samples[-1]["free_ram_gb"] < 0.8:
                        sys.exit(f"Memory pressure, stopped: {samples[-1]}")
        samples.append(memory())
    (OUT / "gemma.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    (OUT / "memory.json").write_text(json.dumps({"samples": samples}, indent=1), "utf-8")
    print(
        "adapter changed",
        sum(r["C"]["text"] != r["D"]["text"] for r in rows),
        "of",
        len(rows),
        "answers",
    )
    print(
        "VRAM MiB max",
        max(s["vram_mib"] for s in samples),
        "| free RAM GB min",
        min(s["free_ram_gb"] for s in samples),
    )


# ---------------------------------------------------------------- B: composition from fields
FEE = re.compile(
    r"^- (\w+) · (.+?) — Frais national : (\S+)/9 mois ; Frais international : (\S+)/9 mois (\[\d+\])$",
    re.M,
)
GROUP = re.compile(r"^(\w+) · (.+?) :$")
ENTRY = re.compile(r"^- (.+?) (\[\d+\])$")
QUOTE = re.compile(r"^« .+ » (?:\[\d+\])+$", re.M)
FEE_LINE = {  # DRAFT wording
    "derja": "في {0}، {1}: التونسي يخلص {2} على 9 شهور، والأجنبي {3} على 9 شهور {4}.",
    "arabizi": "Fi {0}, {1}: el tounsi ykhalles {2} 3la 9 chhour, w el ajnabi {3} 3la 9 chhour {4}.",
}
LIST_LINE = {"derja": "في {0}، {1}، تلقى: {2}.", "arabizi": "Fi {0}, {1}, tal9a: {2}."}
LABELS = {
    "derja": (
        "هاذم المعاليم كيما منشورين:",
        "الشروط كيما مكتوبين في الموقع:",
        "ثبت من المبلغ مع المؤسسة قبل ما تقرر.",
        "هاذم التكوينات المنشورين:",
    ),
    "arabizi": (
        "Hedhom el ma3alim kima menchourin:",
        "El chourout kima maktoubin fel site:",
        "Thabbet mel montant m3a el mou2assasa 9bal ma t9arrer.",
        "Hedhom el formations el menchourin:",
    ),
}


def composed(row: dict) -> str | None:
    """Tunisian sentences filled with the fields of a record answer; None when there are none."""
    source, style = row["source"], row["reply"]
    if source["status"] != "answered":
        # The application's own fixed Tunisian refusal or question.
        return row["A"]["text"] if row["A"]["status"] == source["status"] else None
    text, labels = source["text"], LABELS[style]
    if fees := FEE.findall(text):
        lines = [labels[0], *(FEE_LINE[style].format(*f) for f in fees)]
        if quotes := QUOTE.findall(text):
            lines += [labels[1], *quotes]
        return "\n".join([*lines, labels[2]])
    groups: dict[tuple, list[str]] = {}
    current = None
    for line in text.splitlines():
        if head := GROUP.match(line):
            current = head.groups()
        elif current and (entry := ENTRY.match(line)):
            groups.setdefault(current, []).append(f"{entry[1]} {entry[2]}")
    if not groups:
        return None
    return "\n".join(
        [labels[3], *(LIST_LINE[style].format(*k, "، ".join(v)) for k, v in groups.items())]
    )


# ---------------------------------------------------------------- automatic checks
OTHER_DIALECT = re.compile(
    r"ديال|دابا|بغيت|كيفما|عشان|دلوقتي|ازاي|إزاي|عايز|هيك|بدك|شو\b|\bdyal\b|\bdaba\b|\bbghit\b|\b3ayez\b"
)
MARKERS = {
    "derja": TUNISIAN["derja"]
    | set("هاذم هاذي ثبت تلقى كيفاش قداش نجم ينجم فما باش موش متاع".split()),
    "arabizi": TUNISIAN["arabizi"]
    | set("hedhom hedhi tal9a kifech 9addech najem ynajem famma bech mouch mta3 ykhalles".split()),
}


def numbers(text: str) -> set[str]:
    return set(
        re.findall(
            r"\d+",
            re.sub(
                r"\[\d+\]|https?://\S+|(?<![\w])[23579](?=[a-z])|(?<=[a-z])[23579](?!\d)", " ", text
            ),
        )
    )


def names(text: str) -> set[str]:
    """Schools and the programme names of record lines: must come out as written."""
    found = set(re.findall(r"\b(?:IIT|ISB|Erasmus)\b", text))
    found |= {m[1] for m in FEE.findall(text)}
    found |= {m[1] for line in text.splitlines() if "—" not in line and (m := ENTRY.match(line))}
    return found


def checks(row: dict, text: str) -> dict:
    source = material(row)
    answered = row["source"]["status"] == "answered"
    words = re.findall(r"\w+", text.lower())
    spoken = sum(w in MARKERS[row["reply"]] for w in words)
    return {
        "numbers_ok": (
            numbers(source) <= numbers(text)
            and numbers(text) <= numbers(source) | numbers(row["q"])
        )
        if answered
        else not numbers(text) - numbers(row["q"]),
        "citations_ok": set(re.findall(r"\[\d+\]", text))
        == (set(re.findall(r"\[\d+\]", source)) if answered else set()),
        "names_ok": all(n in text for n in names(source)) if answered else True,
        "script_ok": not answering.wrong_script(text, row["reply"]),
        "tunisian": spoken >= 2 and not OTHER_DIALECT.search(text),
        "other_dialect": bool(OTHER_DIALECT.search(text)),
    }


async def score() -> None:
    settings = get_settings()
    rows = json.loads((OUT / "gemma.json").read_text("utf-8"))
    for row in rows:
        row["B"] = {"text": b, "seconds": 0.0} if (b := composed(row)) else None
    loaded = time.perf_counter()
    await verification.judge(settings, "bonjour", "bonjour")
    reload_s = round(time.perf_counter() - loaded, 1)
    table = {}
    for variant in "ABCD":
        done = [r for r in rows if r[variant]]
        for row in done:
            result = checks(row, row[variant]["text"])
            if variant != "A" and row["source"]["status"] == "answered":
                # Meaning: Qwen judges each sentence against the verified French. Unreliable on
                # Tunisian: an indication only.
                parts = [
                    p
                    for p in verification.claims(row[variant]["text"])
                    if verification.is_checked(p)
                ]
                verdicts = [await verification.judge(settings, p, material(row)) for p in parts]
                result["meaning"] = f"{sum(verdicts)}/{len(verdicts)}"
            row[variant]["checks"] = result
        keys = ("numbers_ok", "citations_ok", "names_ok", "script_ok", "tunisian", "other_dialect")
        table[variant] = {"covered": len(done)} | {
            k: sum(r[variant]["checks"][k] for r in done) for k in keys
        }
        # A fact-safe output keeps numbers, citations and names.
        table[variant]["facts_safe"] = sum(
            all(r[variant]["checks"][k] for k in keys[:3]) for r in done
        )
        judged = [
            r[variant]["checks"]["meaning"].split("/")
            for r in done
            if "meaning" in r[variant]["checks"]
        ]
        if judged:
            table[variant]["meaning_sentences"] = (
                f"{sum(int(a) for a, _ in judged)}/{sum(int(b) for _, b in judged)}"
            )
        seconds = sorted(r[variant]["seconds"] for r in done)
        table[variant]["median_s"] = statistics.median(seconds)
        table[variant]["p95_s"] = seconds[max(round(0.95 * len(seconds) + 0.4999) - 1, 0)]
    (OUT / "scored.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    review(rows)
    print(json.dumps(table, ensure_ascii=False, indent=1))
    print(
        "Qwen reload + one judgement (s):",
        reload_s,
        "| tokens/s median",
        {v: statistics.median(r[v]["tokens_per_s"] for r in rows) for v in "CD"},
        "| cut",
        {v: sum(r[v]["cut"] for r in rows) for v in "CD"},
    )


def review(rows: list[dict]) -> None:
    """One line per answer, systems hidden and shuffled; the key is a separate file."""
    draw, lines, key = random.Random(8), [], []
    for row in rows:
        shown = [v for v in "ABCD" if row[v]]
        draw.shuffle(shown)
        for letter, variant in zip("WXYZ", shown, strict=False):
            code = f"{row['id']}-{letter}"
            lines.append(
                {
                    "code": code,
                    "question": row["q"],
                    "historique": row["h"] or "",
                    "information_verifiee_fr": material(row),
                    "reponse": re.sub(r"https?://\S+", "", row[variant]["text"]),
                    "tunisien (oui/partiel/non)": "",
                    "naturel (1-5)": "",
                    "sens et faits fidèles (oui/non)": "",
                    "termes académiques intacts (oui/non)": "",
                    "commentaire": "",
                }
            )
            key.append(f"{code} = {variant}")
    with (OUT / "relecture-tunisienne.csv").open("w", encoding="utf-8-sig", newline="") as sheet:
        writer = csv.DictWriter(sheet, list(lines[0]), delimiter=";")
        writer.writeheader()
        writer.writerows({k: cell(v) for k, v in line.items()} for line in lines)
    (OUT / "relecture-cle.txt").write_text("\n".join(key) + "\n", "utf-8")


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "gemma":
        gemma()
    else:
        asyncio.run(facts() if command == "facts" else score())
