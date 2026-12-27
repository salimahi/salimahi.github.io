#!/usr/bin/env python3
"""One-time capture of the Squarespace site into content/ (run before cancelling).

content/<address>.html holds a one-line JSON header and a clean HTML fragment.
The raw Squarespace responses are saved next to the project, not inside it.
"""
import json
import re
from html.parser import HTMLParser
from html import escape

import migrate as m

CONTENT = m.ROOT / "content"
RAW = m.ROOT.parent / "personal-website-squarespace-raw"

KEEP = {"h1", "h2", "h3", "h4", "h5", "p", "ul", "ol", "li", "a", "img", "blockquote", "em", "strong", "b", "i",
        "u", "s", "br", "hr", "iframe", "video", "audio", "source", "pre", "code", "table", "thead", "tbody",
        "tr", "td", "th", "figure", "figcaption", "sup", "sub"}
ATTRS = {"a": {"href"}, "img": {"src", "alt"}, "iframe": {"src", "title", "allow", "allowfullscreen", "referrerpolicy"},
         "video": {"src", "poster", "controls", "playsinline", "preload"}, "audio": {"src", "controls", "preload"},
         "source": {"src", "type"}, "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"}}
VOID = {"img", "br", "hr", "source"}
DROP = {"script", "style", "noscript", "svg", "button", "form", "select", "textarea"}


class Cleaner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in DROP:
            self.skip += 1
        if self.skip:
            return
        if tag == "div":
            cls = dict(attrs).get("class") or ""
            self.out.append("\n")
            if "sqs-block-button" in cls:
                self.out.append(" ")
        if tag not in KEEP:
            return
        kept = "".join(f" {k}" if v is None else f' {k}="{escape(v)}"'
                       for k, v in attrs if k in ATTRS.get(tag, ()))
        self.out.append(f"<{tag}{kept}>")

    def handle_endtag(self, tag):
        if tag in DROP:
            self.skip = max(0, self.skip - 1)
            return
        if not self.skip and tag in KEEP and tag not in VOID:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(escape(data, quote=False))


def tidy(fragment):
    c = Cleaner()
    c.feed(fragment)
    s = "".join(c.out).replace("\xa0", " ")
    for _ in range(3):
        s = re.sub(r"<(p|h\d|em|strong|a|li|ul|figure|blockquote)(?: [^>]*)?>\s*(?:<br>\s*)*</\1>", "", s)
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\s*\n\s*", "\n", s).strip()


def save(path, meta, body):
    out = CONTENT / ((path.strip("/") or "index") + ".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"<!--meta {json.dumps(meta, ensure_ascii=False)}-->\n{body}\n", encoding="utf-8")


def raw(path, ext, text):
    out = RAW / ((path.strip("/") or "index") + ext)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")


def main():
    if CONTENT.exists():
        raise SystemExit("content/ already exists. Re-running would overwrite your edits.")
    paths = m.sitemap_paths()
    raw("/sitemap", ".json", json.dumps(paths))
    problems = []
    for path in paths:
        if re.search(r"/(category|tag)/", path) or path.startswith("/store") or path == "/cart":
            continue
        try:
            j = m.get_json(path)
            doc = m.fetch(m.BASE + path)
            raw(path, ".json", json.dumps(j))
            raw(path, ".page.html", doc)
            notes = []
            it = (j or {}).get("item")
            if it and it.get("body"):
                img = m.local_asset(it["assetUrl"]) if it.get("assetUrl") else ""
                sc = it.get("structuredContent") or {}
                meta = {"title": it.get("title", ""), "date": it.get("publishOn") or it.get("addedOn") or 0,
                        "categories": it.get("categories") or [], "tags": it.get("tags") or [],
                        "excerpt": m.strip_tags(it.get("excerpt")), "image": img,
                        "featured": bool(it.get("starred"))}
                body = tidy(m.clean_html(it["body"], notes))
            else:
                meta = {"title": re.split(r" [—|] ", m.doc_title(doc))[0], "excerpt": m.meta(doc, "description")}
                if it:
                    meta.update(date=it.get("publishOn") or 0, categories=it.get("categories") or [],
                                image=m.local_asset(it["assetUrl"]) if it.get("assetUrl") else "")
                body = tidy(m.clean_html(m.main_html(doc), notes))
            save(path, meta, body)
            if notes:
                problems.append(f"{path}: {'; '.join(notes)}")
            print(path)
        except Exception as e:
            problems.append(f"{path}: {e!r}")
    print("PROBLEMS", problems, "FAILED ASSETS", m.failed_assets)


if __name__ == "__main__":
    main()
