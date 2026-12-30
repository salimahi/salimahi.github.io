#!/usr/bin/env python3
"""Publish, fix, schedule or remove a blog post. No internet services, no installs.

    .\\publish "My post.docx"      new post, or replace the one with the same title
    .\\publish edit my-post-name   fix a post in Notepad
    .\\publish rename old new      change a post's web address (the old one forwards)
    .\\publish remove my-post-name take a post down

Nothing is pushed until you have seen the preview and typed y.
"""
import difflib
import functools
import html
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import webbrowser
import zipfile
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
}


class Stop(Exception):
    """A problem to explain to the person, without a traceback."""


# ---------------------------------------------------------------- Word -> HTML

def q(name):
    prefix, tag = name.split(":")
    return f"{{{NS[prefix]}}}{tag}"


def val(element, path):
    found = element.find(path, NS) if element is not None else None
    return None if found is None else found.get(q("w:val"))


def on(props, tag):
    found = props.find(f"w:{tag}", NS) if props is not None else None
    return found is not None and found.get(q("w:val")) not in ("0", "false", "none")


def unsupported(what):
    raise Stop(f"The document contains {what}, which can't be converted. "
               "Remove it (or add it afterwards with 'publish edit') and run this again.")


class Docx:
    def __init__(self, path):
        try:
            self.zip = zipfile.ZipFile(path)
            self.document = self.xml("word/document.xml")
        except (OSError, KeyError, zipfile.BadZipFile) as error:
            raise Stop(f"Could not read {path} as a Word file ({error}). Is it a .docx, and closed in Word?")
        self.rels = {r.get("Id"): r.get("Target") for r in self.xml("word/_rels/document.xml.rels", [])}
        self.styles = {}
        for style in self.xml("word/styles.xml", []):
            name = val(style, "w:name")
            if name:
                self.styles[style.get(q("w:styleId"))] = name.lower()
        self.numbering = self.xml("word/numbering.xml", None)
        self.images = []  # (placeholder, extension, bytes)

    def xml(self, name, default=KeyError):
        if default is not KeyError and name not in self.zip.namelist():
            return default
        return ElementTree.fromstring(self.zip.read(name))

    def list_kind(self, paragraph, style):
        """('ul' or 'ol', depth) for a list item, else None."""
        num = paragraph.find("w:pPr/w:numPr", NS)
        depth = int(val(num, "w:ilvl") or 0)
        number = val(num, "w:numId")
        if number not in (None, "0") and self.numbering is not None:
            for entry in self.numbering.findall("w:num", NS):
                if entry.get(q("w:numId")) != number:
                    continue
                abstract = val(entry, "w:abstractNumId")
                for a in self.numbering.findall("w:abstractNum", NS):
                    if a.get(q("w:abstractNumId")) == abstract:
                        for level in a.findall("w:lvl", NS):
                            if level.get(q("w:ilvl")) == str(depth):
                                return ("ul" if val(level, "w:numFmt") == "bullet" else "ol"), depth
            return "ul", depth
        if style.startswith("list bullet"):
            return "ul", depth
        if style.startswith("list number"):
            return "ol", depth
        return None

    def image(self, drawing):
        crop = drawing.find(".//a:srcRect", NS)
        if crop is not None and any(int(v) > 0 for v in crop.attrib.values()):
            unsupported("a cropped picture (the hidden parts would be published; in Word use Picture Format > "
                        "Compress Pictures > Delete cropped areas)")
        blip = drawing.find(".//a:blip", NS)
        if blip is None:
            unsupported("a shape, chart or diagram")
        target = self.rels.get(blip.get(q("r:embed")))
        if not target:
            unsupported("a picture that is only linked, not saved in the file")
        name = posixpath.normpath(posixpath.join("word", target)).lstrip("/")
        if target.startswith("/"):
            name = target.lstrip("/")
        extension = posixpath.splitext(name)[1].lower()
        if extension not in IMAGE_TYPES:
            unsupported(f"a {extension or 'unknown'} picture (use PNG, JPG, GIF or WebP)")
        described = drawing.find(".//wp:docPr", NS)
        alt = described.get("descr", "") if described is not None else ""
        placeholder = f"%%IMAGE{len(self.images)}%%"
        self.images.append((placeholder, extension, self.zip.read(name)))
        return f'<figure>\n<img src="{placeholder}" alt="{html.escape(" ".join(alt.split()))}">\n</figure>'

    def runs(self, element, link=None):
        """Yield ('text', format, link, text) and ('image', markup) pieces."""
        for child in element:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "r":
                props = child.find("w:rPr", NS)
                if on(props, "vanish"):
                    continue
                style = self.styles.get(val(props, "w:rStyle"), "")
                marks = tuple(m for m, yes in (
                    ("strong", on(props, "b") or style == "strong"),
                    ("em", on(props, "i") or style == "emphasis"),
                    ("s", on(props, "strike")),
                    ("sup", val(props, "w:vertAlign") == "superscript"),
                    ("sub", val(props, "w:vertAlign") == "subscript")) if yes)
                for part in child:
                    kind = part.tag.rsplit("}", 1)[-1]
                    if kind == "t":
                        yield "text", marks, link, html.escape(part.text or "", quote=False)
                    elif kind == "br" and part.get(q("w:type")) in (None, "textWrapping"):
                        yield "text", marks, link, "<br>"
                    elif kind == "cr":
                        yield "text", marks, link, "<br>"
                    elif kind == "tab":
                        yield "text", marks, link, " "
                    elif kind == "noBreakHyphen":
                        yield "text", marks, link, "\u2011"
                    elif kind == "drawing":
                        yield "image", self.image(part)
                    elif kind in ("footnoteReference", "endnoteReference"):
                        unsupported("a footnote or endnote")
                    elif kind == "instrText" and "HYPERLINK" in (part.text or ""):
                        unsupported("an old-style link (delete it and add it again with Ctrl+K)")
                    elif kind in ("sym", "object", "pict", "AlternateContent"):
                        unsupported("a symbol, text box or embedded object")
            elif tag == "hyperlink":
                target = self.rels.get(child.get(q("r:id")))
                yield from self.runs(child, target)
            elif tag in ("ins", "smartTag", "fldSimple", "customXml"):
                yield from self.runs(child, link)
            elif tag == "sdt":
                content = child.find("w:sdtContent", NS)
                if content is not None:
                    yield from self.runs(content, link)
            elif tag in ("oMath", "oMathPara"):
                unsupported("an equation")
            elif tag == "AlternateContent":
                unsupported("a text box or shape")

    def paragraphs(self, element):
        for child in element:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "p":
                yield child
            elif tag == "tbl":
                unsupported("a table")
            elif tag == "sdt":
                content = child.find("w:sdtContent", NS)
                if content is not None:
                    yield from self.paragraphs(content)
            elif tag == "customXml":
                yield from self.paragraphs(child)


def inline(pieces):
    """Join text pieces, merging neighbours that share formatting and links."""
    merged = []
    for _, marks, link, text in pieces:
        if merged and merged[-1][:2] == [marks, link]:
            merged[-1][2] += text
        else:
            merged.append([marks, link, text])
    out, index = "", 0
    while index < len(merged):
        link = merged[index][1]
        group = ""
        while index < len(merged) and merged[index][1] == link:
            marks, _, text = merged[index]
            for mark in reversed(marks):
                text = f"<{mark}>{text}</{mark}>"
            group += text
            index += 1
        out += f'<a href="{html.escape(link)}">{group}</a>' if link else group
    return out.strip()


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", markup.replace("<br>", " "))).split())


def render_lists(items):
    """items: [(kind, depth, markup)] -> nested <ul>/<ol>."""
    out, open_lists = "", []
    for kind, depth, markup in items:
        depth = min(depth, len(open_lists))
        while len(open_lists) > depth + 1:
            out += f"</li></{open_lists.pop()}>"
        if len(open_lists) == depth + 1:
            if open_lists[-1] == kind:
                out += "</li>"
            else:
                out += f"</li></{open_lists.pop()}>"
        if len(open_lists) == depth:
            out += f"<{kind}>"
            open_lists.append(kind)
        out += f"<li>{markup}"
    while open_lists:
        out += f"</li></{open_lists.pop()}>"
    return out


def convert(path):
    """Return (title or None, body HTML, images)."""
    doc = Docx(path)
    try:
        return to_html(doc)
    finally:
        doc.zip.close()  # Windows keeps the file locked otherwise


def to_html(doc):
    title, blocks, pending = None, [], []

    def flush():
        if pending:
            blocks.append(render_lists(pending))
            pending.clear()

    for paragraph in doc.paragraphs(doc.document.find("w:body", NS)):
        style = doc.styles.get(val(paragraph, "w:pPr/w:pStyle"), "")
        groups, text = [], []
        for piece in doc.runs(paragraph):
            if piece[0] == "image":
                if text:
                    groups.append(("text", inline(text)))
                    text = []
                groups.append(piece)
            else:
                text.append(piece)
        if text:
            groups.append(("text", inline(text)))
        for kind, markup in groups:
            if kind == "image":
                flush()
                blocks.append(markup)
                continue
            markup = re.sub(r"^(<br>)+|(<br>)+$", "", markup)
            if not plain(markup):
                continue
            item = doc.list_kind(paragraph, style)
            heading = re.match(r"heading (\d)", style)
            if style == "title" or (title is None and not blocks and not pending and style == "heading 1"):
                title = plain(markup)
            elif heading:
                flush()
                level = 2 if int(heading.group(1)) <= 2 else 3
                markup = re.sub(r"</?strong>", "", markup)
                blocks.append(f"<h{level}>{markup}</h{level}>")
            elif item:
                pending.append((*item, markup))
            else:
                flush()
                if style in ("quote", "intense quote"):
                    blocks.append(f"<blockquote><p>{markup}</p></blockquote>")
                else:
                    blocks.append(f"<p>{markup}</p>")
    flush()
    if not blocks:
        raise Stop("The document has no text or pictures to publish.")
    return title, "\n".join(blocks) + "\n", doc.images


# ---------------------------------------------------------------- post files

def slugify(title):
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"['\u2019]", "", text)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:80].strip("-")


def post_path(slug):
    return ROOT / "content" / "read" / f"{slug}.html"


def read_post(path):
    head, _, body = path.read_text(encoding="utf-8-sig").partition("\n")
    match = re.match(r"<!--meta (.*)-->", head.strip())
    try:
        return json.loads(match.group(1)), body
    except (AttributeError, ValueError):
        raise Stop(f"The first line of {path.name} must stay a valid <!--meta {{...}}--> line.")


def write_post(path, meta, body):
    head = f"<!--meta {json.dumps(meta, ensure_ascii=False)}-->\n"
    path.write_text(head + body, encoding="utf-8", newline="\n")


def renamed_to(slug):
    """The post that used to be called slug, if there is one."""
    for path in (ROOT / "content" / "read").glob("*.html"):
        if slug in read_post(path)[0].get("aliases", []):
            return path.stem
    return None


def relink(text, old, new):
    """Point links on this site from /read/old/ to /read/new/."""
    before = r'(href="|"script_url": "|salimahismail\.com)'
    return re.sub(before + f'/read/{re.escape(old)}(?=[/"#?])', lambda m: f"{m.group(1)}/read/{new}", text)


def parse_when(text, current):
    """'' keeps current. 'YYYY-MM-DD' means 9:00, 'YYYY-MM-DD HH:MM' that time. Returns milliseconds."""
    text = text.strip()
    if not text:
        return current
    if text.lower() == "now":
        return int(time.time() * 1000)
    for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            when = datetime.strptime(text, pattern)
        except ValueError:
            continue
        if pattern == "%Y-%m-%d":
            when = when.replace(hour=9)
        return int(when.timestamp() * 1000)
    raise ValueError(text)


def describe(ms):
    return datetime.fromtimestamp(ms / 1000).strftime("%A %B %d, %Y at %I:%M %p")


def ask(label, default=""):
    shown = f" [{default}]" if default else ""
    return input(f"{label}{shown}: ").strip() or default


def yes(label):
    return input(f"{label} (y/n): ").strip().lower() in ("y", "yes")


def ask_when(current, label):
    while True:
        print(f"\nWhen should it go live? Enter = {label}. Or type 2027-01-09, 2027-01-09 14:30, or now.")
        try:
            return parse_when(input("Go live: "), current)
        except ValueError:
            print("I didn't understand that date.")


# ---------------------------------------------------------------- git

def git(*args, check=True):
    result = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=ROOT, capture_output=True)
    if check and result.returncode:
        raise Stop(f"git {args[0]} failed:\n{result.stderr.decode(errors='replace').strip()}")
    return result


def changes():
    """[(status, path)] for uncommitted files under content/, docs/ and tools/."""
    raw = git("status", "--porcelain", "-z", "--no-renames", "--untracked-files=all",
              "--", "content", "docs", "tools").stdout.decode("utf-8")
    return [(entry[:2], entry[3:]) for entry in raw.split("\0") if entry]


def only_line_endings(path):
    old = git("show", f":{path}", check=False)
    file = ROOT / path
    if old.returncode or not file.is_file():
        return False
    return old.stdout.replace(b"\r\n", b"\n") == file.read_bytes().replace(b"\r\n", b"\n")


def tidy():
    """Restore pages whose only difference is Windows vs. Unix line endings."""
    noise = [p for status, p in changes()
             if status == " M" and p.startswith("docs/") and only_line_endings(p)]
    for start in range(0, len(noise), 50):
        git("restore", "--", *noise[start:start + 50])


def preflight():
    if git("branch", "--show-current").stdout.decode().strip() != "main":
        raise Stop("This project is not on the main branch, so publishing is off.")
    if git("diff", "--cached", "--quiet", check=False).returncode:
        raise Stop("Some changes are staged but not committed. Commit them first.")
    tidy()
    dirty = changes()
    if dirty:
        listed = "\n".join(f"  {p}" for _, p in dirty[:15])
        raise Stop(f"Commit these unfinished changes first, so they don't get published by accident:\n{listed}")
    print("Getting the latest version from GitHub...")
    git("pull", "--ff-only")


def undo(keep_assets=False, keep_content=False):
    """Put content/ and docs/ back. Only safe because preflight found them clean."""
    restore = []
    for status, path in changes():
        if path.startswith("tools/"):
            continue
        if keep_content and path.startswith("content/"):
            continue
        if keep_assets and path.startswith("docs/assets/"):
            continue
        if status == "??":
            file = ROOT / path
            file.unlink(missing_ok=True)
            if path.startswith("docs/") and not any(file.parent.iterdir()):
                file.parent.rmdir()
        else:
            restore.append(path)
    for start in range(0, len(restore), 50):
        git("restore", "--staged", "--worktree", "--", *restore[start:start + 50])


def commit_and_push(message):
    tidy()
    paths = [p for _, p in changes() if p.startswith(("content/", "docs/"))]
    if not paths:
        print("Nothing changed, so there is nothing to publish.")
        return False
    for start in range(0, len(paths), 50):
        git("add", "-A", "--", *paths[start:start + 50])
    git("commit", "-m", message)
    print("Pushing to GitHub...")
    if git("push", check=False).returncode:
        # Usually the hourly job pushed a moment ago: put our commit on top of it.
        if git("pull", "--rebase", check=False).returncode or git("push", check=False).returncode:
            git("rebase", "--abort", check=False)
            git("reset", "--keep", "HEAD~1")
            raise Stop("GitHub did not accept the push, so nothing was published. Check your connection and retry.")
    return True


# ---------------------------------------------------------------- build and preview

def run_tool(name, preview=False):
    env = {k: v for k, v in os.environ.items() if k != "PREVIEW"}
    if preview:
        env["PREVIEW"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run([sys.executable, str(ROOT / "tools" / name)], cwd=ROOT, env=env,
                            capture_output=True, text=True, errors="replace")
    if result.returncode:
        raise Stop(f"{name} reported a problem:\n{result.stdout}{result.stderr}")


def build(preview=False):
    print("Building the site...")
    run_tool("build.py", preview)
    run_tool("check.py")


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def look(page):
    handler = functools.partial(Quiet, directory=str(ROOT / "docs"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}{page}"
        print(f"\nPreview: {url}")
        webbrowser.open(url)
        return yes("Publish?")
    finally:
        server.shutdown()
        server.server_close()


def finish(slug, date, message):
    """Preview the post, and on y commit and push it."""
    future = date > time.time() * 1000
    page = ROOT / "docs" / "read" / slug
    build(preview=future)
    if not look(f"/read/{slug}/"):
        return False
    if future:
        # Throw away the preview pages and build what visitors should see today.
        undo(keep_assets=True, keep_content=True)
        if page.exists():
            shutil.rmtree(page)
        build()
    if commit_and_push(message):
        if future:
            print(f"\nScheduled. It goes live within about an hour after {describe(date)}.")
        else:
            print(f"\nPublished. In a few minutes: https://salimahismail.com/read/{slug}/")
    return True


# ---------------------------------------------------------------- commands

def categories():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "tools"))
    from build import FILTERS
    return [name for _, value in FILTERS for name in value.split(",")]


def publish(source):
    if not source.is_file():
        raise Stop(f"No file at {source}")
    if source.suffix.lower() != ".docx":
        raise Stop("That is not a .docx file. In Google Docs use File > Download > Microsoft Word.")
    found_title, body, images = convert(source)
    preflight()

    title = ask("Title", found_title or source.stem)
    slug = slugify(title)
    if not slug:
        raise Stop("The title needs at least one letter or number.")
    if not post_path(slug).exists() and renamed_to(slug):
        slug = renamed_to(slug)
    path = post_path(slug)
    old = {}
    if path.exists():
        old = read_post(path)[0]
        if not yes(f"A post called {slug} already exists. Replace its text with this document?"):
            return
    print("Categories the site can filter by: " + ", ".join(categories()))
    chosen = ask("Categories, separated by commas", ", ".join(old.get("categories", [])))
    first = next((plain(p) for p in re.findall(r"<p>(.*?)</p>", body, re.S)), "")
    if len(first) > 160:
        first = first[:157].rsplit(" ", 1)[0] + "..."
    excerpt = ask("One-line summary", old.get("excerpt") or first)
    if old:
        date = ask_when(old["date"], f"keep {describe(old['date'])}")
    else:
        date = ask_when(int(time.time() * 1000), "now")

    meta = {**old, "title": title, "date": date,
            "categories": [c.strip().lower() for c in chosen.split(",") if c.strip()],
            "excerpt": excerpt}
    try:
        folder = ROOT / "docs" / "assets" / "img"
        folder.mkdir(parents=True, exist_ok=True)
        prefix = f"{datetime.fromtimestamp(old.get('date', date) / 1000):%y%m}-{slug}"
        for number, (placeholder, extension, data) in enumerate(images, 1):
            name = f"{prefix}-{number}{extension}"
            (folder / name).write_bytes(data)
            body = body.replace(placeholder, f"/assets/img/{name}")
            if number == 1:
                meta["image"] = f"/assets/img/{name}"
            if len(data) > 2_000_000:
                print(f"Note: picture {number} is {len(data) / 1e6:.1f} MB and will load slowly.")
        write_post(path, meta, body)
        done = finish(slug, date, f"{'Update' if old else 'Add'} post: {title}")
    except BaseException:
        undo()
        raise
    if not done:
        undo()
        print("Cancelled. Nothing was published or changed.")


def existing(slug):
    slug = slug.strip("/").split("/")[-1].removesuffix(".html")
    if post_path(slug).is_file():
        return slug
    names = [p.stem for p in (ROOT / "content" / "read").glob("*.html")]
    close = difflib.get_close_matches(slug, names, 5, 0.3)
    close += [n for n in names if slug in n and n not in close]
    raise Stop(f"No post called {slug}." + ("\nDid you mean:\n  " + "\n  ".join(close[:8]) if close else ""))


def edit(slug):
    preflight()
    slug = existing(slug)
    path = post_path(slug)
    before = path.read_bytes()
    try:
        old = read_post(path)[0]
        print("Opening the post in Notepad. Keep the first line's format; the text below it is the post.")
        subprocess.Popen(["notepad.exe", str(path)])
        input("Save in Notepad, then press Enter here...")
        while True:
            try:
                meta, body = read_post(path)
                break
            except Stop as problem:
                print(problem)
                input("Fix it, save, then press Enter (Ctrl+C to give up)...")
        date = ask_when(meta.get("date", old.get("date")), f"keep {describe(meta.get('date', old.get('date')))}")
        if date != meta.get("date"):
            write_post(path, {**meta, "date": date}, body)
        if path.read_bytes() == before:
            print("Nothing changed.")
            return
        done = finish(slug, date, f"Update post: {meta.get('title', slug)}")
    except BaseException:
        keep_copy(path, before)
        undo()
        raise
    if not done:
        keep_copy(path, before)
        undo()
        print("Cancelled. Nothing was published or changed.")


def keep_copy(path, before):
    """Don't lose what was typed in Notepad when an edit is abandoned."""
    if path.is_file() and path.read_bytes() != before:
        copy = Path(tempfile.gettempdir()) / f"unpublished-{path.name}"
        copy.write_bytes(path.read_bytes())
        print(f"Your edited text is saved in {copy}")


def rename(current, wanted):
    preflight()
    current = existing(current)
    new = slugify(wanted)
    if not new:
        raise Stop("The new name needs at least one letter or number.")
    if new == current:
        raise Stop(f"The post is already called {new}. To change only its title, use: publish edit {new}")
    if post_path(new).exists() or renamed_to(new) not in (None, current):
        raise Stop(f"Another post already uses the name {new}.")
    meta, body = read_post(post_path(current))
    title = ask("Title", meta.get("title", ""))
    aliases = [a for a in meta.get("aliases", []) if a != new] + [current]
    date = meta.get("date", 0)
    try:
        write_post(post_path(new), {**meta, "title": title, "aliases": aliases}, body)
        post_path(current).unlink()
        for file in (ROOT / "content").rglob("*"):
            if file.suffix in (".html", ".json"):
                before = file.read_bytes().decode("utf-8")
                after = relink(before, current, new)
                if after != before:
                    file.write_bytes(after.encode("utf-8"))
        for name in (current, new):
            page = ROOT / "docs" / "read" / name
            if page.exists():
                shutil.rmtree(page)
        done = finish(new, date, f"Rename post: {current} to {new}")
    except BaseException:
        undo()
        raise
    if not done:
        undo()
        print("Cancelled. Nothing was published or changed.")


def remove(slug):
    preflight()
    slug = existing(slug)
    meta = read_post(post_path(slug))[0]
    title = meta.get("title", slug)
    if not yes(f'Take down "{title}"?'):
        return
    try:
        post_path(slug).unlink()
        for name in [slug, *meta.get("aliases", [])]:
            page = ROOT / "docs" / "read" / name
            if page.exists() and not post_path(name).exists():
                shutil.rmtree(page)
        build()
        done = look("/writing/")
        if done and commit_and_push(f"Remove post: {title}"):
            print("\nRemoved. It disappears from the site in a few minutes.")
    except BaseException:
        undo()
        raise
    if not done:
        undo()
        print("Cancelled. Nothing was changed.")


def main(argv):
    try:
        if len(argv) == 2 and argv[0] == "edit":
            edit(argv[1])
        elif len(argv) == 3 and argv[0] == "rename":
            rename(argv[1], argv[2])
        elif len(argv) == 2 and argv[0] == "remove":
            remove(argv[1])
        elif len(argv) == 1 and argv[0] not in ("edit", "rename", "remove", "-h", "--help"):
            publish(Path(argv[0]).resolve())
        else:
            print(__doc__)
            return 1
    except Stop as problem:
        print(f"\n{problem}")
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
