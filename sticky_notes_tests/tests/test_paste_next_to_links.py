"""Pasting next to links and between them (review 2026-12 T46).

A paste never lands INSIDE a link (it goes to the link's end), never becomes
part of one, and pasted links get the app's look by kind: web blue, folder
amber, file violet, always underlined.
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

from PyQt6.QtCore import QMimeData, QUrl, Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from sticky_notes.app import StickyNotesApp
from sticky_notes.theme import LINK_COLORS

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
n = app.create_new_note(); n.show(); te = n.text_edit; te.setFocus()
A, B = "https://a.example/", "https://b.example/"

def mime(text=None, html=None, urls=None):
    m = QMimeData()
    if html is not None: m.setHtml(html)
    if text is not None: m.setText(text)
    if urls is not None: m.setUrls(urls)
    return m
def start(html, caret):
    te.clear(); te.setCurrentCharFormat(type(te.currentCharFormat())())
    te.insertFromMimeData(mime(html=html))
    c = te.textCursor(); c.setPosition(caret); te.setTextCursor(c); QApplication.processEvents()
def runs():
    """[(text, href, underlined, colour)] along the note, equal neighbours joined."""
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment().charFormat()
            key = (f.anchorHref() if f.isAnchor() else "", f.fontUnderline())
            if out and out[-1][1:3] == key and out[-1][4] == b.blockNumber():
                out[-1][0] += it.fragment().text()
            else:
                out.append([it.fragment().text(), *key, f.foreground().color().name(), b.blockNumber()])
            it += 1
        b = b.next()
    return out
def fragments():
    b = te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            yield it.fragment(); it += 1
        b = b.next()
short = lambda: [(t, h) for t, h, *_ in runs()]

LINK = f'<p>x<a href="{A}">abcd</a>y</p>'
for caret, want, where in ((1, [("xN", ""), ("abcd", A), ("y", "")], "right before a link → before it"),
                           (2, [("x", ""), ("abcd", A), ("Ny", "")], "after its first letter → behind the link"),
                           (4, [("x", ""), ("abcd", A), ("Ny", "")], "before its last letter → behind the link"),
                           (5, [("x", ""), ("abcd", A), ("Ny", "")], "right after a link → behind it")):
    start(LINK, caret); te.insertFromMimeData(mime("N"))
    check(f"text pasted {where}", short() == want, short())
    plain = [r for r in runs() if not r[1]]
    check("…and is not underlined", not any(r[2] for r in plain), runs())
start(f'<p><a href="{A}">aaa</a><a href="{B}">bbb</a></p>', 3)
te.insertFromMimeData(mime("N"))
check("between two links that touch → between them", short() == [("aaa", A), ("N", ""), ("bbb", B)], short())

# Links by kind, and what is typed after them.
d = os.path.join(_SB, "mapa"); f = os.path.join(_SB, "dat.txt"); os.makedirs(d); open(f, "w").close()
start(LINK, 5)
te.insertFromMimeData(mime(urls=[QUrl.fromLocalFile(d), QUrl.fromLocalFile(f), QUrl("https://c.example/")]))
QTest.keyClicks(te, "z"); QApplication.processEvents()
got = {t: (h, u, c) for t, h, u, c, _ in runs()}
check("a folder link is amber and underlined", got.get("mapa", ())[1:] == (True, LINK_COLORS["folder"][0]), got)
check("a file link is violet and underlined", got.get("dat.txt", ())[1:] == (True, LINK_COLORS["file"][0]), got)
check("a web link is blue and underlined", got.get("https://c.example/", ())[1:] == (True, LINK_COLORS["web"][0]), got)
check("text typed after them is no link and not underlined",
      any(t.startswith("z") and not h and not u for t, h, u, *_ in runs()), runs())
check("…not even an empty one (K-141)", not any(
    it.charFormat().isAnchor() and not it.charFormat().anchorHref() for it in fragments()), runs())
check("the lines between are no link either", not any(
    b.charFormat().isAnchor() for b in
    (te.document().findBlockByNumber(i) for i in range(te.document().blockCount()))))

# A link from a web page takes the app's look.
for style in ("color:#ff0000", "text-decoration:none; color:#1a73e8", "color:#8ab4f8; text-decoration:none"):
    start("<p></p>", 0); te.insertFromMimeData(mime(html=f'<p>x <a href="{A}" style="{style}">link</a> y</p>'))
    got = [r for r in runs() if r[1]]
    check(f"a web page's link ({style}) → blue, underlined",
          [(r[0], r[2], r[3]) for r in got] == [("link", True, LINK_COLORS["web"][0])], got)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
