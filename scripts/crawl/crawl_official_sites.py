# /// script
# requires-python = ">=3.12"
# dependencies = ["crawl4ai==0.9.6", "httpx==0.29.0"]
# ///
"""Crawl the official NAU group websites to verify the institutional content of the frontend.

One-off verification tool, not part of the application: it saves each page as Markdown plus a
report (titles, logos, theme colours, mentions of a keyword) that a person reads before copying
facts, with their source, into apps/frontend/lib/institutions.ts and lib/i18n/*.ts.

    uv run scripts/crawl/crawl_official_sites.py              # -> scripts/crawl/out/
    uv run scripts/crawl/crawl_official_sites.py --find 2i2s  # also list mentions of "2i2s"

First run only: `uv run --with crawl4ai==0.9.6 crawl4ai-setup` installs the Chromium it drives.
"""

import argparse
import asyncio
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

import httpx
from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig

PAGES = {
    # Group: which establishments belong to NAU, group contact and social accounts.
    "nau_home": "https://nau.tn/",
    "nau_group": "https://nau.tn/nau-group/",
    "iit_group": "https://iit.tn/groupe-nau/",
    # IIT: presentation, accreditations, programmes and admission pages.
    "iit_home": "https://iit.tn/",
    "iit_about": "https://iit.tn/a-propos/",
    "iit_accreditations": "https://iit.tn/a-propos/accreditations/",
    "iit_engineering": "https://iit.tn/filieres-ingenieur/",
    "iit_prepa": "https://iit.tn/filieres-ingenieur/cycle-preparatoire/",
    "iit_computer_engineering": "https://iit.tn/filieres-ingenieur/genie-informatique-2/",
    "iit_architecture": "https://iit.tn/architecture-2/",
    "iit_fees": "https://iit.tn/test/procedure-et-frais-dinscription/",
    # ISB, ISA and NAU Executive.
    "isb_home": "https://isb.tn/",
    "isb_about": "https://isb.tn/isb/",
    "isa_home": "https://isa.tn/",
    "nau_executive_home": "https://nauexecutive.com/",
    # A school that presents itself as a NAU member but is not listed by nau.tn.
    "i2s_group": "https://2i2s.tn/universite/groupe-nau",
}

ELEMENTOR_COLOR = re.compile(r"--e-global-color-([a-z0-9]+)\s*:\s*(#[0-9A-Fa-f]{3,8})")
HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}\b")


async def theme_colors(http: httpx.AsyncClient, page_url: str, html: str) -> dict:
    """WordPress/Elementor global colours declared in the page's theme stylesheets."""
    stylesheets = {
        urljoin(page_url, href)
        for href in re.findall(r'href="([^"]+\.css[^"]*)"', html)
        if "elementor" in href or "theme" in href
    }
    named, frequent = {}, Counter()
    for url in sorted(stylesheets):
        try:
            css = (await http.get(url)).text
        except httpx.HTTPError:
            continue
        named.update(dict(ELEMENTOR_COLOR.findall(css)))
        frequent.update(color.lower() for color in HEX_COLOR.findall(css))
    return {"named": named, "frequent": frequent.most_common(10)}


async def crawl(out: Path, keyword: str | None) -> dict:
    pages_dir = out / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    run = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, page_timeout=60_000)
    report: dict = {}
    async with (
        AsyncWebCrawler(config=BrowserConfig(headless=True)) as crawler,
        httpx.AsyncClient(timeout=30, follow_redirects=True) as http,
    ):
        for name, url in PAGES.items():
            result = await crawler.arun(url=url, config=run)
            if not result.success:
                report[name] = {"url": url, "error": result.error_message}
                print(f"FAILED {name}: {result.error_message}")
                continue
            text = result.markdown.raw_markdown
            (pages_dir / f"{name}.md").write_text(text, encoding="utf-8")
            images = [image for image in result.media.get("images", []) if image.get("src")]
            entry = {
                "url": result.url,
                "title": (result.metadata or {}).get("title"),
                "logos": [
                    image["src"]
                    for image in images
                    if re.search(r"logo", image["src"] + (image.get("alt") or ""), re.I)
                ][:8],
                "images": [image["src"] for image in images][:40],
                "external_links": sorted(
                    {link["href"] for link in result.links.get("external", [])}
                ),
                "theme_colors": await theme_colors(http, url, result.html),
            }
            if keyword:
                entry["mentions"] = re.findall(
                    rf".{{0,80}}{re.escape(keyword)}.{{0,80}}", text, re.I
                )
            report[name] = entry
            print(f"ok     {name}: {entry['title']}")
    (out / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path(__file__).parent / "out")
    parser.add_argument("--find", help="keyword whose mentions are listed for each page")
    args = parser.parse_args()
    asyncio.run(crawl(args.out, args.find))
    print(f"Pages and report.json written to {args.out}")


if __name__ == "__main__":
    main()
