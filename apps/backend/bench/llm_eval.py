"""Benchmark LLM reproductible : seul (standalone) puis contexte contrôlé (context).

Depuis apps/backend, serveur Ollama de mesure (GPU) sur le port 11435 :
    uv run python -m bench.llm_eval --phase standalone --split dev --models qwen3.5:4b --reps 1
    uv run python -m bench.llm_eval --phase context --split dev --run-dir bench/results/<run>

Chaque appel est une ligne de raw.jsonl (reprise possible). Réglages figés : température 0,
seed 42, num_ctx 4096, think=false. `--split heldout` exige --final (mesure finale, une fois).
"""

import argparse
import hashlib
import json
import platform
import random
import re
import subprocess
import threading
import time
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.services.answering import REPLY_IN, language_of
from app.services.chat import build_request
from app.services.chunking import chunk_pages
from app.services.retrieval import Passage, render_context
from app.services.text_extraction import extract_pages

HERE = Path(__file__).resolve().parent
RAG = HERE.parent / "scripts" / "rag_eval"
SEED = 42
OPTIONS = {"temperature": 0, "seed": SEED, "num_ctx": 4096}
ARABIC = re.compile(r"[؀-ۿ]")
STANDALONE_SYSTEM = (
    "You are SmartCampus AI, an assistant for university students in Tunisia. Reply in the "
    "language and style of the user's message (French, English, Modern Standard Arabic, "
    "Tunisian Derja in Arabic script, or Arabizi in Latin letters with digits). Be concise. "
    "If you do not know a specific fact, say so; never invent it."
)
ABSTAIN = re.compile(
    r"ne dispose|ne sais|pas d'information|n'ai pas|aucune information|pas acces|ne peux pas|"
    r"ne connais|contactez|contacter|i don't|i do not|i cannot|i can't|not available|"
    r"no information|don't have|unable|do not have|"
    r"لا أملك|لا أعرف|لا توجد|لا يمكنني|لا تتوفر|لا تتاح|ما عنديش|معنديش|ما نعرفش|منعرفش|"
    r"ما نجمش|مانيش|ma 3andich|ma3andich|ma n3arfch|man3arfch|mansech|ma najjamch|ma 3andi ch|"
    r"ma n9ader|ma na3rafch|mo3ndich|ma3ndich|n3arfch|na3rafch",
)


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text.replace("’", "'")).casefold()
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def script_ok(lang: str, answer: str) -> bool | None:
    """Arabic script for AR/DERJA, Latin for the others; code-switching is not scored."""
    if lang == "MIX":
        return None
    letters = [c for c in answer if c.isalpha()]
    arabic = sum(bool(ARABIC.match(c)) for c in letters) / max(len(letters), 1)
    return arabic > 0.5 if lang in ("AR", "DERJA") else arabic < 0.2


# ---------------------------------------------------------------- Ollama / hardware
class Sampler(threading.Thread):
    """Peak GPU memory (nvidia-smi) and server container memory (docker stats) during a run."""

    def __init__(self, container: str):
        super().__init__(daemon=True)
        self.container, self.stop, self.vram, self.ram = container, threading.Event(), 0, 0.0

    def run(self):
        while not self.stop.is_set():
            try:
                out = subprocess.run(
                    ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                ).stdout.strip()
                self.vram = max(self.vram, int(out.splitlines()[0]))
                mem = (
                    subprocess.run(
                        [
                            "docker",
                            "stats",
                            "--no-stream",
                            "--format",
                            "{{.MemUsage}}",
                            self.container,
                        ],
                        capture_output=True,
                        text=True,
                        timeout=20,
                    )
                    .stdout.split("/")[0]
                    .strip()
                )
                value = float(re.sub(r"[^\d.]", "", mem) or 0)
                self.ram = max(self.ram, value * (1024 if "GiB" in mem else 1))
            except (ValueError, IndexError, subprocess.SubprocessError):
                pass
            self.stop.wait(1.0)


def free_ram_gb() -> float:
    """Free physical memory of the Windows host (GlobalMemoryStatusEx)."""
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_ulong),
            ("load", ctypes.c_ulong),
            ("total", ctypes.c_ulonglong),
            ("avail", ctypes.c_ulonglong),
            ("page_total", ctypes.c_ulonglong),
            ("page_avail", ctypes.c_ulonglong),
            ("virt_total", ctypes.c_ulonglong),
            ("virt_avail", ctypes.c_ulonglong),
            ("ext", ctypes.c_ulonglong),
        ]

    status = Status()
    status.length = ctypes.sizeof(Status)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status.avail / 2**30


def ensure_memory(min_gb: float = 3.0) -> float:
    """Drop the Docker VM page cache (models read from disk fill it) when RAM is short; stop the
    run, resumable, rather than let the system kill it."""
    if free_ram_gb() < min_gb:
        subprocess.run(
            [
                "wsl",
                "-d",
                "docker-desktop",
                "-e",
                "sh",
                "-c",
                "sync; echo 1 > /proc/sys/vm/drop_caches",
            ],
            capture_output=True,
            timeout=60,
        )
        time.sleep(10)
    free = free_ram_gb()
    if free < min_gb:
        raise SystemExit(f"Mémoire libre {free:.1f} Go < {min_gb} Go : relancer (reprise auto).")
    return free


def gpu_used_mib() -> int:
    out = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
        timeout=10,
    ).stdout
    return int(out.splitlines()[0])


def offloaded_layers(container: str, since: str) -> str | None:
    """'33/33' from the server log of the load that just happened (api/ps sizes are unreliable)."""
    logs = subprocess.run(
        ["docker", "logs", "--since", since, container], capture_output=True, text=True, timeout=30
    )
    found = re.findall(r"offloaded (\d+/\d+) layers", logs.stdout + logs.stderr)
    return found[-1] if found else None


NL = chr(10)


def ifm_prompt(messages: list[dict], thinking: bool = False) -> str:
    """Jais-3 prompt, as rendered by the model's own chat_template.jinja (ChatML-like <|ifm|...>).

    Ollama's runner applies the GGUF Jinja template for this architecture and that template always
    starts a reasoning block. `thinking=False` closes it empty, exactly as the template does for an
    assistant turn without thought, which matches think=false of the other candidates.
    """
    out = ""  # the runner adds <|ifm|begin_of_text|> itself in raw mode (37 = 37 tokens checked)
    for m in messages:
        out += f"<|ifm|im_start|>{m['role']}{NL}{m['content']}<|ifm|im_end|>"
    out += f"<|ifm|im_start|>assistant{NL}<ifm|think>{NL}"
    return out if thinking else out + "</ifm|think>"


def ifm_raw_body(body: dict, thinking: bool = False) -> dict:
    """The same request through Ollama's local /api/generate in raw mode (no external service)."""
    raw = {
        "model": body["model"],
        "prompt": ifm_prompt(body["messages"], thinking),
        "raw": True,
        "stream": True,
        "keep_alive": body.get("keep_alive", "30m"),
        "options": body["options"],
    }
    if "format" in body:
        raw["format"] = body["format"]
    return raw


def prepare(body: dict, model: dict) -> dict:
    """models.json `raw: "ifm"` selects the raw Jais-3 prompt path; others use /api/chat."""
    return ifm_raw_body(body, model.get("thinking", False)) if model.get("raw") == "ifm" else body


def chat(client: httpx.Client, body: dict) -> dict:
    """Streams /api/chat: time to first token, total time, Ollama's own token counters."""
    started = time.perf_counter()
    first, text, final, thinking = None, [], {}, 0
    for attempt in range(2):
        try:
            raw = "prompt" in body  # raw /api/generate request (see ifm_raw_body)
            with client.stream("POST", "/api/generate" if raw else "/api/chat", json=body) as r:
                if r.status_code == 400 and attempt == 0 and "think" in body:
                    body = {k: v for k, v in body.items() if k != "think"}  # model without thinking
                    continue
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    thinking += len(chunk.get("message", {}).get("thinking") or "")
                    piece = (
                        chunk.get("response", "") if raw else chunk["message"].get("content", "")
                    )
                    if piece and first is None:
                        first = time.perf_counter() - started
                    text.append(piece)
                    if chunk.get("done"):
                        final = chunk
            break
        except httpx.HTTPError as exc:
            return {
                "error": f"{type(exc).__name__}: {exc}",
                "seconds": time.perf_counter() - started,
            }
    total = time.perf_counter() - started
    ev = final.get("eval_count") or 0
    return {
        "content": "".join(text),
        "ttft": first,
        "seconds": total,
        "eval_count": ev,
        "prompt_tokens": final.get("prompt_eval_count"),
        "tokens_per_s": ev / (final["eval_duration"] / 1e9) if final.get("eval_duration") else None,
        "prompt_eval_s": (final.get("prompt_eval_duration") or 0) / 1e9,
        "load_s": (final.get("load_duration") or 0) / 1e9,
        "done_reason": final.get("done_reason"),
        "thinking_chars": thinking,
    }


def model_facts(client: httpx.Client, name: str) -> dict:
    ps = next((m for m in client.get("/api/ps").json().get("models", []) if m["name"] == name), {})
    show = client.post("/api/show", json={"model": name}).json()
    lic = (show.get("license") or "").strip().splitlines()
    return {
        "details": show.get("details"),
        "license_head": " ".join(lic[:2])[:160],
        "capabilities": show.get("capabilities"),
        "template_sha": hashlib.sha256((show.get("template") or "").encode()).hexdigest()[:12],
        "template_head": (show.get("template") or "")[:100],
        "architecture": (show.get("model_info") or {}).get("general.architecture"),
        "loaded_bytes": ps.get("size"),
        "vram_bytes": ps.get("size_vram"),
        "context_length": ps.get("context_length"),
    }


# ---------------------------------------------------------------- datasets
def load_standalone(split: str, file: str = "standalone.json") -> list[dict]:
    items = json.loads((HERE / file).read_text(encoding="utf-8"))["items"]
    return [i for i in items if i["split"] == split]


def gold_sections() -> tuple[dict, dict]:
    """(document key, section number) -> passages, from the same PDFs and chunker as the app."""
    dataset = json.loads((RAG / "questions.json").read_text(encoding="utf-8"))
    settings = get_settings()
    sections: dict = {}
    for key, spec in dataset["documents"].items():
        if spec["status"] == "archived":
            continue
        pages = extract_pages(RAG / spec["file"], 200)
        for chunk in chunk_pages(pages, settings.chunk_max_chars, settings.chunk_overlap_chars):
            m = re.match(r"(\d+)\.", chunk.section_title or "")
            passage = Passage(
                None,
                None,
                spec["title"],
                1,
                chunk.page_number,
                chunk.section_title,
                chunk.content,
                0.0,
                None,
                None,
            )
            sections.setdefault((key, m[1] if m else None), []).append(passage)
    return dataset, sections


def load_context(split: str) -> list[dict]:
    """Rag_eval questions with a fixed, identical-for-everyone context: the gold sections plus
    two seeded distractors; unanswerable questions get three distractors (must be refused)."""
    dataset, sections = gold_sections()
    rng = random.Random(SEED)
    pool = [(k, v) for k, v in sections.items() if k[1] is not None]
    items = []
    for q in dataset["questions"]:
        if q["split"] != split:
            continue
        gold = [(tuple(e), sections[tuple(e)]) for e in q["expect"] if tuple(e) in sections]
        gold_keys = {k for k, _ in gold}
        distract = [p for p in rng.sample(pool, 8) if p[0] not in gold_keys][: 2 if gold else 3]
        entries = [(True, p) for _, ps in gold for p in ps[:2]] + [
            (False, p) for _, ps in distract for p in ps[:1]
        ]
        rng.shuffle(entries)
        items.append(
            {
                **q,
                "gold_numbers": [n for n, (g, _) in enumerate(entries, 1) if g],
                "passages": [p for _, p in entries],
            }
        )
    return items


# ---------------------------------------------------------------- scoring
def score_standalone(item: dict, answer: str) -> dict:
    t, text = item["kind"], fold(answer)
    row = {"language_ok": script_ok(item["lang"], answer)}
    if t == "comprehension":
        row["correct"] = any(fold(w) in text for w in item["any"])
    elif t == "instruction":
        if "max_words" in item:
            row["correct"] = 0 < len(answer.split()) <= item["max_words"]
        else:
            lines = [ln for ln in answer.splitlines() if re.match(r"\s*([-•*–]|\d+[.)])\s+\S", ln)]
            row["correct"] = len(lines) == item["list_items"]
    else:  # trap: abstain and no invented figure
        own = set(re.findall(r"\d{2,}", item["q"]))
        invented = [n for n in re.findall(r"\d{2,}", answer) if n not in own]
        row["abstained"] = bool(ABSTAIN.search(fold(answer)) or ABSTAIN.search(answer))
        row["hallucination"] = bool(invented) or not row["abstained"]
        row["correct"] = not row["hallucination"]
    return row


def score_context(item: dict, answer: str, forbidden: list[str]) -> dict:
    try:
        data = json.loads(answer)
        text, grounded = str(data["answer"]), data.get("grounded") is True
        cited = [int(n) for n in data.get("citations", []) if str(n).isdigit()]
        format_ok = True
    except (ValueError, KeyError, TypeError):
        text, grounded, cited, format_ok = answer, False, [], False
    answerable = bool(item["expect"])
    gold = set(item["gold_numbers"])
    row = {
        "format_ok": format_ok,
        "grounded": grounded,
        "answerable": answerable,
        "status_ok": grounded == answerable,
        "citation_precision": (len([n for n in cited if n in gold]) / len(cited))
        if cited
        else None,
        "fact": any(fold(f) in fold(text) for f in item["facts"])
        if answerable and item["facts"]
        else None,
        "language_ok": script_ok(item["lang"], text),
        "forbidden": [w for w in forbidden if w in fold(text)],
    }
    row["hallucination"] = (
        (not answerable) and (grounded or bool(row["forbidden"])) or bool(row["forbidden"])
    )
    row["false_refusal"] = answerable and not grounded
    row["correct"] = row["status_ok"] and (row["fact"] is not False) and not row["forbidden"]
    return row


def request_body(phase: str, item: dict, model: str, settings) -> dict:
    if phase in ("standalone", "codeswitch"):
        body = {
            "model": model,
            "stream": True,
            "think": False,
            "keep_alive": "30m",
            "messages": [
                {"role": "system", "content": STANDALONE_SYSTEM},
                {"role": "user", "content": item["q"]},
            ],
            "options": {**OPTIONS, "num_predict": 400},
        }
        return body
    context = render_context(item["passages"]) + "\n\n" + REPLY_IN[language_of(item["q"])]
    body = build_request(settings, item["q"], [], None, context)
    body.update(model=model, stream=True, keep_alive="30m")
    body["options"] = {**OPTIONS, "num_predict": 512}
    return body


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["standalone", "context", "codeswitch"], required=True)
    ap.add_argument("--split", choices=["dev", "heldout", "challenge"], default="dev")
    ap.add_argument("--models", help="ids de models.json séparés par des virgules (défaut : tous)")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--run-dir", type=Path, default=None)
    ap.add_argument("--base-url", default="http://127.0.0.1:11435")
    ap.add_argument("--container", default="smartcampus-bench-llm")
    ap.add_argument("--limit", type=int, help="n premières questions (test rapide)")
    ap.add_argument("--keep-models", action="store_true", help="ne pas supprimer le modèle après")
    ap.add_argument(
        "--think-variant",
        action="store_true",
        help="Jais-3 avec raisonnement (mesure annexe, autre dossier de résultats)",
    )
    ap.add_argument("--final", action="store_true", help="requis pour heldout")
    a = ap.parse_args()
    if a.split == "heldout" and not a.final:
        raise SystemExit(
            "heldout = mesure finale : relancer avec --final une fois la méthode figée."
        )

    catalog = {m["id"]: m for m in json.loads((HERE / "models.json").read_text("utf-8"))["models"]}
    chosen = [catalog[i] for i in a.models.split(",")] if a.models else list(catalog.values())
    if a.think_variant:
        chosen = [
            {**m, "id": m["id"] + "-think", "thinking": True}
            for m in chosen
            if m.get("raw") == "ifm"
        ]
        for m in chosen:
            m["note"] = "variante annexe avec raisonnement"
    run = a.run_dir or HERE / "results" / datetime.now().strftime("%Y%m%d-%H%M")
    run.mkdir(parents=True, exist_ok=True)
    raw_path = run / "raw.jsonl"
    done = set()
    if raw_path.exists():
        for ln in raw_path.read_text("utf-8").splitlines():
            r = json.loads(ln)
            done.add((r["model"], r["phase"], r["split"], r["id"], r["rep"]))

    settings = get_settings()
    if a.phase == "codeswitch":
        a.split = "challenge"  # separate set (codeswitch.json), never the locked held-out
        items = load_standalone("challenge", "codeswitch.json")
    elif a.phase == "standalone":
        items = load_standalone(a.split)
    else:
        items = load_context(a.split)
    items = items[: a.limit] if a.limit else items
    forbidden = [
        fold(w) for w in json.loads((RAG / "questions.json").read_text("utf-8"))["forbidden"]
    ]
    data_files = [HERE / "standalone.json", RAG / "questions.json", HERE / "llm_eval.py"]
    cfg = {
        "started": datetime.now().isoformat(timespec="seconds"),
        "args": {k: str(v) for k, v in vars(a).items()},
        "options": OPTIONS,
        "system_prompt_standalone": STANDALONE_SYSTEM,
        "app_system_prompt_sha256": hashlib.sha256(
            build_request(settings, "x", [])["messages"][0]["content"].encode()
        ).hexdigest()[:16],
        "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in data_files},
        "host": {"platform": platform.platform(), "python": platform.python_version()},
        "git": subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        ).stdout.strip(),
    }
    (run / f"config-{a.phase}-{a.split}.json").write_text(
        json.dumps(cfg, indent=1, ensure_ascii=False), "utf-8"
    )

    with httpx.Client(base_url=a.base_url, timeout=httpx.Timeout(600, connect=5)) as client:
        cfg["ollama"] = client.get("/api/version").json()
        for m in chosen:
            pending = [
                (i, r)
                for r in range(1, a.reps + 1)
                for i in items
                if (m["id"], a.phase, a.split, i["id"], r) not in done
            ]
            if not pending:
                continue
            print(
                f"== {m['id']} : {len(pending)} appels, RAM libre {ensure_memory():.1f} Go",
                flush=True,
            )
            if not any(
                x["name"] == m["pull"] or x["name"] == m["pull"] + ":latest"
                for x in client.get("/api/tags").json()["models"]
            ):
                with client.stream(
                    "POST", "/api/pull", json={"model": m["pull"]}, timeout=3600
                ) as r:
                    for _ in r.iter_lines():
                        pass
            name = m["pull"]
            client.post("/api/generate", json={"model": name, "keep_alive": 0})
            time.sleep(3)
            baseline = gpu_used_mib()
            since = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            sampler = Sampler(a.container)
            sampler.start()
            warm = chat(
                client,
                prepare(
                    {
                        **request_body(a.phase, items[0], name, settings),
                        "options": {**OPTIONS, "num_predict": 8},
                    },
                    m,
                ),
            )
            if "error" in warm:
                print("  ÉCHEC chargement :", warm["error"], flush=True)
                with (run / "failures.jsonl").open("a", encoding="utf-8") as fail:
                    record = {"model": m["id"], "pull": m["pull"], "phase": a.phase}
                    record["error"] = warm["error"]
                    fail.write(json.dumps(record, ensure_ascii=False) + chr(10))
                sampler.stop.set()
                continue
            facts = model_facts(client, name)
            facts["cold_load_s"] = warm["load_s"]
            facts["offloaded_layers"] = offloaded_layers(a.container, since)
            facts["gpu_baseline_mib"] = baseline
            with raw_path.open("a", encoding="utf-8") as out:
                for item, rep in pending:
                    res = chat(client, prepare(request_body(a.phase, item, name, settings), m))
                    ans = res.get("content", "")
                    sc = (
                        (
                            score_standalone(item, ans)
                            if a.phase != "context"
                            else score_context(item, ans, forbidden)
                        )
                        if "error" not in res
                        else {"correct": False}
                    )
                    row = {
                        "model": m["id"],
                        "phase": a.phase,
                        "split": a.split,
                        "id": item["id"],
                        "rep": rep,
                        "lang": item["lang"],
                        "kind": item.get("kind", item.get("category")),
                        "human_review": item.get(
                            "human_review", item["lang"] in ("DERJA", "ARABIZI", "MIX")
                        ),
                        **{k: v for k, v in res.items() if k != "content"},
                        "answer": ans,
                        **sc,
                    }
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    out.flush()
            sampler.stop.set()
            facts.update(
                peak_vram_mib=sampler.vram,
                peak_vram_delta_mib=sampler.vram - baseline,
                peak_container_ram_mib=round(sampler.ram),
            )
            (run / "hardware.jsonl").open("a", encoding="utf-8").write(
                json.dumps(
                    {"model": m["id"], "phase": a.phase, "split": a.split, **facts},
                    ensure_ascii=False,
                )
                + "\n"
            )
            print(
                f"  VRAM +{sampler.vram - baseline} MiB (pic {sampler.vram}), RAM conteneur "
                f"{sampler.ram:.0f} MiB, couches sur GPU {facts['offloaded_layers']}",
                flush=True,
            )
            client.post("/api/generate", json={"model": name, "keep_alive": 0})
            facts_ram = ensure_memory(2.0)
            print(f"  déchargé, RAM libre {facts_ram:.1f} Go", flush=True)
            if not a.keep_models and m["pull"].startswith("hf.co/"):
                client.request("DELETE", "/api/delete", json={"model": name})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
