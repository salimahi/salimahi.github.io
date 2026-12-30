#!/usr/bin/env python3
"""Build the site in docs/ from the files in content/. No internet needed.

    py tools/build.py

Each content file starts with a one-line JSON header (title, date, ...) followed
by plain HTML.
"""
import html
import json
import os
import re
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CONTENT = ROOT / "content"
DOMAIN = "salimahismail.com"
SUBSTACK = "https://salimahismail.substack.com"
ORDER = "https://barta.shop/listing/c3c80f20aa0a1bac52b7"
TIDYCAL = "https://tidycal.com/salimah"

NAV = [("About", "/about/"), ("Work", "/work/"), ("Writing", "/writing/"),
       ("Media", "/media/"), ("Book", "/your-time-is-here/")]
SOCIAL = [("IMDb", "https://www.imdb.com/name/nm18761247/"),
          ("LinkedIn", "https://linkedin.com/in/salimahi"),
          ("GitHub", "https://github.com/salimahi/"),
          ("Instagram", "https://instagram.com/gopherthegoldproductions"),
          ("TikTok", "https://tiktok.com/@write7in7")]

SERVICES = ["project-management", "administration", "event-planning",
            "policy-procedures", "facilitation", "teal-leadership"]

# Old address -> where it lives now. Used for links inside the content.
MOVED = {"/hire/": "/work/", "/current-projects/": "/work/#projects", "/work-experience/": "/work/#experience",
         "/qualifications/": "/work/#education", "/volunteering/": "/work/#volunteering",
         "/testimonials/": "/work/#testimonials", "/read/": "/writing/", "/listen/": "/media/#podcasts",
         "/watch/": "/media/#film", "/home/": "/", "/current-projects/buck-up/": "/work/#buck-up"}
for _s in SERVICES:
    MOVED[f"/{_s}/"] = f"/work/#{_s}"


# ---------------------------------------------------------------- content

def load(path):
    text = (CONTENT / f"{path}.html").read_text(encoding="utf-8")
    head, _, body = text.partition("\n")
    meta = json.loads(re.match(r"<!--meta (.*)-->", head).group(1))
    meta["title"] = html.unescape(meta.get("title", "")).strip()
    meta["slug"] = path.rsplit("/", 1)[-1]
    return meta, relink(body)


def load_folder(folder):
    items = [load(f"{folder}/{p.stem}") for p in (CONTENT / folder).glob("*.html")]
    # A post dated in the future stays off the site until a build on or after that time.
    # Set PREVIEW=1 to include it in a local preview.
    if not os.environ.get("PREVIEW"):
        items = [x for x in items if (x[0].get("date") or 0) <= time.time() * 1000]
    return sorted(items, key=lambda x: x[0].get("date") or 0, reverse=True)


def relink(body):
    def swap(m):
        url, _, frag = m.group(1).partition("#")
        if url.startswith(("/current-projects/", "/work-experience/")) and url not in MOVED:
            url = "/work/#" + url.strip("/").split("/")[-1]
        url = MOVED.get(url, url + ("#" + frag if frag else ""))
        return f'href="{url}"'
    return re.sub(r'href="(/[^"]*)"', swap, body)


def strip_chrome(body):
    """Remove Squarespace leftovers: jump buttons, previous/next links, stray wrappers."""
    body = re.sub(r'<a href="[^"]*#[^"]*">[ \t]*\n[^<]*</a>', "", body)
    body = re.sub(r'<a href="[^"]*">\s*(?:Previous|Next)\s*(?:Previous|Next)\s*<h2>.*?</h2>\s*</a>', "", body, flags=re.S)
    body = re.sub(r"<a [^>]*>\s*Return to the About page\s*</a>", "", body)
    body = re.sub(r"<p>\s*(<h\d>)", r"\1", body)
    body = re.sub(r"(</p>)\s*</h(\d)>", r"</h\2>", body)
    body = re.sub(r"<figcaption>\s*</figcaption>", "", body)
    return lazy(body).strip()


def lazy(body):
    return body.replace("<img ", '<img loading="lazy" ').replace("<iframe ", '<iframe loading="lazy" ')


def drop_lead(body):
    """Remove the banner image and the page heading, which the new layout supplies."""
    body = strip_chrome(body)
    body = re.sub(r"^\s*<img [^>]*>", "", body)
    return re.sub(r"<h([12])>.*?</h\1>", "", body, count=1, flags=re.S).strip()


def esc(s):
    return html.escape(s or "", quote=True)


def fmt_date(ms):
    if not ms:
        return ""
    d = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
    return f"{d:%B} {d.day}, {d.year}"


# ---------------------------------------------------------------- template

def page(path, title, description, body, image=None, published=None):
    # Posts give their own date (milliseconds); other pages use the day the site launched.
    date = datetime.fromtimestamp(published / 1000).astimezone() if published else datetime(2026, 12, 27).astimezone()
    date = date.isoformat(timespec="seconds")
    # Picture shown when the link is shared (LinkedIn, iMessage and so on).
    share = f"https://{DOMAIN}{urllib.parse.quote(image or '/assets/img/share.jpg', safe='/%')}"
    nav = "".join(f'<a href="{u}"{" aria-current=page" if path.startswith(u) else ""}>{n}</a>' for n, u in NAV)
    social = (ROOT / "tools/partials/social.html").read_text(encoding="utf-8")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="https://{DOMAIN}{path}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="{"article" if published else "website"}">
<meta name="author" content="Salimah Ismail">
<meta property="article:author" content="Salimah Ismail">
<meta property="article:published_time" content="{date}">
<meta name="publish_date" property="og:publish_date" content="{date}">
<meta property="og:url" content="https://{DOMAIN}{path}">
<meta property="og:site_name" content="Salimah Ismail">
<meta property="og:image" content="{share}">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&family=Oswald:wght@500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/css/style.css">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<script src="/assets/js/site.js" defer></script>
<script src="/assets/js/lightbox.js" defer></script>
</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header class="site-header"><div class="wrap">
  <a class="site-title" href="/">Salimah Ismail</a>
  <button class="menu-toggle" aria-expanded="false" aria-controls="menu">Menu</button>
  <nav class="site-nav" id="menu" aria-label="Main">{nav}<a class="nav-contact" href="/contact/">Contact</a></nav>
</div></header>
<main id="content">
{body}
</main>
<footer class="site-footer">
  <div class="social">{social}</div>
  <div>&copy; Salimah Ismail <span class="year">{datetime.now().year}</span></div>
</footer>
</body>
</html>
"""


PAGES = []  # addresses listed in sitemap.xml


def write(path, title, description, body, image=None, published=None):
    if not path.endswith(".html"):
        PAGES.append(path)
    out = DOCS / path.strip("/") / "index.html" if path != "/" else DOCS / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(path, title, description, body, image, published), encoding="utf-8")


def head(title, subtitle=""):
    sub = f"<p>{subtitle}</p>" if subtitle else ""
    return f'<section class="page-head"><div class="wrap"><h1>{esc(title)}</h1>{sub}</div></section>'


# ---------------------------------------------------------------- home

def build_home():
    rows = "".join(
        f'<article class="post-row">'
        + (f'<img src="{m["image"]}" alt="" loading="lazy">' if m.get("image") else "<span></span>")
        + f'<div><h3><a href="/read/{m["slug"]}/">{esc(m["title"])}</a></h3><p>{fmt_date(m.get("date"))}</p></div></article>'
        for m, _ in load_folder("read")[:3])
    body = f"""
<div class="hero">
  <img src="/assets/img/73190fd0-Untitled--Twitter-Post-.png" alt="Salimah at Horseshoe Bend, Arizona">
  <section class="hero-text"><div class="wrap">
    <h1>An unabridged collection of everything Salimah.</h1>
    <p>Strategist, culture architect and creative producer<span class="wide-only">, with over a decade in operations and organizational transformation</span>.</p>
    <a class="btn phone-only" href="{ORDER}">Order the book</a>
  </div></section>
</div>
<nav class="doors" aria-label="Sections"><a href="/work/">Work</a><a href="/writing/">Writing</a><a href="/media/">Media</a></nav>
<section class="section"><div class="wrap book-feature">
  <div>
    <h2 class="big">Your Time is Here</h2>
    <p>A spiral-bound, write-in guidebook about your relationship with time, meant to be used and not just read. From $32.</p>
    <p><a class="btn" href="/your-time-is-here/">Order the book</a></p>
    <p>Free shipping, US only.</p>
  </div>
  <img src="/assets/img/book.jpg" alt="Your Time is Here book cover" loading="lazy">
</div></section>
<section class="section flush"><div class="wrap"><h2>Latest writing</h2>{rows}</div></section>
<section class="newsletter"><h2>5 on the 9</h2><p>Want to hear about new posts, and what else Salimah is up to? 5 on the 9 is her newsletter,
  with links to the latest posts on this site and updates on her other projects.</p>
  <iframe src="{SUBSTACK}/embed" title="Subscribe to 5 on the 9 on Substack" loading="lazy"></iframe></section>"""
    write("/", "Salimah Ismail", "An unabridged collection of everything Salimah: writing, podcasts, film, consulting "
          "and the book Your Time Is Here.", body)


# ---------------------------------------------------------------- work

def fold(anchor, title, body):
    return f'<details class="fold" id="{anchor}"><summary>{esc(title)}</summary><div class="prose">{body}</div></details>'


def figures(fragment):
    """(image, title, text html) for each <figure> in a captured page."""
    out = []
    for fig in re.findall(r"<figure>(.*?)</figure>", fragment, re.S):
        img = re.search(r'<img[^>]*src="([^"]+)"', fig)
        link = re.search(r'<a href="([^"]+)">\s*<img', fig)
        title = re.search(r"<h3>(.*?)</h3>", fig, re.S)
        cap = re.search(r"<figcaption>(.*?)</figcaption>", fig, re.S)
        if not (img and title and cap):
            continue
        name = title.group(1).strip()
        if link:
            name = f'<a href="{link.group(1)}">{name}</a>'
        out.append((img.group(1), name, cap.group(1).replace(title.group(0), "").strip()))
    return out


def testimonials():
    quotes = []
    body = drop_lead(load("testimonials")[1])
    for quote, who in re.findall(r"<blockquote>\s*<p>(.*?)</p>\s*</blockquote>\s*<p>(.*?)</p>", body, re.S):
        first, rest = re.match(r"(.*?[.!])(?:\s+(.*))?$", quote.strip(), re.S).groups()
        who = re.sub(r"^\s*[-—]\s*", "", who)
        quotes.append((who, f'<figure class="quote"><blockquote><p class="pull">&ldquo;{first}&rdquo;</p>'
                            f'<p>{rest or ""}</p></blockquote><figcaption>{who}</figcaption></figure>'))
    lead = ["Eddie Escobio", "John Boyle", "Laura Bolster"]
    top = [q for name in lead for who, q in quotes if who.startswith(name)]
    other = [q for _, q in quotes if q not in top]
    return ("".join(top) + f'<details class="more"><summary>Show all {len(quotes)} testimonials</summary>'
            + "".join(other) + "</details>")


def build_work():
    services = "".join(f'<div class="tile"><strong>{esc(n)}</strong><p>{esc(d)}</p></div>'
                       for n, d in json.loads((CONTENT / "services.json").read_text(encoding="utf-8")))
    examples = "".join(fold(s, load(s)[0]["title"], drop_lead(load(s)[1])) for s in SERVICES)

    projects = ""
    for m, b in sorted(load_folder("current-projects"), key=lambda x: x[0].get("order", 0)):
        name = esc(m.get("card") or m["title"])
        if m.get("link"):
            name = f'<a href="{m["link"]}">{name} &#8599;</a>'
        more = strip_chrome(b)
        more = f'<details><summary>Details</summary><div class="prose">{more}</div></details>' if more else ""
        projects += (f'<div class="tile" id="{m["slug"]}"><strong>{name}</strong>'
                     f'<p>{esc(m.get("short") or m.get("excerpt"))}</p>{more}</div>')

    roles = ""
    for m, b in load_folder("work-experience"):
        if m["slug"] == "work-experience":
            continue
        for i, (role, dates) in enumerate(m.get("rows") or [[m["title"], m.get("excerpt", "")]]):
            row = f'<b>{esc(m.get("org") or m["title"])}</b><span>{esc(role)}</span><span>{esc(dates)}</span>'
            if i == 0 and strip_chrome(b):
                roles += f'<details class="role" id="{m["slug"]}"><summary>{row}</summary><div class="prose">{strip_chrome(b)}</div></details>'
            else:
                roles += f'<div class="role"><div class="role-row">{row}</div></div>'

    # One group per heading, e.g. "High School Certifications".
    quals = drop_lead(load("qualifications")[1])
    parts = re.split(r"<h3>\s*([^<]*(?:Education|Certifications))\s*</h3>", quals)
    education = ""
    for heading, chunk in zip(parts[1::2], parts[2::2]):
        items = "".join(f'<div class="degree"><img src="{i}" alt="" loading="lazy"><div><strong>{t}</strong>{x}</div></div>'
                        for i, t, x in figures(chunk))
        education += f'<h3>{heading.strip()}</h3><div class="tiles three plain">{items}</div>'
    volunteering = "".join(f'<div class="tile"><strong>{t}</strong>{x}</div>'
                           for _, t, x in figures(drop_lead(load("volunteering")[1])))

    def section(anchor, title, inner):
        return f'<section class="section ruled" id="{anchor}"><div class="wrap"><h2>{title}</h2>{inner}</div></section>'

    body = head("Work", "Services, projects and experience.") + f"""
<div class="wrap actions"><a class="btn" href="{TIDYCAL}">Book a call</a> <a class="btn btn-soft" href="/read/salary/">See salary framework</a></div>
{section("services", "Services", f'<div class="tiles three">{services}</div><h3>Examples and case studies</h3>{examples}')}
{section("projects", "Current projects", f'<div class="tiles four">{projects}</div>')}
{section("experience", "Past roles", roles)}
{section("education", "Education and certifications", education)}
{section("volunteering", "Volunteering", f'<div class="tiles four">{volunteering}</div>')}
{section("testimonials", "Testimonials", testimonials())}
<div class="wrap"><section class="talk"><h2>Let’s talk</h2><a class="btn btn-light" href="{TIDYCAL}">Book a call</a></section></div>"""
    write("/work/", "Work — Salimah Ismail", "Services, current projects, experience, qualifications and "
          "testimonials for hiring Salimah Ismail.", body)


# ---------------------------------------------------------------- writing

FILTERS = [("Operations", "operations"), ("Health", "health"), ("Habit", "habit"), ("Creative", "creative"),
           ("Professional", "professional"), ("Comedy", "comedy"), ("Script", "script,spec script"),
           ("Coding", "coding,python"), ("Time management", "time management"), ("Decision", "decision")]


def short_date(ms):
    if not ms:
        return ""
    d = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
    return f"{d:%b} {d.day}, {d.year}"


def cats(m):
    names = [c for c in m.get("categories", []) if c.lower() not in ("article", "blog")][:3]
    return ", ".join(names).capitalize()


def build_writing():
    posts = load_folder("read")
    buttons = '<button type="button" class="chip" aria-pressed="true" data-filter="">All</button>' + "".join(
        f'<button type="button" class="chip" aria-pressed="false" data-filter="{v}">{n}</button>' for n, v in FILTERS)
    scripts = sorted((m for m, _ in posts if m.get("script")), key=lambda m: m["script"] != "Script")
    cards = "".join(
        f'<a class="tile script" href="{m.get("script_url") or "/read/" + m["slug"] + "/"}">'
        + (f'<img src="{m["image"]}" alt="" loading="lazy">' if m.get("image") else "")
        + f'<div><h3>{esc(m.get("script_title") or m["title"])}</h3>'
        f'<p>{m["script"]} &middot; {datetime.fromtimestamp(m["date"] / 1000).year}'
        + "</p></div></a>" for m in scripts)
    rows = "".join(
        f'<li data-tags="{esc("|".join(c.lower() for c in m.get("categories", [])))}" '
        f'data-text="{esc((m["title"] + " " + m.get("excerpt", "")).lower())}">'
        f'<time>{short_date(m.get("date"))}</time><a href="/read/{m["slug"]}/">{esc(m["title"])}</a>'
        f'<span>{esc(cats(m))}</span></li>' for m, _ in posts)
    body = head("Writing", f"{len(posts)} posts: essays, blogs and spec scripts.") + f"""
<section class="section"><div class="wrap">
  <label for="search">Search posts</label><input id="search" type="search" class="field">
  <div class="chips">{buttons}</div>
  <div id="scripts" class="ruled-bottom"><h2>Scripts</h2><div class="tiles four">{cards}</div></div>
  <h2>All posts</h2>
  <ul class="posts" id="posts">{rows}</ul>
  <p id="no-results" hidden>No posts match. Try another word or filter.</p>
  <p class="center"><button type="button" class="btn btn-soft" id="load-more" hidden>Load more</button></p>
</div></section>
<script src="/assets/js/writing.js" defer></script>"""
    write("/writing/", "Writing — Salimah Ismail", "Essays, blogs and spec scripts by Salimah Ismail.", body)
    build_posts(posts)


BOOK_BANNER = """<aside class="book-banner">
    <img src="/assets/img/book.jpg" alt="">
    <div><strong>Before it was a book, it was a blog post.</strong>
    <p>Posts like this one laid the groundwork for <em>Your Time Is Here</em>, a write-in guidebook for deciding what you want to do with your time and your life.</p></div>
    <a class="btn" href="/your-time-is-here/">Get the book</a>
  </aside>"""


def build_posts(posts):
    for i, (m, b) in enumerate(posts):
        newer = posts[i - 1][0] if i else None
        older = posts[i + 1][0] if i + 1 < len(posts) else None
        image = m.get("image")
        shown = image and (image.split("-", 1)[-1] in b or b.lstrip().startswith(("<img", "<figure", "<iframe")))
        header = f'<img class="post-image" src="{image}" alt="">' if image and not shown else ""
        nav = (f'<a href="/read/{older["slug"]}/">&larr; {esc(older["title"])}</a>' if older else "<span></span>")
        nav += f'<a href="/read/{newer["slug"]}/">{esc(newer["title"])} &rarr;</a>' if newer else ""
        meta = " &middot; ".join(x for x in (fmt_date(m.get("date")), esc(cats(m))) if x)
        topics = [t.lower() for t in m.get("categories", []) + m.get("tags", [])]
        banner = BOOK_BANNER if "time management" in topics else ""
        body = f"""<article class="post wrap">
  <p><a href="/writing/">&larr; All writing</a></p>
  <p class="meta">{meta}</p>
  <h1>{esc(m["title"])}</h1>
  {banner}
  {header}
  <div class="prose">{lazy(b)}</div>
  <nav class="post-nav" aria-label="More posts">{nav}</nav>
  <aside class="subscribe"><strong>Want to hear about new posts, and what else Salimah is up to?</strong>\n  <p>5 on the 9 is her newsletter, with links to the latest posts on this site and updates on her other projects.</p>\n  <a class="btn" href="{SUBSTACK}">Subscribe to 5 on the 9</a></aside>
</article>"""
        write(f'/read/{m["slug"]}/', f'{m["title"]} — Salimah Ismail', m.get("excerpt") or m["title"], body,
              image=m.get("image"), published=m.get("date"))


# ---------------------------------------------------------------- media

def opener(slug, label, image, body, play=False):
    mark = '<i aria-hidden="true">&#9654;</i>' if play else ""
    return (f'<details class="work-item" id="{slug}"><summary><span class="cover">'
            f'<img src="{image}" alt="" loading="lazy">{mark}</span><span>{esc(label)}</span></summary>'
            f'<div class="prose">{body}</div></details>')


PODCAST_PAGES = {"the-project-warrior-podcast": "/media/project-warrior/",
                 "the-sr-podcast": "/media/sr-podcast/",
                 "skit-skit-pitch": "/media/skit-skit-pitch/"}


def build_media():
    films = "".join(opener(m["slug"], m.get("card") or m["title"], m.get("image"), drop_lead(b), play=True)
                    for m, b in load_folder("watch") if m["slug"] != "watch")
    pods = ""
    for slug in ["write-7-in-7-podcast", "the-project-warrior-podcast", "the-sr-podcast", "skit-skit-pitch"]:
        m, b = load(f"listen/{slug}")
        page_url = PODCAST_PAGES.get(slug)
        if page_url:
            pods += (f'<div class="work-item" id="{slug}"><a class="cover" href="{page_url}">'
                     f'<img src="{m["image"]}" alt="" loading="lazy"></a><strong>{esc(m["title"])}</strong><br>'
                     f'<a href="{page_url}">All episodes &rarr;</a></div>')
        else:
            pods += opener(slug, m["title"], m.get("image"), strip_chrome(b))
    body = head("Media", "Things I made or things I’m in.") + f"""
<section class="section ruled" id="film"><div class="wrap"><h2>Films and videos</h2><div class="gallery">{films}</div>
<p>You can also check out films in the works through <a href="https://gopherthegold.com">my production company</a>.</p></div></section>
<section class="section ruled" id="podcasts"><div class="wrap"><h2>Podcasts</h2><div class="gallery">{pods}</div></div></section>"""
    write("/media/", "Media — Salimah Ismail", "Films, videos and podcasts.", body)
    build_warrior()
    build_sr()
    build_skit()


def episode(m, b, art=""):
    drive = re.search(r"drive\.google\.com/file/d/([\w-]+)", b)
    player = (f'<iframe class="audio" src="https://drive.google.com/file/d/{drive.group(1)}/preview" '
              f'title="{esc(m["title"])}" loading="lazy" allow="autoplay"></iframe>') if drive else ""
    text = re.sub(r"<a [^>]*(?:dropbox|drive\.google)[^>]*>.*?</a>", "", b, flags=re.S)
    text = re.sub(r"<img [^>]*>|</?fig(?:ure|caption)>", "", text)
    text = re.sub(r"<p>\s*</p>", "", text).strip()
    more = f'<details><summary>About this episode</summary><div class="prose">{text}</div></details>' if text else ""
    title = f'<h3>{esc(m["title"])}</h3>'
    if art:
        title = f'<div class="with-art"><img src="{art}" alt="" loading="lazy">{title}</div>'
    return f'<div class="episode" id="{m["slug"]}">{title}{player}{more}</div>'


def build_warrior():
    m, b = load("listen/the-project-warrior-podcast")
    intro = strip_chrome(b.split("<hr>")[0])
    intro = re.sub(r"<figure>.*?</figure>", "", intro, flags=re.S)
    credits = "".join(p for p in re.findall(r"<p>(?:(?!</p>).)*</p>", b, re.S) if "purpleplanet" in p or "zapsplat" in p)
    seasons = ""
    for n in range(1, 5):
        eps = sorted(load_folder(f"pwp-season-{n}"), key=lambda x: x[0]["slug"])
        seasons += (f'<details class="season" id="season-{n}"{" open" if n == 1 else ""}><summary>Season {n}</summary>'
                    + "".join(episode(*e) for e in eps) + "</details>")
    body = (f'<div class="wrap back"><a href="/media/">&larr; All media</a></div>'
            + head("Project Warrior", "Audio episodes, four seasons.")
            + f'<section class="section"><div class="wrap"><div class="prose">{intro}</div><h2>Episodes</h2>{seasons}'
            + f'<div class="prose small">{credits}</div></div></section>')
    write("/media/project-warrior/", "Project Warrior Podcast — Salimah Ismail", m.get("excerpt", ""), body)


def podcast_page(slug, intro, episodes, subtitle):
    m, _ = load(f"listen/{slug}")
    body = (f'<div class="wrap back"><a href="/media/">&larr; All media</a></div>'
            + head(m["title"], subtitle)
            + f'<section class="section"><div class="wrap"><div class="prose">{intro}</div>'
            + f'<h2>Episodes</h2>{episodes}</div></section>')
    write(PODCAST_PAGES[slug], f'{m["title"]} — Salimah Ismail', m.get("excerpt", "").split("\n")[0], body)


def build_sr():
    """Episodes are the Drive links in content/listen/the-sr-podcast.html; the link text is the title."""
    _, b = load("listen/the-sr-podcast")
    links = re.findall(r'<a href="(https://drive[^"]+)">(.*?)</a>', b, re.S)
    intro = "".join(p for p in re.findall(r"<p>(?:(?!</p>).)*</p>", b, re.S)
                    if "drive.google" not in p and "Check out episodes" not in p)
    eps = "".join(episode({"slug": f"episode-{n}", "title": html.unescape(t)}, f'<a href="{u}">x</a>')
                  for n, (u, t) in enumerate(links, 1))
    podcast_page("the-sr-podcast", intro, eps, "Audio episodes about High Reliability.")


def build_skit():
    """Episodes are the linked pictures in content/listen/skit-skit-pitch.html.
    Numbers come from the audio file names on Drive (there is no episode 9)."""
    _, b = load("listen/skit-skit-pitch")
    links = re.findall(r'<a href="(https://drive[^"]+)">\s*<img src="([^"]+)"', b)
    numbers = [n for n in range(1, len(links) + 2) if n != 9]
    intro = "".join(p for p in re.findall(r"<p>(?:(?!</p>).)*</p>", b, re.S))
    eps = "".join(episode({"slug": f"episode-{n}", "title": f"Episode {n}"}, f'<a href="{u}">x</a>', art)
                  for n, (u, art) in zip(numbers, links))
    podcast_page("skit-skit-pitch", intro, eps, "A silly show with old friends.")


# ---------------------------------------------------------------- about, book, contact, 404

def build_about():
    m, b = load("about")
    more = "".join(f'<a href="/work/#{a}">{n}</a>' for n, a in
                   [("Qualifications", "education"), ("Career", "experience"), ("Volunteering", "volunteering")])
    body = head("About Salimah") + f"""
<section class="section"><div class="wrap two-col">
  <div class="prose"><h3>The basics</h3>{b}</div>
  <img class="portrait" src="{m["portrait"]}" alt="Portrait of Salimah Ismail">
</div></section>
<section class="section ruled"><div class="wrap"><h2>Places Salimah has lived and visited</h2>{m["places"]}
  <iframe class="map" src="{m["map"]}" title="Map of places Salimah has lived and visited" loading="lazy"></iframe></div></section>
<section class="section ruled"><div class="wrap"><h2>More</h2><div class="more-links">{more}</div></div></section>"""
    write("/about/", "About — Salimah Ismail", m.get("excerpt", ""), body)


def build_book():
    m, b = load("your-time-is-here")
    body = f"""
<section class="section"><div class="wrap book-page">
  <img src="/assets/img/book.jpg" alt="Your Time is Here, a spiral-bound guidebook by Salimah Ismail">
  <div><h1>Your Time is Here</h1>{b}</div>
</div></section>
<section class="section ruled"><div class="wrap"><h2>As seen on TV</h2>
  <p>Check out the ABC WRIC 8News Showcase Feature on <em>Your Time is Here</em>:</p>
  <a class="tv" href="https://www.wric.com/showcase-richmond/salimah-ismail-check-out-your-time-is-here/">
  <img src="/assets/img/wric-feature.png" alt="Watch the WRIC 8News feature on Your Time is Here" loading="lazy"></a>
</div></section>"""
    write("/your-time-is-here/", "Your Time is Here — Salimah Ismail", m.get("excerpt", ""), body)


def build_contact():
    m, b = load("contact")
    body = head("Contact", "I would love to hear from you! Send a note or set up a call.") + f"""
<section class="section"><div class="wrap two-col even">
  <div>{b}</div>
  <div><div class="tidycal-embed" data-path="salimah"></div><p><a href="{TIDYCAL}">Open the calendar on TidyCal</a></p></div>
</div></section>
<script src="https://asset-tidycal.b-cdn.net/js/embed.js" async></script>
<script src="/assets/js/contact.js" defer></script>"""
    write("/contact/", "Contact — Salimah Ismail", m.get("excerpt", ""), body)


def build_404():
    body = head("Page not found", "That address has moved or never existed.") + (
        '<section class="section"><div class="wrap"><p><a class="btn" href="/">Go home</a> '
        '<a class="btn btn-soft" href="/writing/">Browse the writing</a></p></div></section>')
    (DOCS / "404.html").write_text(page("/404.html", "Page not found — Salimah Ismail", "Page not found", body),
                                   encoding="utf-8")


# ---------------------------------------------------------------- redirects

def redirects():
    """Old address -> new one. A redirect is only written once its target page exists."""
    out = {"/hire/": "/work/", "/current-projects/": "/work/#projects", "/work-experience/": "/work/#experience",
           "/qualifications/": "/work/#education", "/volunteering/": "/work/#volunteering",
           "/testimonials/": "/work/#testimonials", "/home/": "/", "/thank-you/": "/",
           "/read/": "/writing/", "/listen/": "/media/#podcasts", "/watch/": "/media/#film",
           "/cart/": "/your-time-is-here/", "/store/": "/your-time-is-here/",
           "/store/p/your-time-is-here-pre-order/": "/your-time-is-here/",
           "/store/p/book-button-pen/": "/your-time-is-here/"}
    out["/current-projects/buck-up/"] = "/work/#buck-up"
    out.update({f"/{s}/": f"/work/#{s}" for s in SERVICES})
    for folder in ("current-projects", "work-experience"):
        out.update({f"/{folder}/{p.stem}/": f"/work/#{p.stem}" for p in (CONTENT / folder).glob("*.html")
                    if p.stem != "work-experience"})
    out.update({f"/watch/{p.stem}/": f"/media/#{p.stem}" for p in (CONTENT / "watch").glob("*.html")})
    out.update({f"/listen/{p.stem}/": f"/media/#{p.stem}" for p in (CONTENT / "listen").glob("*.html")})
    out.update({f"/listen/{k}/": v for k, v in PODCAST_PAGES.items()})
    for season in range(1, 5):
        folder = f"pwp-season-{season}"
        out[f"/{folder}/"] = f"/media/project-warrior/#season-{season}"
        out.update({f"/{folder}/{p.stem}/": f"/media/project-warrior/#{p.stem}"
                    for p in (CONTENT / folder).glob("*.html")})
    # Renamed posts list their old names, so old links still work.
    for path in (CONTENT / "read").glob("*.html"):
        for old in load(f"read/{path.stem}")[0].get("aliases", []):
            if not (CONTENT / "read" / f"{old}.html").exists():
                out[f"/read/{old}/"] = f"/read/{path.stem}/"
    return out


def build_redirects():
    waiting = 0
    for old, new in redirects().items():
        target = DOCS / new.partition("#")[0].strip("/") / "index.html"
        if not target.exists():
            waiting += 1
            continue
        stub = DOCS / old.strip("/") / "index.html"
        stub.parent.mkdir(parents=True, exist_ok=True)
        stub.write_text(f'<!DOCTYPE html><meta charset="utf-8"><title>Moved</title>'
                        f'<meta http-equiv="refresh" content="0; url={new}">'
                        f'<link rel="canonical" href="https://{DOMAIN}{new.partition("#")[0]}">'
                        f'<p>This page moved to <a href="{new}">{new}</a>.</p>', encoding="utf-8")
    if waiting:
        print(f"{waiting} redirects waiting for pages that are not built yet")


def build_sitemap():
    urls = "".join(f"<url><loc>https://{DOMAIN}{html.escape(urllib.parse.quote(p, safe='/%'))}</loc></url>\n"
                   for p in sorted(set(PAGES)))
    (DOCS / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n', encoding="utf-8")
    (DOCS / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: https://{DOMAIN}/sitemap.xml\n",
                                     encoding="utf-8")


def main():
    build_home()
    build_work()
    build_writing()
    build_media()
    build_about()
    build_book()
    build_contact()
    build_404()
    build_redirects()
    build_sitemap()


if __name__ == "__main__":
    main()
