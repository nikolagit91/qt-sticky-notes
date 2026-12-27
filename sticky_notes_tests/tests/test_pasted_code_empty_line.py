"""Guard (O-116, review 2026-12 pass 7): an EMPTY line in pasted code keeps no colour
of the web page. The page's grey stayed in the line's own format; text typed there was
stored with it, and the next theme change wrote into the note to take it off.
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
from PyQt6.QtGui import QTextCursor, QTextListFormat, QTextFormat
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

def lines(te):
    d = te.document(); return [d.findBlockByNumber(i) for i in range(d.blockCount())]
def at(te, t):
    """Position of the text `t`."""
    for b in lines(te):
        if t in b.text(): return b.position() + b.text().index(t)
    raise AssertionError("no " + repr(t))
def caret(te, p): select(te, p, p)
def greys(te):
    """Lines whose own format, or text, has a background."""
    out = []
    for b in lines(te):
        fs, it = [b.charFormat()], b.begin()
        while not it.atEnd(): fs.append(it.fragment().charFormat()); it += 1
        if any(f.background().style() != Qt.BrushStyle.NoBrush for f in fs): out.append(b.text())
    return out
PRE = '<pre style="background:#eeeeee">k1\n\nk2</pre>'

for name, first in (("on an empty line", ""), ("below text", "text")):
    print("==", name)
    n, te = new("top"); key(te, K.Key_Return)
    if first: typ(te, first); key(te, K.Key_Return)
    paste(te, PRE)
    empty = lines(te)[lines(te).index(next(b for b in lines(te) if b.text() == "k1")) + 1]
    check("all three lines are code", [te._is_code_block(b) for b in lines(te) if b.text() in ("k1", "k2") or b == empty] == [True] * 3)
    check("no grey left", greys(te) == [], greys(te))
    caret(te, empty.position()); typ(te, "new")
    check("typed there: plain code", greys(te) == [], greys(te))
    before = te.toHtml(); steps = te.document().availableUndoSteps()
    te.normalize_code_blocks(); te.normalize_inline_code(); pump()       # what a theme change runs
    check("a theme change writes nothing", te.toHtml() == before and te.document().availableUndoSteps() == steps)

print("== all the text of a code line deleted, then typed")
n, te = new("top"); key(te, K.Key_Return); paste(te, PRE.replace("\n\n", "\n"))
select(te, at(te, "k2"), at(te, "k2") + 2); key(te, K.Key_Delete); typ(te, "new")
check("plain code", greys(te) == [], greys(te))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
