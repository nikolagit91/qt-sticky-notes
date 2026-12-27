"""Guard (review 2026-12 K-180, K-183, K-186): a note's HTML can't make the app
read a file. (That no picture stays in a note: test_no_pictures.)

Qt opens the local file behind an <img>, a background or an @import itself. HTML
comes from outside — a web page decides what "copy" puts on the clipboard, an
import file can hold anything — and a pipe froze the app for good, /dev/zero ate
all the memory. The same through a link's tooltip: an address that LOOKS like
HTML was drawn as HTML, so hovering it read the file (K-183).

Every pipe here has a writer behind it, so the old code doesn't hang this test:
a read ends, and the writer counts it.
"""
import sys, os, json, tempfile, atexit, shutil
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


import subprocess, time
from PyQt6.QtWidgets import QMessageBox, QFileDialog, QApplication, QToolTip
from PyQt6.QtCore import Qt, QMimeData, QPoint, QPointF, QEvent
from PyQt6.QtGui import QHelpEvent, QMouseEvent, QTextDocument
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
from sticky_notes.search import note_search_text
from sticky_notes import safe_doc

PIPE, COUNT = os.path.join(_SB, "cijev"), os.path.join(_SB, "broj")
os.mkfifo(PIPE); open(COUNT, "w").close()
# The pause lets the reader see the end before the pipe is filled again.
writer = subprocess.Popen(["sh", "-c", 'while :; do echo x > "$0" && echo r >> "$1"; sleep 0.1; done', PIPE, COUNT])
atexit.register(writer.kill)
def reads():
    time.sleep(0.15)                    # the writer notes a read a moment later
    n = os.path.getsize(COUNT); open(COUNT, "w").close(); return n // 2
open(PIPE).read()
check("setup: the writer counts a read", reads() == 1)

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
def pump():
    for _ in range(5): app.processEvents()
def html(h):
    m = QMimeData(); m.setHtml(h); return m
IMG = f'<p>prije<img src="{PIPE}">poslije</p>'
CSS = f'<style>@import url("file://{PIPE}");</style><p>tekst</p>'
BACK = f'<body background="file://{PIPE}"><table background="file://{PIPE}"><tr><td background="file://{PIPE}">celija</td></tr></table></body>'

def note(content=""):
    for old in list(app.notes.values())[:-20]:      # ACTIVE_LIMIT: a question nobody answers here
        app._close_note_widget(old); del app.notes[old.note_id]
    n = app.create_new_note(); n.show()
    if content: n.text_edit.insertFromMimeData(html(content))
    pump(); return n

# ── paste ────────────────────────────────────────────────────────────────────
for label, h in (("a picture (path)", IMG), ("a picture (file://)", IMG.replace(PIPE, "file://" + PIPE)),
                 ("a picture (FILE://, %-coded)", IMG.replace(PIPE, "FILE://" + PIPE.replace("cijev", "c%69jev"))),
                 ("@import", CSS), ("a background", BACK)):
    n = note(h)
    check(f"K-180 paste: {label} — the pipe is not read", reads() == 0)
    check(f"…the text arrived ({label})", any(w in n.text_edit.toPlainText() for w in ("poslije", "tekst", "celija")))
md = QMimeData(); md.setData("text/markdown", f"prije ![x]({PIPE}) poslije".encode())
n = app.create_new_note(); n.show(); n.text_edit.insertFromMimeData(md); pump()
check("K-180 paste: a picture in Markdown", reads() == 0)
check("…and it is not kept", "<img" not in n.text_edit.toHtml())

# ── everything that can be done with such a note afterwards ──────────────────
for label, h in (("a background", BACK), ("a picture", IMG)):
    n = note(h)
    reads()
    for fmt in ("pdf", "odt", "png", "txt"):
        p = os.path.join(_SB, "a." + fmt)
        if os.path.exists(p): os.remove(p)
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (p, ""))
        n._export_as(fmt)
        check(f"K-180 export {fmt}, {label}: not read, file written", reads() == 0 and os.path.getsize(p) > 0)
    n.text_edit.selectAll()
    md = n.text_edit.createMimeDataFromSelection()
    for f in md.formats(): md.data(f)
    check(f"K-180 copy, {label}", reads() == 0)
check("the picture is gone from the note (nothing left to read later)",
      "<img" not in n.text_edit.toHtml() and n.text_edit.toPlainText() == "prijeposlije",
      n.text_edit.toPlainText())
n.text_edit.undo(); pump()
check("one Ctrl+Z takes the whole paste back", n.text_edit.toPlainText() == "", n.text_edit.toPlainText())
n.text_edit.redo(); pump()
check("…and Ctrl+Y brings it again, still not reading", n.text_edit.toPlainText() == "prijeposlije" and reads() == 0)

n = note(f'<p>a<img src="{PIPE}">b<b>c</b><img src="file://{PIPE}">d</p><p>e<img src="{PIPE}">f</p>')
check("several pictures: all of them go, and nothing else", n.text_edit.toPlainText() == "abcd\nef", n.text_edit.toPlainText())

# ── loading a saved / imported / trashed record ──────────────────────────────
for label, h in (("a picture", IMG), ("@import", CSS), ("a background", BACK)):
    imp = os.path.join(_SB, "u.json")
    json.dump([{"content": h, "content_type": "html"}], open(imp, "w"))
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (imp, ""))
    app._import_notes(None); pump()
    check(f"K-180 import: {label}", reads() == 0)
    check(f"…no picture left in the note ({label})", "<img" not in list(app.notes.values())[-1].text_edit.toHtml())
    note_search_text({"content": h, "title": ""}, None)
    check(f"K-180 search in Trash/Archive: {label}", reads() == 0)

# ── ways around the check (K-186) ────────────────────────────────────────────
import base64
def data(svg): return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="40" height="40"'
RECT = '<rect width="40" height="40" fill="#ff0000"/>'
def inner(p): return f'<svg {NS}>{RECT}<image width="9" height="9" xlink:href="{p}"/></svg>'
SVGS = {"a picture in it": inner(PIPE),
        "no namespace": f'<svg width="40" height="40">{RECT}<image width="9" height="9" xlink:href="{PIPE}"/></svg>',
        "a style sheet": f'<?xml version="1.0"?><?xml-stylesheet type="text/css" href="{PIPE}"?><svg {NS}>{RECT}</svg>',
        "through an entity": f'<!DOCTYPE svg [<!ENTITY p "{PIPE}">]><svg {NS}>{RECT}<image width="9" height="9" xlink:href="&p;"/></svg>',
        "an SVG in an SVG": inner(data(inner(PIPE)))}
for label, svg in SVGS.items():
    f = os.path.join(_SB, "zla.svg"); open(f, "w").write(svg)
    g = os.path.join(_SB, "zla.dat"); open(g, "w").write(svg)
    for where, src in (("data:", data(svg)), ("a file", f), ("a file without .svg", g)):
        n = note(f'<p>a<img src="{src}">b</p>'); n.grab()
        check(f"K-186 SVG, {label} ({where}): the pipe is not read, the picture goes",
              reads() == 0 and "<img" not in n.text_edit.toHtml() and n.text_edit.toPlainText() == "ab")
    h = f'<table background="{data(svg)}"><tr><td>celija</td></tr></table>'
    n = note(h); n.grab(); note_search_text({"content": h}, None)
    for fmt in ("pdf", "odt"):
        p = os.path.join(_SB, "b." + fmt)
        if os.path.exists(p): os.remove(p)
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (p, "")); n._export_as(fmt)
    check(f"K-186 SVG as a background, {label}: the pipe is not read", reads() == 0)
import gzip
f = os.path.join(_SB, "zla.svgz"); open(f, "wb").write(gzip.compress(SVGS["a picture in it"].encode()))
n = note(f'<p>a<img src="{f}">b</p>'); n.grab()
check("K-186 a packed SVG", reads() == 0 and "<img" not in n.text_edit.toHtml())
for form in ("file:// " + PIPE, PIPE + "%00", "file://%00" + PIPE, PIPE + "\0"):
    for label, h in (("a picture", f'<p>a<img src="{form}">b</p>'), ("a background", f'<body background="{form}">tekst</body>'),
                     ("@import", f'<style>@import "{form}";</style><p>tekst</p>'),
                     ("a style sheet", f'<link rel="stylesheet" type="text/css" href="{form}"><p>tekst</p>')):
        n = note(h); n.grab(); note_search_text({"content": h}, None)
        check(f"K-186 the form {form.replace(_SB, '…')!r}, {label}: not read", reads() == 0)

# ── a style sheet and an ordinary file are not read either ───────────────────
f = os.path.join(_SB, "stil.css"); open(f, "w").write("p { color: #ff0000 }")
d = safe_doc.SafeDocument(); d.setHtml(f'<style>@import url("{f}");</style><p>tekst</p>')
check("a style sheet from a file is not applied", "#ff0000" not in d.toHtml() and d.toPlainText() == "tekst", d.toHtml())
junk = os.path.join(_SB, "knjiznica.so"); open(junk, "wb").write(b"x" * 3_000_000)
from PyQt6.QtCore import QUrl
n = note(f'<p>a<img src="{junk}">b</p>')
for who, doc in (("a note", n.text_edit.document()), ("a document for reading", d)):
    r = doc.resource(2, QUrl(junk))
    check(f"K-194: {who} keeps nothing of a file", r is not None and len(r) <= 1, type(r).__name__)

# ── a link's tooltip (K-183) ─────────────────────────────────────────────────
def hover(href, text="veza"):
    n = app.create_new_note(); n.show(); pump()
    te = n.text_edit
    m = QMimeData(); m.setHtml(f'<a href="{href.replace("<", "&lt;").replace(chr(34), "&quot;")}">{text}</a>')
    te.insertFromMimeData(m); pump()
    pos = te.cursorRect(te.document().firstBlock().length() and te.textCursor()).center() - QPoint(8, 0)
    vp = te.viewport(); g = vp.mapToGlobal(pos)
    app.sendEvent(vp, QMouseEvent(QEvent.Type.MouseMove, QPointF(pos), QPointF(g), Qt.MouseButton.NoButton,
                                  Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    tip = vp.toolTip()
    app.sendEvent(vp, QHelpEvent(QEvent.Type.ToolTip, pos, g)); pump()
    QToolTip.hideText(); pump()
    return tip
def drawn(tip):                         # the text the tooltip shows
    if "<" not in tip and "&lt;" not in tip: return tip      # Qt draws it as plain text
    d = QTextDocument(); d.setHtml(tip); return d.toPlainText()
bad = f'http://x/<img src="{PIPE}">'
tip = hover(bad)
check("setup: the pointer is over the link", tip != "")
check("K-183: hovering a link whose address looks like HTML reads nothing", reads() == 0)
check("K-183: …and shows the address itself", drawn(tip) == bad, drawn(tip))
tip = hover("https://banka.hr/?a=1&amp;b=2")
check("an ordinary address: as it is", tip == "https://banka.hr/?a=1&b=2", tip)
tip = hover("http://x/a&amp;lt;b")
check("an address with &lt; in it is shown as it is too", drawn(tip) == "http://x/a&lt;b", (tip, drawn(tip)))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
