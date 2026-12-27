"""Guard (K-225, review 2026-12 pass 7): paste with NOTHING on the clipboard.

Right after login, or once the program copied from is closed, Qt on X11 hands over
a QMimeData without a single format — and its own insert reads the first one without
looking: Ctrl+V took the whole app down. Offscreen the clipboard is None instead, so
an empty QMimeData is put on it here. Nothing to paste changes nothing: not the text,
not the selection, not the undo steps.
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
def state(te):
    c = te.textCursor()
    return te.toHtml(), c.anchor(), c.position(), te.document().availableUndoSteps(), te.document().isModified()

def nothing(name, te):
    """Every key that pastes, with an empty clipboard: the note stays as it was."""
    for keys, k, m in (("Ctrl+V", K.Key_V, CT), ("Shift+Insert", K.Key_Insert, SH), ("Ctrl+Shift+V", K.Key_V, CT | SH)):
        app.clipboard().setMimeData(QMimeData())
        te.document().setModified(False)
        before = state(te)
        print(f"  ....   {name}: {keys}", flush=True)       # a crash shows where
        key(te, k, m)
        check(f"{name}: {keys} changes nothing", state(te) == before, state(te)[1:])

n, te = new()
nothing("empty note", te)
n, te = new("one two")
nothing("caret after text", te)
select(te, 0, 3)
nothing("text selected", te)
n, te = new("one"); bullets(te); key(te, K.Key_Return)
nothing("empty bullet", te)

n, te = new(); te.setHtml('<p>a <a href="https://a.example/">link</a> b</p>'); pump()
select(te, 2, 6)
nothing("link selected", te)

n, te = new(); te.setHtml("<table><tr><td>k</td><td>z</td></tr><tr><td>m</td><td>v</td></tr></table>"); pump()
t = te.document().rootFrame().childFrames()[0]
select(te, t.cellAt(0, 0).firstCursorPosition().position(), t.cellAt(1, 0).firstCursorPosition().position())
check("the column is selected", te.textCursor().hasComplexSelection())
nothing("table cells selected", te)

# the next real paste works, as one undo step
n, te = new("one ")
app.clipboard().setMimeData(QMimeData()); key(te, K.Key_V, CT)
m = QMimeData(); m.setText("two"); app.clipboard().setMimeData(m); key(te, K.Key_V, CT)
check("a later paste goes in", te.toPlainText() == "one two", te.toPlainText())
key(te, K.Key_Z, CT)
check("one Ctrl+Z takes it out", te.toPlainText() == "one ", te.toPlainText())

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
