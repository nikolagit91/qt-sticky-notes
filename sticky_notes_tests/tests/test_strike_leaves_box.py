"""Guard (O-100, review 2026-12): S strikes a checklist row's text, never its box.

Ctrl+A and S drew the line through the box (and its space) too; it went away when the note was opened
again or the box clicked. Underline and colour already leave the box out (user: "can't that simply be
switched off for the box?").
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
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
K, CT = Qt.Key, Qt.KeyboardModifier.ControlModifier

def pump():
    for _ in range(5): app.processEvents()
def key(te, k, m=Qt.KeyboardModifier.NoModifier): QTest.keyClick(te, k, m); pump()
def typ(te, t): QTest.keyClicks(te, t); pump()
def new():
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def again(n):
    """The note as the saved file gives it back, open and in use."""
    m = StickyNote(app, f"again{len(app.notes)}", json.loads(json.dumps(n.get_data())))
    app.notes[m.note_id] = m; m.show(); m.text_edit.setFocus(); pump()
    return m, m.text_edit
def marks(te):
    """Per checklist row: (is any of the box and its space struck, is all the text struck)."""
    out, b = [], te.document().begin()
    while b.isValid():
        if te._is_check_line(b.text()):
            at, struck = te._text_start(b), []
            for p in range(b.position(), b.position() + b.length() - 1):
                c = QTextCursor(b); c.setPosition(p + 1); struck.append((p < at, c.charFormat().fontStrikeOut()))
            out.append((any(s for m, s in struck if m), all(s for m, s in struck if not m)))
        b = b.next()
    return out
def rows(*texts):
    n, te = new(); n.btn_check.click(); pump()
    for i, t in enumerate(texts):
        if i: key(te, K.Key_Return)
        typ(te, t)
    return n, te
def strike(n): n.btn_strike.click(); pump()
CLEAN, STRUCK = (False, False), (False, True)

n, te = rows("milk", "bread"); key(te, K.Key_A, CT); before = te.toHtml()
strike(n)
check("Ctrl+A, S: the text is struck, no box", marks(te) == [STRUCK, STRUCK], marks(te))
check("  …S is lit", n.btn_strike.isChecked())
o, ot = again(n)
check("  …the same when opened again", marks(ot) == [STRUCK, STRUCK], marks(ot))
key(te, K.Key_Z, CT)
check("  …one Ctrl+Z takes it back", te.toHtml() == before and marks(te) == [CLEAN, CLEAN], marks(te))
key(te, K.Key_A, CT); strike(n); strike(n)
check("S again takes it off", marks(te) == [CLEAN, CLEAN], marks(te))
check("  …S is not lit", not n.btn_strike.isChecked())
key(te, K.Key_A, CT); key(te, K.Key_S, CT)
check("Ctrl+S does the same as the button", marks(te) == [STRUCK, STRUCK], marks(te))

n, te = rows("milk", "bread"); select(te, 4, te.document().characterCount() - 1); strike(n)
check("from inside one row to the end of the next: its box is left out", marks(te) == [CLEAN, STRUCK], marks(te))
strike(n)
check("  …and off again", marks(te) == [CLEAN, CLEAN], marks(te))

# plain text around the rows is struck as ever
n, te = new(); typ(te, "shop"); key(te, K.Key_Return); n.btn_check.click(); pump(); typ(te, "milk")
key(te, K.Key_A, CT); strike(n)
c = QTextCursor(te.document()); c.setPosition(2)
check("a plain line and a row: both texts, no box", marks(te) == [STRUCK] and c.charFormat().fontStrikeOut(), marks(te))

# a ticked row stays struck by itself, its box clean
n, te = rows("milk", "bread"); te.toggle_checkbox(0); pump(); key(te, K.Key_A, CT); strike(n)
check("a ticked row and one that is not: no box", marks(te) == [STRUCK, STRUCK], marks(te))
strike(n)
check("  …off: only the ticked row's own line stays", marks(te) == [STRUCK, CLEAN], marks(te))

# with no selection S is for what is typed next: nothing is written
n, te = rows("milk"); changed = []; te.textChanged.connect(lambda: changed.append(1)); steps = te.document().availableUndoSteps()
strike(n)
check("no selection, S: no edit", not changed and te.document().availableUndoSteps() == steps, len(changed))
typ(te, "x"); key(te, K.Key_Return); typ(te, "y")
c = QTextCursor(te.document()); c.setPosition(te.toPlainText().index("x") + 1)
check("  …the next letter is struck, the new row's box is not", c.charFormat().fontStrikeOut() and not marks(te)[1][0], marks(te))

# a note saved with the line over the box's space: S off cleans that too
n, te = rows("milk"); c = QTextCursor(te.document().begin()); c.movePosition(c.MoveOperation.EndOfBlock, c.MoveMode.KeepAnchor)
f = c.charFormat(); f = type(f)(); f.setFontStrikeOut(True); c.mergeCharFormat(f)
check("set-up: struck box and all", marks(te) == [(True, True)], marks(te))
key(te, K.Key_A, CT); strike(n)
check("an old struck row, S: all off", marks(te) == [CLEAN], marks(te))

for old in list(app.notes.values()): app._close_note_widget(old)
print("ALL PASS" if not fails else f"FAILED: {len(fails)}"); sys.stdout.flush()
os._exit(1 if fails else 0)
