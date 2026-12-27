"""Guard (user decision 2026-12-18): a note has no pictures, whatever brings one.

There never was an "insert picture", but Qt's editor takes an <img> out of any
HTML: pasted from a web page, imported, loaded. It opened the file behind it by
itself (K-180, K-186, K-187, K-194, K-195) and drew a grey broken frame for a web
picture (O-53). Now every picture goes on the way in, the text around it stays.
"""
import sys, os, json, base64, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)


from PyQt6.QtCore import Qt, QMimeData, QUrl
from PyQt6.QtGui import QImage, QColor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

PIC = os.path.join(_SB, "slika.png")
im = QImage(40, 40, QImage.Format.Format_RGB32); im.fill(QColor("#ff0000")); im.save(PIC)
DATA = "data:image/png;base64," + base64.b64encode(open(PIC, "rb").read()).decode()
SVG = "data:image/svg+xml;base64," + base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" fill="#ff0000"/></svg>').decode()
WEB = "https://example.invalid/x.png"
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
K, CT = Qt.Key, Qt.KeyboardModifier.ControlModifier

def pump():
    for _ in range(4): app.processEvents()
def new(text=""):
    for old in list(app.notes.values())[:-10]:      # ACTIVE_LIMIT: a question nobody answers here
        app._close_note_widget(old); del app.notes[old.note_id]
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    if text: QTest.keyClicks(n.text_edit, text)
    return n, n.text_edit
def mime(html=None, text=None, md=None, image=None):
    m = QMimeData()
    if text is not None: m.setText(text)
    if html is not None: m.setHtml(html)
    if md is not None: m.setData("text/markdown", md.encode())
    if image is not None: m.setImageData(image)
    return m
def paste(te, m):
    app.clipboard().setMimeData(m); QTest.keyClick(te, K.Key_V, CT); pump()
def clean(n):
    h = n.text_edit.toHtml()
    return not any(w in h for w in ("<img", "background-image", "background=", "slika.png", "example.invalid", "data:")) \
        and "\ufffc" not in n.text_edit.toPlainText()
def red(n):
    g = n.grab().toImage()
    return sum(g.pixelColor(x, y).name() == "#ff0000" for x in range(0, g.width(), 3) for y in range(0, g.height(), 3))
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data()))).text_edit.toPlainText()

# ── every kind of picture, pasted ────────────────────────────────────────────
for label, src in (("a local file", PIC), ("file://", "file://" + PIC), ("inside the HTML", DATA), ("an SVG", SVG),
                   ("from the web", WEB), ("missing", _SB + "/nema.png")):
    for style in ("", ' width="90" height="90"', ' style="float:left"'):
        n, te = new(); paste(te, mime(f'<p>a <b>b</b><img src="{src}" alt="opis"{style}>c</p><p>d</p>'))
        check(f"pasted, {label}{style}: the picture goes, the text stays",
              clean(n) and red(n) == 0 and te.toPlainText() == "a bc\nd", (te.toPlainText(), te.toHtml()[-300:]))
n, te = new("prije "); paste(te, mime(f'<p>x<img src="{DATA}"></p>'))
QTest.keyClicks(te, "nastavak")
check("typing goes on as text after it", te.toPlainText() == "prije xnastavak" and again(n) == "prije xnastavak",
      (te.toPlainText(), again(n)))
te.undo(); te.undo(); pump()
check("Ctrl+Z takes the paste back", te.toPlainText() == "prije ", te.toPlainText())
te.redo(); pump()
check("…and Ctrl+Y brings no picture", te.toPlainText() == "prije x" and clean(n), te.toPlainText())
n, te = new(); paste(te, mime(f'<ul><li>jedan<img src="{DATA}"></li><li><img src="{DATA}">dva</li></ul>'))
check("in a list: the items stay items", clean(n) and te.toPlainText().split() == ["jedan", "dva"]
      and te.document().lastBlock().textList() is not None, te.toPlainText())
n, te = new(); te.insertFromMimeData(mime(md=f"a ![opis]({PIC}) b")); pump()
check("Markdown", clean(n) and te.toPlainText().split() == ["a", "b"], te.toPlainText())

# ── a picture as a background ────────────────────────────────────────────────
for label, h in (("a table", f'<table background="{PIC}"><tr><td>tekst</td></tr></table>'),
                 ("a cell", f'<table><tr><td background="{DATA}">tekst</td></tr></table>'),
                 ("the page", f'<body background="{PIC}"><p>tekst</p></body>'),
                 ("a paragraph", f'<p style="background-image:url({PIC})">tekst</p>'),
                 ("some text", f'<p>a <span style="background-image:url({PIC})">tekst</span></p>'),
                 ("code", f'<pre style="background-image:url({PIC})">tekst</pre>')):
    n, te = new(); paste(te, mime(h))
    check(f"a background, {label}: gone, the text stays", clean(n) and red(n) == 0 and "tekst" in te.toPlainText(), te.toHtml()[-400:])

# ── nothing BUT a picture ("Copy image" in a browser) ────────────────────────
for label, m in (("HTML", mime(f'<img src="{WEB}">')), ("HTML and the picture", mime(f'<meta charset="utf-8"><img src="{WEB}">', image=im)),
                 ("a screenshot", mime(image=im))):
    n, te = new("vazno"); te.selectAll(); before = te.toHtml(); paste(te, m)
    check(f"only a picture ({label}): nothing happens, the selected text is not lost", te.toHtml() == before, te.toPlainText())
n, te = new("kod"); paste(te, mime(f'<p>a</p>', text="a")); check("setup: an ordinary paste still works", te.toPlainText() == "koda")

n, te = new("a"); paste(te, mime('<span>&nbsp;</span>')); check("a copied space is no picture: it is pasted", len(te.toPlainText()) == 2, repr(te.toPlainText()))
for h in (f'<table><tr><td background="{PIC}"></td><td>tekst</td></tr></table>',
          f'<table><tr><td><table background="{PIC}"><tr><td background="{PIC}">tekst</td></tr></table></td></tr></table>',
          f'<table><tr style="background-image:url({PIC})"><td>tekst</td></tr></table>'):
    m = StickyNote(app, "t", {"id": "t", "content": h, "content_type": "html"})
    check(f"a background loaded from a file: {h[:45]}…", clean(m) and "tekst" in m.text_edit.toPlainText(), m.text_edit.toHtml()[-400:])

# ── a saved, imported or restored note ───────────────────────────────────────
OLD = f'<p>prije <img src="{DATA}"> poslije</p><table background="{PIC}"><tr><td>celija</td></tr></table>'
n = StickyNote(app, "stara", {"id": "stara", "content": OLD, "content_type": "html"}); n.show(); pump()
t = n.text_edit.toPlainText()
check("loading: the picture goes, the text stays", clean(n) and red(n) == 0 and all(w in t for w in ("prije", "poslije", "celija")), t)
check("…and it is no undo step", not n.text_edit.document().isUndoAvailable())
check("…the saved note holds it no more", "<img" not in n.get_data()["content"] and "background" not in n.get_data()["content"].split("<body", 1)[1].replace("background-color", ""))

n = StickyNote(app, "boja", {"id": "boja", "content": f'<table><tr><td background="{PIC}" bgcolor="#00ff00">tekst</td></tr></table>', "content_type": "html"})
check("a plain colour under a background picture stays", clean(n) and "#00ff00" in n.text_edit.toHtml(), n.text_edit.toHtml()[-400:])

# ── a picture FILE is still a link ───────────────────────────────────────────
n, te = new(); m = QMimeData(); m.setUrls([QUrl.fromLocalFile(PIC)]); paste(te, m)
check("a picture file copied in Files comes as a link to it", te.toPlainText() == "slika.png" and PIC in te.toHtml())

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
