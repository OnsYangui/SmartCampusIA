# ruff: noqa: E501
"""Polite collection of public academic pages (iit.tn, isb.tn) for the expanded benchmark corpus.

robots.txt of both sites allows everything (checked 2026-12-06). curl is used (Windows trust store; Python rejects the sites' chain).
One request every 2 s, an
identifying user agent, no login pages, resumable. Writes raw HTML plus a manifest with source URL,
collection date, HTTP status and SHA-256 (the document version). Nothing here is invented:
the text is the sites' own; synthetic distractors live in a separate folder and are labelled.

    python -m scripts.rag_eval.collect_corpus bench/results/corpus
"""

import hashlib
import json
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

UA = "SmartCampusResearchBot/0.1 (academic corpus research; polite crawl)"


def main(root: Path) -> None:
    raw = root / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
    for line in (root / "urls.txt").read_text("utf-8").split():
        url = f"https://{line}"
        if url in manifest:
            continue
        slug = line.strip("/").replace("/", "__")
        out = subprocess.run(
            [
                "curl",
                "-s",
                "-m",
                "40",
                "-A",
                UA,
                "-L",
                "-w",
                "\n%{http_code} %{url_effective}",
                url,
            ],
            capture_output=True,
        ).stdout
        body, _, tail = out.rpartition(b"\n")
        code, _, final = tail.decode("utf-8", "replace").partition(" ")
        status = int(code) if code.isdigit() else code
        if status == 200 and body:
            (raw / f"{slug}.html").write_bytes(body)
        manifest[url] = {
            "slug": slug,
            "institution": "IIT" if "iit.tn" in url else "ISB",
            "collected_on": date.today().isoformat(),
            "status": status,
            "final_url": final,
            "sha256": hashlib.sha256(body).hexdigest() if body else None,
            "bytes": len(body),
            "kind": "official",
        }
        manifest_path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), "utf-8")
        print(status, url, len(body), flush=True)
        time.sleep(2)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
