#!/usr/bin/env python3
"""Check docs/: internal links, images and anchors resolve, and old addresses still load."""
import json
import re
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SITEMAP = ROOT.parent / "personal-website-squarespace-raw" / "sitemap.json"


def target(url):
    path = DOCS / unquote(url).strip("/")
    return path / "index.html" if path.is_dir() else path


def main():
    broken = {}
    for page in DOCS.rglob("*.html"):
        for url in re.findall(r'(?:href|src|poster)="(/(?!/)[^"]*)"', page.read_text(encoding="utf-8")):
            path, _, anchor = url.split("?")[0].partition("#")
            found = target(path)
            if not found.is_file() or (anchor and f'id="{anchor}"' not in found.read_text(encoding="utf-8")):
                broken.setdefault(url, page.relative_to(DOCS).as_posix())
    print(f"{len(broken)} broken links")
    for url, page in sorted(broken.items()):
        print(f"  {url}  (on {page})")
    if SITEMAP.exists():
        old = [p for p in json.loads(SITEMAP.read_text(encoding="utf-8")) if not re.search(r"/(category|tag)/", p)]
        missing = [p for p in old if not target(p).is_file()]
        print(f"{len(missing)} of {len(old)} old addresses do not load", missing[:20])
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
