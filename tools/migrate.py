#!/usr/bin/env python3
"""
Build Salimah's static site for GitHub Pages.

Two modes (Python 3.8+, standard library only, nothing to install):

  python3 tools/migrate.py --local
      Rebuilds only the hand-made pages (home, book, contact, 404) and the
      redirect pages from tools/pages/. No internet needed.

  python3 tools/migrate.py --scrape
      Also copies every page in the Squarespace sitemap: the text, images,
      audio, PDFs and video embeds, and the blog list pages. Images are saved
      into docs/assets/img so the site no longer depends on Squarespace.
      Run this BEFORE cancelling Squarespace. Safe to run again: files already
      downloaded are skipped.

Output goes in docs/ (GitHub Pages serves that folder). A report of what was
copied, and anything that needs a look, is written to tools/migrate-report.txt.
"""
import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
PAGES = Path(__file__).resolve().parent / "pages"
REPORT = Path(__file__).resolve().parent / "migrate-report.txt"

BASE = os.environ.get("SQS_BASE", "https://salimahismail.squarespace.com")
SITE_HOSTS = {"www.salimahismail.com", "salimahismail.com", "salimahismail.squarespace.com"}
ASSET_HOST_RE = re.compile(os.environ.get(
    "SQS_ASSET_HOSTS",
    r"^https?://(images\.squarespace-cdn\.com|static1\.squarespace\.com|static\.squarespace\.com)/"))
UA = "Mozilla/5.0 (site migration script)"
DOMAIN = "www.salimahismail.com"

# Pages that are built by hand from tools/pages/ instead of being copied.
HAND_BUILT = {"/": "index.html", "/your-time-is-here": "your-time-is-here.html",
              "/contact": "contact.html"}
# Old Squarespace shop addresses that should land on the book page.
REDIRECTS = {"/cart": "/your-time-is-here/",
             "/store": "/your-time-is-here/",
             "/store/p/your-time-is-here-pre-order": "/your-time-is-here/"}
# Squarespace video id -> YouTube video id.
YOUTUBE = {"c1c93408-ceee-47bb-925b-dc353782e1df": "fdQ_5GvyZD4",   # nyc-day-trip-sept-2023
           "d6b2bec2-1a49-4c34-841d-3561f80b9bb3": "yIfOIGtMs2w",   # why-do-you-support-a-genocide
           "02c0ad42-b85a-4088-9ba1-5b4059abfe92": "Pv7KAuxG1W4"}   # my-dopey-idea
# Images the hand-built pages use: (saved name, Squarespace URL or None to take from that page).
HAND_IMAGES = {
    "book.jpg": "https://images.squarespace-cdn.com/content/v1/5ff1ef26fbf14e2399f76994/74af2089-5757-48b9-89e4-f889dbc63979/1000027175.jpg",
    "home-hero.jpg": None,  # first image found on the home page
}

NAV = [("About", "/about/"), ("The Book", "/your-time-is-here/"), ("Hire", "/hire/"),
       ("Read", "/read/"), ("Listen", "/listen/"), ("Watch", "/watch/"),
       ("Contact", "/contact/"), ("Subscribe", "https://salimahismail.substack.com")]
SOCIAL = [("IMDb", "https://www.imdb.com/name/nm18761247/"),
          ("LinkedIn", "https://linkedin.com/in/salimahi"),
          ("GitHub", "https://github.com/salimahi/"),
          ("Instagram", "https://instagram.com/gopherthegoldproductions"),
          ("TikTok", "https://tiktok.com/@write7in7")]

log_lines = []


def log(msg):
    print(msg)
    log_lines.append(msg)


# ---------------------------------------------------------------- template

def social_html():
    return "".join(f'<a href="{u}">{n}</a>' for n, u in SOCIAL)


def page(title, description, body, path="/"):
    nav = []
    for name, url in NAV:
        cur = ' aria-current="page"' if url.rstrip("/") == path.rstrip("/") and path != "/" else ""
        nav.append(f'<a href="{url}"{cur}>{name}</a>')
    canon = f"https://{DOMAIN}{path if path.endswith('/') else path + '/'}"
    if path == "/":
        canon = f"https://{DOMAIN}/"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{canon}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/css/style.css">
<script src="/assets/js/site.js" defer></script>
</head>
<body>
<a class="skip" href="#content">Skip to Content</a>
<header class="site-header">
  <a class="site-title" href="/">Salimah Ismail</a>
  <button class="menu-toggle" aria-expanded="false" aria-label="Open menu">Menu</button>
  <nav class="site-nav">{''.join(nav)}</nav>
  <div class="social">{social_html()}</div>
</header>
<main id="content">
{body}
</main>
<footer class="site-footer">
  <div class="footer-grid">
    <div><h3>Salimah Ismail</h3><p>&copy; Salimah Ismail {datetime.now().year}</p></div>
    <div>
      <p><a href="https://salimahismail.substack.com">Substack: 5 on the 9</a></p>
      <p><a href="/your-time-is-here/">Order: Your Time Is Here</a></p>
    </div>
    <div>
      <p><a href="/contact/">Contact</a></p>
      <div class="social">{social_html()}</div>
    </div>
  </div>
</footer>
</body>
</html>
"""


def write_page(path, title, description, body):
    out = DOCS / "index.html" if path == "/" else DOCS / path.strip("/") / "index.html"
    if path == "/404":
        out = DOCS / "404.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(title, description, body, path), encoding="utf-8")


def read_hand_page(name):
    text = (PAGES / name).read_text(encoding="utf-8")
    title = re.search(r"<!--\s*title:\s*(.*?)\s*-->", text).group(1)
    desc = re.search(r"<!--\s*description:\s*(.*?)\s*-->", text).group(1)
    body = re.sub(r"<!--\s*(title|description):.*?-->\s*", "", text)
    return title, desc, body


def build_local():
    for path, name in HAND_BUILT.items():
        title, desc, body = read_hand_page(name)
        write_page(path, title, desc, body)
    title, desc, body = read_hand_page("404.html")
    write_page("/404", title, desc, body)
    for old, new in REDIRECTS.items():
        out = DOCS / old.strip("/") / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(f'<!DOCTYPE html><meta charset="utf-8"><title>Moved</title>'
                       f'<meta http-equiv="refresh" content="0; url={new}">'
                       f'<link rel="canonical" href="https://{DOMAIN}{new}">'
                       f'<p>This page moved to <a href="{new}">{new}</a>.</p>', encoding="utf-8")
    (DOCS / "CNAME").write_text(DOMAIN + "\n")
    (DOCS / ".nojekyll").write_text("")
    log("Built hand-made pages, redirects, CNAME and .nojekyll.")


# ---------------------------------------------------------------- fetching

def fetch(url, binary=False, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            time.sleep(0.25)
            return data if binary else data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                raise
            time.sleep(2 * (i + 1))
        except Exception:
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"could not fetch {url}")


def sitemap_paths():
    xml = fetch(BASE + "/sitemap.xml")
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    paths = []
    for loc in ET.fromstring(xml.encode()).findall("s:url/s:loc", ns):
        u = urllib.parse.urlparse(loc.text.strip())
        paths.append(u.path or "/")
    return paths


def get_json(path, extra=""):
    sep = "&" if "?" in path else "?"
    try:
        return json.loads(fetch(BASE + path + sep + "format=json" + extra))
    except Exception:
        return None


# ---------------------------------------------------------------- assets

asset_cache = {}
failed_assets = []


def local_asset(url, kind="img", size="1500w"):
    """Download a Squarespace-hosted file once and return its local path."""
    clean = html.unescape(url).split("?")[0].split("#")[0]
    if clean.startswith("//"):
        clean = "https:" + clean
    if not ASSET_HOST_RE.match(clean):
        return url
    if clean in asset_cache:
        return asset_cache[clean]
    name = urllib.parse.unquote(clean.rsplit("/", 1)[-1]).replace("+", "-")
    name = re.sub(r"[^A-Za-z0-9._-]", "-", name) or "file"
    if "." not in name:
        name += ".jpg" if kind == "img" else ""
    h = hashlib.sha1(clean.encode()).hexdigest()[:8]
    folder = {"img": "img", "audio": "audio"}.get(kind, "files")
    rel = f"/assets/{folder}/{h}-{name}"
    dest = DOCS / rel.lstrip("/")
    if not dest.exists():
        dl = clean + (f"?format={size}" if kind == "img" and not name.lower().endswith((".svg", ".gif")) else "")
        try:
            data = fetch(dl, binary=True)
        except Exception:
            try:
                data = fetch(clean, binary=True)
            except Exception:
                failed_assets.append(clean)
                asset_cache[clean] = clean
                return clean
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    asset_cache[clean] = rel
    return rel


# ---------------------------------------------------------------- cleaning

ATTR_RE = re.compile(r'([\w:-]+)\s*=\s*("([^"]*)"|\'([^\']*)\'|([^\s>]+))')


def attrs_of(tag):
    out = {}
    for m in ATTR_RE.finditer(tag):
        out[m.group(1).lower()] = m.group(3) if m.group(3) is not None else (m.group(4) if m.group(4) is not None else m.group(5))
    return out


def fix_link(href):
    h = html.unescape(href).strip()
    if h.startswith("\\"):
        h = "/" + h.lstrip("\\/")
    h = h.replace("\\", "/")
    p = urllib.parse.urlparse(h)
    if p.scheme in ("http", "https") and p.netloc in SITE_HOSTS:
        h = p.path or "/"
        if p.fragment:
            h += "#" + p.fragment
        p = urllib.parse.urlparse(h)
    if ASSET_HOST_RE.match(h) or h.startswith("//static1.squarespace.com"):
        return local_asset(h, kind="file")
    if not p.scheme and h.startswith("/") and not h.startswith("//"):
        path = p.path
        if path in REDIRECTS or path.startswith("/store") or path == "/cart":
            return REDIRECTS.get(path, "/your-time-is-here/")
        if path and not path.endswith("/") and "." not in path.rsplit("/", 1)[-1]:
            path += "/"
        h = path + (("#" + p.fragment) if p.fragment else "")
    return h


def clean_img(m):
    a = attrs_of(m.group(0))
    src = a.get("data-src") or a.get("data-image") or a.get("src") or ""
    if not src or src.startswith("data:"):
        return ""
    alt = html.escape(html.unescape(a.get("alt", "")), quote=True)
    return f'<img src="{local_asset(src)}" alt="{alt}" loading="lazy">'


def clean_html(s, notes):
    if not s:
        return ""
    s = re.sub(r"<script\b.*?</script>", "", s, flags=re.S | re.I)
    s = re.sub(r"<style\b.*?</style>", "", s, flags=re.S | re.I)
    s = re.sub(r"<noscript\b.*?</noscript>", "", s, flags=re.S | re.I)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)

    # Video and other embeds hidden in data-html / data-block-json attributes.
    def embed_from(m):
        a = attrs_of(m.group(0))
        code = None
        if "data-html" in a:
            code = html.unescape(a["data-html"])
        elif "data-block-json" in a:
            try:
                j = json.loads(html.unescape(a["data-block-json"]))
                code = j.get("html") or ""
                if not code and j.get("url") and "youtu" in j.get("url", ""):
                    code = f'<iframe src="{j["url"]}" allowfullscreen></iframe>'
            except Exception:
                code = None
        if code and "<iframe" in code:
            return '<div class="video-embed">' + code + "</div>" + m.group(0)
        return m.group(0)
    s = re.sub(r"<div\b[^>]*\b(data-html|data-block-json)=\"[^\"]*\"[^>]*>", embed_from, s, flags=re.I)

    # Videos hosted by Squarespace: show the YouTube copy listed in YOUTUBE.
    def video_from(m):
        try:
            vid = json.loads(html.unescape(attrs_of(m.group(0))["data-config-video"]))["systemDataId"]
        except Exception:
            vid = ""
        if vid in YOUTUBE:
            return (f'<div class="video-vertical"><iframe src="https://www.youtube-nocookie.com/embed/{YOUTUBE[vid]}" '
                    f'title="YouTube video" allow="encrypted-media; picture-in-picture" '
                    f'referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe></div>' + m.group(0))
        notes.append("has a Squarespace-hosted video that was not copied")
        return m.group(0)
    s = re.sub(r"<div\b[^>]*\bdata-config-video=\"[^\"]*\"[^>]*>", video_from, s, flags=re.I)

    # Instagram embeds need a script to draw, so show the saved thumbnail as a link.
    def instagram_from(m):
        link = re.search(r"instagram\.com/(?:reel|p)/([\w-]+)", m.group(0))
        if not link or not (DOCS / "assets/img" / f"instagram-{link.group(1)}.jpg").exists():
            return m.group(0)
        code = link.group(1)
        kind = "reel" if "/reel/" in m.group(0) else "p"
        return (f'<p><a href="https://www.instagram.com/{kind}/{code}/">'
                f'<img src="/assets/img/instagram-{code}.jpg" alt="Watch on Instagram" loading="lazy"></a></p>')
    s = re.sub(r"<blockquote\b[^>]*instagram-media.*?</blockquote>", instagram_from, s, flags=re.S | re.I)

    # Audio blocks.
    def audio_from(m):
        a = attrs_of(m.group(0))
        url = a.get("data-url", "")
        if re.search(r"\.(mp3|m4a|wav|ogg)(\?|$)", url, re.I):
            return f'<audio controls preload="none" src="{local_asset(url, kind="audio")}"></audio>' + m.group(0)
        return m.group(0)
    s = re.sub(r"<div\b[^>]*\bdata-url=\"[^\"]*\"[^>]*>", audio_from, s, flags=re.I)

    # Forms (Squarespace form blocks do not work off Squarespace).
    if re.search(r"<form\b", s, re.I) or "form-block" in s:
        notes.append("had a Squarespace form, replaced with a link to the contact page")
        s = re.sub(r"<form\b.*?</form>", '<p><a class="btn" href="/contact/">Get in touch</a></p>', s, flags=re.S | re.I)

    s = re.sub(r"<img\b[^>]*>", clean_img, s, flags=re.I)
    s = re.sub(r'\b(href)\s*=\s*"([^"]*)"', lambda m: f'href="{html.escape(fix_link(m.group(2)), quote=True)}"', s)
    # Drop Squarespace-only attributes to keep files small.
    s = re.sub(r'\s(data-[\w-]+|style|id|srcset|sizes|elementtiming|fetchpriority)\s*=\s*"[^"]*"', "", s)
    s = re.sub(r"\s(data-[\w-]+)(?=[\s>])", "", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    if "sqs-block-newsletter" in s or "newsletter-form" in s:
        notes.append("had a newsletter sign-up block (not carried over)")
    if "sqs-block-product" in s or "product-block" in s:
        notes.append("had a product block (shop item), check it")
    return s


def main_html(doc):
    m = re.search(r"<main\b[^>]*>(.*)</main>", doc, re.S | re.I)
    if m:
        return m.group(1)
    m = re.search(r"<article\b[^>]*>(.*)</article>", doc, re.S | re.I)
    return m.group(1) if m else ""


def meta(doc, name):
    m = re.search(r'<meta[^>]+(?:name|property)="%s"[^>]+content="([^"]*)"' % re.escape(name), doc, re.I)
    return html.unescape(m.group(1)) if m else ""


def doc_title(doc):
    m = re.search(r"<title>(.*?)</title>", doc, re.S | re.I)
    return html.unescape(m.group(1)).strip() if m else "Salimah Ismail"


def date_str(ms):
    try:
        d = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
        return f"{d:%B} {d.day}, {d.year}"
    except Exception:
        return ""


def strip_tags(s):
    return re.sub(r"<[^>]+>", "", html.unescape(s or "")).strip()


# ---------------------------------------------------------------- builders

def build_collection_list(path, j):
    coll = j.get("collection", {})
    items = list(j.get("items", []))
    pag = j.get("pagination") or {}
    seen = 0
    while pag.get("nextPage") and pag.get("nextPageUrl") and seen < 50:
        nxt = get_json(pag["nextPageUrl"])
        if not nxt:
            break
        items += nxt.get("items", [])
        pag = nxt.get("pagination") or {}
        seen += 1
    cards = []
    for it in items:
        url = fix_link(it.get("fullUrl", ""))
        img = f'<img src="{local_asset(it["assetUrl"])}" alt="" loading="lazy">' if it.get("assetUrl") else ""
        cats = ", ".join(it.get("categories") or [])
        cards.append(
            f'<article class="post-card"><a href="{url}">{img}'
            f'<p class="post-meta">{date_str(it.get("publishOn") or it.get("addedOn") or 0)}</p>'
            f'<h2>{html.escape(it.get("title", ""))}</h2>'
            f'<div class="excerpt">{strip_tags(it.get("excerpt"))}</div></a>'
            + (f'<p class="tags">{html.escape(cats)}</p>' if cats else "") + "</article>")
    title = coll.get("title") or path.strip("/").title()
    desc = (coll.get("seoData") or {}).get("seoDescription") or coll.get("description") or ""
    intro = clean_html(coll.get("description") or "", [])
    body = (f'<div class="wrap"><h1 class="page-title">{html.escape(title)}</h1>'
            f'<div class="migrated">{intro}</div><div class="post-grid">{"".join(cards)}</div></div>')
    write_page(path, f"{title} — Salimah Ismail", strip_tags(desc), body)
    return len(items)


def build_item(path, j, notes):
    it = j["item"]
    body_html = clean_html(it.get("body") or "", notes)
    if not body_html:
        return False
    title = it.get("title", "")
    when = date_str(it.get("publishOn") or it.get("addedOn") or 0)
    hero = ""
    if it.get("assetUrl") and it.get("recordTypeLabel") not in ("text",):
        hero = f'<img src="{local_asset(it["assetUrl"])}" alt="">'
    # Podcast episodes keep their audio on the item, not in the body.
    audio = ""
    sc = it.get("structuredContent") or {}
    for k in ("audioAssetUrl", "url"):
        u = sc.get(k) if isinstance(sc, dict) else None
        if u and re.search(r"\.(mp3|m4a)", u, re.I):
            audio = f'<audio controls preload="none" src="{local_asset(u, kind="audio")}"></audio>'
            break
    pag = j.get("pagination") or {}
    nav = []
    if pag.get("nextItem"):
        nav.append(f'<a href="{fix_link(pag["nextItem"]["fullUrl"])}">&larr; {html.escape(pag["nextItem"]["title"])}</a>')
    if pag.get("prevItem"):
        nav.append(f'<a href="{fix_link(pag["prevItem"]["fullUrl"])}">{html.escape(pag["prevItem"]["title"])} &rarr;</a>')
    tags = ", ".join(it.get("tags") or [])
    coll = j.get("collection", {})
    back = f'<p class="post-meta"><a href="{fix_link(coll.get("fullUrl", "/"))}">{html.escape(coll.get("title", ""))}</a> &middot; {when}</p>'
    body = (f'<div class="wrap narrow"><article>{back}<h1>{html.escape(title)}</h1>{hero}{audio}'
            f'<div class="migrated">{body_html}</div>'
            + (f'<p class="tags">Tagged: {html.escape(tags)}</p>' if tags else "")
            + f'<div class="post-nav">{"".join(nav)}</div></article></div>')
    seo = (it.get("seoData") or {})
    desc = seo.get("seoDescription") or strip_tags(it.get("excerpt")) or title
    write_page(path, f"{seo.get('seoTitle') or title} — Salimah Ismail", desc, body)
    return True


def build_html_page(path, doc, notes):
    content = clean_html(main_html(doc), notes)
    if not content.strip():
        return False
    body = f'<div class="wrap migrated">{content}</div>'
    write_page(path, doc_title(doc), meta(doc, "description") or meta(doc, "og:description"), body)
    return True


def first_image(doc):
    for m in re.finditer(r"<img\b[^>]*>", main_html(doc), re.I):
        a = attrs_of(m.group(0))
        src = a.get("data-src") or a.get("data-image") or a.get("src")
        if src and ASSET_HOST_RE.match(html.unescape(src).split("?")[0]):
            return html.unescape(src).split("?")[0]
    return None


def save_named_image(url, name):
    if not url:
        failed_assets.append(f"(no source found for {name})")
        return
    try:
        data = fetch(url + "?format=2500w", binary=True)
    except Exception:
        try:
            data = fetch(url, binary=True)
        except Exception:
            failed_assets.append(url)
            return
    (DOCS / "assets/img" / name).write_bytes(data)


def scrape():
    paths = sitemap_paths()
    log(f"Sitemap lists {len(paths)} addresses.")
    built, fell_back, skipped, problems = [], [], [], []
    for path in paths:
        if re.search(r"/(category|tag)/", path):
            skipped.append(path)
            continue
        if path.startswith("/store") or path == "/cart":
            skipped.append(path)
            continue
        notes = []
        try:
            if path == "/":
                doc = fetch(BASE + "/")
                save_named_image(first_image(doc), "home-hero.jpg")
                continue
            if path in HAND_BUILT:
                continue
            j = get_json(path)
            if j and isinstance(j.get("items"), list) and j.get("collection", {}).get("typeName", "").startswith(("blog", "portfolio", "podcast")):
                n = build_collection_list(path, j)
                built.append(f"{path} (list of {n})")
            elif j and j.get("item") and build_item(path, j, notes):
                built.append(path)
            else:
                doc = fetch(BASE + path)
                if build_html_page(path, doc, notes):
                    built.append(path)
                    fell_back.append(path)
                else:
                    problems.append(f"{path}: no content found")
        except Exception as e:
            problems.append(f"{path}: {e}")
        if notes:
            problems.append(f"{path}: " + "; ".join(sorted(set(notes))))
        print(f"  {path}")
    save_named_image(HAND_IMAGES["book.jpg"], "book.jpg")

    log(f"\nBuilt {len(built)} pages. Skipped {len(skipped)} tag/category/shop addresses.")
    log(f"Pages copied from the rendered page layout (worth a quick look): {len(fell_back)}")
    for p in fell_back:
        log("  " + p)
    log(f"\nThings to check ({len(problems)}):")
    for p in problems:
        log("  " + p)
    log(f"\nFiles that failed to download ({len(failed_assets)}):")
    for u in failed_assets:
        log("  " + u)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--local", action="store_true", help="rebuild hand-made pages only")
    ap.add_argument("--scrape", action="store_true", help="also copy everything from Squarespace")
    a = ap.parse_args()
    if (DOCS.parent / "content").exists():
        print("Retired: this would overwrite the redesigned site. Use tools/build.py instead.")
        return 1
    if not (a.local or a.scrape):
        ap.print_help()
        return 1
    DOCS.mkdir(exist_ok=True)
    (DOCS / "assets/img").mkdir(parents=True, exist_ok=True)
    if a.scrape:
        scrape()
    build_local()
    REPORT.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print(f"\nReport written to {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
