"""Run with: py -m unittest discover -s tools/tests -p "test_*.py" """
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import publish  # noqa: E402

XMLNS = " ".join(f'xmlns:{k}="{v}"' for k, v in publish.NS.items())


def p(text, style="", extra=""):
    props = f'<w:pPr>{f"<w:pStyle w:val=\"{style}\"/>" if style else ""}{extra}</w:pPr>'
    return f"<w:p>{props}{text}</w:p>"


def r(text, props=""):
    return f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r>'


def num(n, depth=0):
    return f'<w:numPr><w:ilvl w:val="{depth}"/><w:numId w:val="{n}"/></w:numPr>'


def picture(crop=""):
    return (f'<w:r><w:drawing><wp:inline><wp:docPr id="1" name="x" descr="A &quot;cat&quot;"/>'
            f'<a:blip r:embed="img"/>{crop}</wp:inline></w:drawing></w:r>')


def make(folder, body, media="media/image1.png"):
    styles = "".join(f'<w:style w:styleId="{i}"><w:name w:val="{n}"/></w:style>' for i, n in
                     [("Title", "Title"), ("H1", "heading 1"), ("H3", "heading 3"), ("Q", "Quote")])
    levels = "".join(
        f'<w:abstractNum w:abstractNumId="{i}">' + "".join(
            f'<w:lvl w:ilvl="{d}"><w:numFmt w:val="{fmt}"/></w:lvl>' for d in (0, 1)) + "</w:abstractNum>"
        f'<w:num w:numId="{i}"><w:abstractNumId w:val="{i}"/></w:num>' for i, fmt in ((1, "bullet"), (2, "decimal")))
    rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="img" Target="{media}"/>'
            '<Relationship Id="link" Target="https://example.com/?a=1&amp;b=2" TargetMode="External"/></Relationships>')
    path = Path(folder) / "post.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {XMLNS}><w:body>{body}</w:body></w:document>")
        z.writestr("word/styles.xml", f"<w:styles {XMLNS}>{styles}</w:styles>")
        z.writestr("word/numbering.xml", f"<w:numbering {XMLNS}>{levels}</w:numbering>")
        z.writestr("word/_rels/document.xml.rels", rels)
        z.writestr("word/" + media, b"picture")
    return path


class Convert(unittest.TestCase):
    def convert(self, body, **kw):
        with tempfile.TemporaryDirectory() as folder:
            return publish.convert(make(folder, body, **kw))

    def test_everything_supported(self):
        title, body, images = self.convert(
            p(r("My Title"), "Title")
            + p(r("Plain ") + r("bo", "<w:b/>") + r("ld", "<w:b/>") + r(" &amp; ") + r("slanted", "<w:i/>")
                + f'<w:hyperlink r:id="link">{r("a link")}</w:hyperlink>')
            + p(r("line one") + "<w:r><w:br/></w:r>" + r("line two"))
            + p(r("Big"), "H1") + p(r("Small"), "H3") + p(r("Said"), "Q")
            + p(r("dot"), extra=num(1)) + p(r("inner"), extra=num(1, 1)) + p(r("first"), extra=num(2))
            + p(picture()) + p(""))
        self.assertEqual(title, "My Title")
        self.assertEqual(body.splitlines(), [
            '<p>Plain <strong>bold</strong> &amp; <em>slanted</em><a href="https://example.com/?a=1&amp;b=2">a link</a></p>',
            "<p>line one<br>line two</p>", "<h2>Big</h2>", "<h3>Small</h3>",
            "<blockquote><p>Said</p></blockquote>",
            "<ul><li>dot<ul><li>inner</li></ul></li></ul><ol><li>first</li></ol>",
            "<figure>", '<img src="%%IMAGE0%%" alt="A &quot;cat&quot;">', "</figure>"])
        self.assertEqual(images, [("%%IMAGE0%%", ".png", b"picture")])

    def test_leading_heading_is_the_title(self):
        title, body, _ = self.convert(p(r("Heading title"), "H1") + p(r("Text")))
        self.assertEqual((title, body), ("Heading title", "<p>Text</p>\n"))

    def test_refuses_what_it_would_lose(self):
        for body in ("<w:tbl/>" + p(r("x")),
                     p('<w:r><w:footnoteReference w:id="1"/></w:r>'),
                     p(picture('<a:srcRect l="500"/>'))):
            with self.assertRaises(publish.Stop):
                self.convert(body)
        with self.assertRaises(publish.Stop):
            self.convert(p(picture()), media="media/image1.emf")


class Helpers(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(publish.slugify("I left you and it’s your fault!"), "i-left-you-and-its-your-fault")

    def test_relink(self):
        text = ('<a href="/read/a/">x</a> <a href="https://www.salimahismail.com/read/a#top">y</a> '
                '<a href="/read/a-longer/">z</a> <a href="https://example.com/read/a/">other site</a>')
        self.assertEqual(publish.relink(text, "a", "b"),
                         text.replace('"/read/a/', '"/read/b/', 1).replace("com/read/a#", "com/read/b#"))

    def test_when(self):
        self.assertEqual(publish.parse_when("", 5), 5)
        self.assertEqual(publish.parse_when("2027-01-09", 5), int(datetime(2027, 1, 9, 9).timestamp() * 1000))
        self.assertEqual(publish.parse_when("2027-01-09 14:30", 5),
                         int(datetime(2027, 1, 9, 14, 30).timestamp() * 1000))
        with self.assertRaises(ValueError):
            publish.parse_when("next week", 5)


if __name__ == "__main__":
    unittest.main()
