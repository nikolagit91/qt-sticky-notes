"""Guard (review 2026-12 K-213): a web heading pasted into a list keeps its size.

Every pasted line becomes an item (O-109); the item's line format replaced the
heading's before its level was turned into a letter size, so it came in bold but
small. The item's own text, joined to a heading at its end, keeps ITS size.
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


from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier
CT, SH = M.ControlModifier, M.ShiftModifier

def pump():
    for _ in range(5): app.processEvents()
def key(te, k, m=M.NoModifier): QTest.keyClick(te, k, m); pump()
def typ(te, t): QTest.keyClicks(te, t); pump()
def new(text=""):
    for old in list(app.notes.values())[:-8]:       # ACTIVE_LIMIT: a question nobody answers here
        app._close_note_widget(old); del app.notes[old.note_id]
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    if text: typ(n.text_edit, text)
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def bullets(te): te.textCursor().createList(QTextListFormat.Style.ListDisc); pump()
def paste(te, html=None, text="x", mods=CT):
    m = QMimeData()
    if text is not None: m.setText(text)
    if html is not None: m.setHtml(html)
    app.clipboard().setMimeData(m); key(te, K.Key_V, mods)
def load(html): return StickyNote(app, "t", {"id": "t", "content": html, "content_type": "html"})
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data()))).text_edit

def blocks(te):
    d = te.document(); return [d.findBlockByNumber(i) for i in range(d.blockCount())]
def line(te, word): return next(b for b in blocks(te) if word in b.text())
def caret(te, word, at=None):
    b = line(te, word); p = b.position() + (b.length() - 1 if at is None else at); select(te, p, p)
def fonts(b):
    out, it = [], b.begin()
    while not it.atEnd():
        f = it.fragment(); it += 1; out.append((f.text(), (f.charFormat().fontFamilies() or [""])[0]))
    return out

def sizes(te): return [[(t, s) for t, s in runs] for runs in ([(f.text(), f.charFormat().fontPointSize()) for f in frags(b)] for b in blocks(te))]
def frags(b):
    out, it = [], b.begin()
    while not it.atEnd(): out.append(it.fragment()); it += 1
    return out
def size_of(te, word): return next(f.charFormat().fontPointSize() for b in blocks(te) for f in frags(b) if word in f.text())
def items(*w):
    n, te = new(); n._fmt_bullet(QTextListFormat.Style.ListDisc)
    for i, t in enumerate(w):
        if i: key(te, K.Key_Return)
        typ(te, t)
    return n, te

n0, plain = new("x"); key(plain, K.Key_Return); paste(plain, "<p>uvod</p><h1>Naslov</h1><h2>Manji</h2><p>kraj</p>")
H1, H2 = size_of(plain, "Naslov"), size_of(plain, "Manji")
check("on an ordinary line a heading has its size", H1 > H2 > 13, (H1, H2))
for where, at in (("start", 0), ("middle", 2), ("end", 3)):
    n, te = items("jedan", "dva", "tri"); caret(te, "dva", at)
    paste(te, "<p>uvod</p><h1>Naslov</h1><h2>Manji</h2><p>kraj</p>")
    check(f"in an item's {where}: the headings keep their size", (size_of(te, "Naslov"), size_of(te, "Manji")) == (H1, H2), sizes(te))
    check(f"in an item's {where}: every line is an item", all(b.textList() for b in blocks(te)), [b.text() for b in blocks(te)])
    check(f"in an item's {where}: no heading level is left", all(b.blockFormat().headingLevel() == 0 for b in blocks(te)))
    back = again(n); check(f"in an item's {where}: the same after a restart", (size_of(back, "Naslov"), size_of(back, "Manji")) == (H1, H2), sizes(back))
n, te = items("q", "tri"); select(te, 0, 1); key(te, K.Key_Delete); paste(te, "<h2>Naslov</h2><p>kraj</p>")
check("on the note's first line, an empty item", size_of(te, "Naslov") == H2 and all(b.textList() for b in blocks(te)), sizes(te))
n, te = items("jedan", "dva"); caret(te, "dva", 0); paste(te, "<p>uvod</p><h1>Naslov</h1>")
check("the item's text after a pasted heading keeps its own size", size_of(te, "Naslov") == H1 and size_of(te, "dva") == 13, sizes(te))

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAIL'}")
sys.stdout.flush(); os._exit(1 if fails else 0)
