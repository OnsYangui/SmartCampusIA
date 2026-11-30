# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx==0.29.0", "pillow==13.0.0"]
# ///
"""Download the official logos and photos used by the frontend and optimise them for the web.

Each file comes from an official website of the NAU group (found with crawl_official_sites.py).
Photos become WebP (quality 78), logos are cropped to their visible area and saved as optimised
PNG, all into apps/frontend/public/brand/.

    uv run scripts/crawl/prepare_assets.py            # writes apps/frontend/public/brand/
    uv run scripts/crawl/prepare_assets.py --dry-run  # only checks that every URL answers
    uv run scripts/crawl/prepare_assets.py --out /tmp/brand  # writes elsewhere, to compare first
"""

import argparse
import io
from pathlib import Path

import httpx
from PIL import Image

BRAND = Path(__file__).resolve().parents[2] / "apps" / "frontend" / "public" / "brand"

# (source, file in public/brand, kind, maximum width in pixels)
ASSETS = [
    # NAU campus building, with the IIT and ISB signs (hero and login background).
    (
        "https://iit.tn/wp-content/uploads/2024/05/DSC_38695-copie-scaled-1.webp",
        "campus-nau.webp",
        "photo",
        1920,
    ),
    (
        "https://iit.tn/wp-content/uploads/2026/09/principale_aihub_1.jpg",
        "iit-ai-hub.webp",
        "photo",
        1400,
    ),
    ("https://isb.tn/wp-content/uploads/LL-4.jpg", "isb-campus.webp", "photo", 1400),
    # NAU logo, white and gold for navy surfaces, and blue for light ones.
    ("https://isb.tn/wp-content/uploads/logo-03.png", "nau-white.png", "logo", 600),
    (
        "https://nau.tn/wp-content/uploads/2024/11/cropped-thumbnail_Sans-titre-1_Plan-de-travail-1-copie-290x85.png",
        "nau-blue.png",
        "logo",
        290,
    ),
    # The four establishments, as presented on https://nau.tn/nau-group/.
    (
        "https://nau.tn/wp-content/uploads/2024/11/thumbnail_Sans-titre-1-03.png",
        "logos/iit.png",
        "logo",
        420,
    ),
    (
        "https://nau.tn/wp-content/uploads/2024/11/thumbnail_Sans-titre-1-05.png",
        "logos/isb.png",
        "logo",
        420,
    ),
    (
        "https://nau.tn/wp-content/uploads/2024/11/thumbnail_Sans-titre-1-04.png",
        "logos/isa.png",
        "logo",
        420,
    ),
    (
        "https://nau.tn/wp-content/uploads/2024/11/thumbnail_Sans-titre-1-06.png",
        "logos/nau-executive.png",
        "logo",
        420,
    ),
]


def optimise(data: bytes, kind: str, width: int, target: Path) -> tuple[int, int]:
    image = Image.open(io.BytesIO(data))
    if kind == "photo":
        image = image.convert("RGB")
        image.thumbnail((width, width))
        image.save(target, "WEBP", quality=78, method=6)
    else:
        image = image.convert("RGBA")
        image = image.crop(image.getbbox())  # drop the transparent margins
        image.thumbnail((width, width))
        image.save(target, "PNG", optimize=True)
    return image.size


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="check the URLs, write nothing")
    parser.add_argument("--out", type=Path, default=BRAND, help="destination folder")
    args = parser.parse_args()
    with httpx.Client(timeout=60, follow_redirects=True) as http:
        for url, name, kind, width in ASSETS:
            response = http.get(url)
            response.raise_for_status()
            if args.dry_run:
                print(f"ok  {name:<24} {len(response.content) // 1024:>5} KB  {url}")
                continue
            target = args.out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            size = optimise(response.content, kind, width, target)
            print(f"ok  {name:<24} {size[0]}x{size[1]}  {target.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
