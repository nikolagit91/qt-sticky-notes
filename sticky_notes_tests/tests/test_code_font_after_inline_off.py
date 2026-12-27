"""Guard (review 2026-12 K-215, O-110): text in a code block is always monospace.

Ctrl+M turned off inside a code block gave the text the NOTE's font; so did the
first letter typed after { } off on an empty line and Delete, which joined it to
the code below. The next theme change put it right and wrote undo steps.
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

from sticky_notes.widgets import CODE_FONT_FAMILY as MONO
def code(*rows):
    n, te = new()
    for i, r in enumerate(rows):
        if i: key(te, K.Key_Return)
        typ(te, r)
    te.selectAll(); te.toggle_code_block(); pump(); return n, te
def ok(name, n, te):
    bad = [(b.text(), fonts(b)) for b in blocks(te) if te._is_code_block(b) and any(f != MONO for _, f in fonts(b))]
    check(name, not bad, bad)
    was, steps = te.toHtml(), te.document().availableUndoSteps(); n._apply_color(); pump()
    check(name + " — a new note colour writes nothing", te.toHtml() == was and te.document().availableUndoSteps() == steps)
app._code_blocks = True
n, te = code("abc def"); select(te, 0, 3); key(te, K.Key_M, CT)
check("Ctrl+M on a selection in code makes a chip", te._is_inline_code(blocks(te)[0].begin().fragment().charFormat()))
key(te, K.Key_M, CT); ok("Ctrl+M off on a selection in code", n, te)
check("…and the chip is gone", not te._is_inline_code(blocks(te)[0].begin().fragment().charFormat()))
n, te = code("abc"); select(te, 3, 3); key(te, K.Key_M, CT); typ(te, "x"); key(te, K.Key_M, CT); typ(te, "y"); ok("Ctrl+M on, x, off, y", n, te)
n, te = code("abc"); select(te, 3, 3); key(te, K.Key_M, CT); key(te, K.Key_M, CT); typ(te, "y"); ok("Ctrl+M on, off, y", n, te)
# A selection over code and an ordinary line: each its own font.
n, te = new("kod"); te.toggle_code_block(); key(te, K.Key_Return, CT); typ(te, "obican"); note = fonts(blocks(te)[1])[0][1]
te.selectAll(); key(te, K.Key_M, CT); key(te, K.Key_M, CT); ok("off over code and an ordinary line", n, te)
check("…the ordinary line has the note's font again", fonts(blocks(te)[1]) == [("obican", note)] and note != MONO, fonts(blocks(te)[1]))
# { } off on an empty line in the middle of code, Delete, typing.
n, te = code("prvi", "", "treci"); e = blocks(te)[1].position(); select(te, e, e); te.toggle_code_block(); pump(); key(te, K.Key_Delete); typ(te, "xy")
check("Delete joined the line to the code", te._is_code_block(line(te, "xytreci"))); ok("typing after that Delete", n, te)
n, te = new("prvi"); key(te, K.Key_Return); key(te, K.Key_Return); typ(te, "treci")
e = blocks(te)[1].position(); select(te, e, e); te.toggle_code_block(); pump(); key(te, K.Key_Delete); typ(te, "xy")
check("the other way round: an ordinary line pulled up", all(f != MONO for _, f in fonts(line(te, "xytreci"))) != te._is_code_block(line(te, "xytreci")), fonts(line(te, "xytreci")))

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAIL'}")
sys.stdout.flush(); os._exit(1 if fails else 0)
