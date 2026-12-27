"""Tiny stand-in for Squarespace, used only to test migrate.py offline."""
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
P = int(sys.argv[1]); B = f"http://127.0.0.1:{P}"
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
page = lambda main: f"<html><head><title>T</title><meta name=\"description\" content=\"D\"></head><body><header>nav</header><main>{main}</main><footer>f</footer></body></html>"
HTML = {
 "/": page(f'<section><div class="section-background"><img data-src="{B}/cdn/hero.jpg" alt=""></div><h2>Hi</h2></section>'),
 "/about": page(f'<h1>About Salimah</h1><p style="white-space:pre-wrap" data-x="1">Text with <a href="https://www.salimahismail.com/read/post-a">a link</a> and <a href="\\\\hire">hire</a>.</p>'
   f'<img data-src="{B}/cdn/me+photo.jpg" data-image="{B}/cdn/me+photo.jpg" src="{B}/cdn/me+photo.jpg?format=500w" srcset="x 1w" alt="Me &amp; you">'
   f'<noscript><img src="{B}/cdn/me+photo.jpg"></noscript>'
   '<div class="sqs-video-wrapper" data-html="&lt;iframe src=&quot;https://www.youtube.com/embed/abc&quot;&gt;&lt;/iframe&gt;"></div>'
   '<form action="/x"><input name="a"></form><script>alert(1)</script>'
   f'<a href="{B}/static/resume.pdf">CV</a><a href="/store/p/your-time-is-here-pre-order">buy</a>'),
}
JSON = {
 "/read": {"collection": {"title": "Read", "typeName": "blog-basic-grid", "fullUrl": "/read", "seoData": {"seoDescription": "Writing"}},
           "items": [{"title": "Post A", "fullUrl": "/read/post-a", "publishOn": 1790859655913, "excerpt": "<p>Ex A</p>", "assetUrl": f"{B}/cdn/a.png", "categories": ["blog"]}],
           "pagination": {"nextPage": True, "nextPageUrl": "/read?offset=1"}},
 "/read?offset=1": {"items": [{"title": "Post B", "fullUrl": "/read/post-b", "publishOn": 1690859655913, "excerpt": "<p>Ex B</p>"}], "pagination": {}},
 "/read/post-a": {"collection": {"title": "Read", "fullUrl": "/read"}, "item": {"title": "Post A", "publishOn": 1790859655913, "tags": ["t1"],
   "recordTypeLabel": "text", "excerpt": "<p>Ex A</p>",
   "body": f'<div class="sqs-html-content"><p>Body A</p></div><img data-src="{B}/cdn/inbody.jpg"><div class="sqs-audio-embed" data-url="{B}/static/ep1.mp3"></div>'},
   "pagination": {"prevItem": {"fullUrl": "/read/post-b", "title": "Post B"}}},
 "/read/post-b": {"collection": {"title": "Read", "fullUrl": "/read"}, "item": {"title": "Post B", "body": None}},
}
HTML["/read/post-b"] = page("<article><h1>Post B</h1><p>From html</p></article>")
SITEMAP = "<?xml version='1.0'?><urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>" + "".join(
  f"<url><loc>https://www.salimahismail.com{p}</loc></url>" for p in ["/", "/about", "/read", "/read/post-a", "/read/post-b", "/read/category/blog", "/contact", "/store/p/x"]) + "</urlset>"
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype="text/html"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == "/sitemap.xml": return self.send(200, SITEMAP, "application/xml")
        if u.path.startswith(("/cdn/", "/static/")): return self.send(200, PNG, "image/png")
        if q.get("format") == ["json"]:
            key = u.path + (f"?offset={q['offset'][0]}" if "offset" in q else "")
            if key in JSON: return self.send(200, json.dumps(JSON[key]), "application/json")
            return self.send(200, json.dumps({"collection": {"typeName": "page"}, "mainContent": ""}), "application/json")
        if u.path in HTML: return self.send(200, HTML[u.path])
        self.send(404, "nf")
HTTPServer(("127.0.0.1", P), H).serve_forever()
