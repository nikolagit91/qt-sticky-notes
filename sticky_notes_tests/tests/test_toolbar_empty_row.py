"""Guard (K-244, review 2026-12): the toolbar shows the first selected TEXT, past rows that have none.

Ctrl+A over an empty box and "milk", then S: the text was struck but S stayed unlit. In a row without
text the toolbar read the line break, for which Qt answers with the next character: the next row's box,
which is never struck or underlined.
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
def rows(*texts):
    """Checklist rows; an empty one is typed, then emptied (Enter on an empty box ends the list)."""
    n, te = new(); n.btn_check.click(); pump()
    for i, t in enumerate(texts):
        if i: key(te, K.Key_Return)
        typ(te, t or "q")
    for i, t in enumerate(texts):
        if not t:
            b = te.document().findBlockByNumber(i); select(te, te._text_start(b), b.position() + b.length() - 1); key(te, K.Key_Delete)
    if [b.split("\xa0")[-1] for b in te.toPlainText().replace(" ", "\xa0").split("\n")] != list(texts) or te.toPlainText().count("☐") != len(texts):
        check(f"set-up: rows {texts}", False, repr(te.toPlainText()))
    return n, te
def lit(n): return "".join(x for x, b in (("B", n.btn_bold), ("I", n.btn_italic), ("U", n.btn_underline), ("S", n.btn_strike)) if b.isChecked())
def struck(te, word):
    c = QTextCursor(te.document()); c.setPosition(te.document().find(word).selectionStart() + 1); return c.charFormat().fontStrikeOut()
BUTTONS = (("B", "btn_bold"), ("I", "btn_italic"), ("U", "btn_underline"), ("S", "btn_strike"))

for name, btn in BUTTONS:
    n, te = rows("", "milk"); key(te, K.Key_A, CT); getattr(n, btn).click(); pump()
    check(f"empty box first, Ctrl+A, {name}: lit", lit(n) == name, lit(n))
    m, mt = again(n); key(mt, K.Key_A, CT)
    check("  …and when opened again", lit(m) == name, lit(m))
    getattr(n, btn).click(); pump()
    check("  …a second click: not lit", lit(n) == "", lit(n))

n, te = rows("", "", "milk"); key(te, K.Key_A, CT); n.btn_strike.click(); pump()
check("two empty boxes first: lit", lit(n) == "S", lit(n))

n, te = rows("bread", "", "milk"); b = te.document().findBlockByNumber(1)
select(te, b.position(), te.document().characterCount() - 1); n.btn_strike.click(); pump()
check("from an empty box in the middle: lit", lit(n) == "S" and struck(te, "milk") and not struck(te, "bread"), lit(n))

n, te = rows("bread", "milk"); b = te.document().begin()
select(te, b.position() + b.length() - 1, te.document().characterCount() - 1); n.btn_strike.click(); pump()
check("from the end of a row into the next: lit", lit(n) == "S" and struck(te, "milk") and not struck(te, "bread"), lit(n))

# only what is selected counts
n, te = rows("", "milk"); key(te, K.Key_A, CT); n.btn_strike.click(); pump()
b = te.document().begin().next(); select(te, 0, b.position() + 1)
check("the text itself is not selected: not lit", lit(n) == "", lit(n))
n, te = rows(""); key(te, K.Key_A, CT)
check("no text at all: nothing lit, no error", lit(n) == "", lit(n))

# plain rows, as before
n, te = new(); key(te, K.Key_Return); key(te, K.Key_Return); typ(te, "milk"); key(te, K.Key_A, CT); n.btn_strike.click(); pump()
check("plain empty lines first: lit", lit(n) == "S", lit(n))

# …and a code block after them never becomes the font list's
n, te = new(); key(te, K.Key_Return); key(te, K.Key_Return); typ(te, "code"); n._toggle_code_block(); pump()
c = te.textCursor(); c.movePosition(c.MoveOperation.End); te.setTextCursor(c); key(te, K.Key_Return); typ(te, "milk")
if te._is_code_block(te.textCursor().block()): n._toggle_code_block(); pump()
own = n._shown_font_family; key(te, K.Key_A, CT)
check("set-up: code, then a plain row", [te._is_code_block(te.document().findBlockByNumber(i)) for i in range(4)] == [False, False, True, False])
check("empty lines, then code, Ctrl+A: the font list keeps its font", n._shown_font_family == own, (own, n._shown_font_family))

# a table's column: the cells beside it are not in it
from PyQt6.QtCore import QMimeData
def table(html):
    n, te = new(); md = QMimeData(); md.setHtml(html); te.insertFromMimeData(md); pump()
    b = te.document().begin()
    while QTextCursor(b).currentTable() is None: b = b.next()
    return n, te, QTextCursor(b).currentTable()
def column(te, t, c):
    select(te, t.cellAt(0, c).firstCursorPosition().position(), t.cellAt(1, c).lastCursorPosition().position())
n, te, t = table("<table><tr><td></td><td><s>beside</s></td></tr><tr><td>mine</td><td>x</td></tr></table>")
check("set-up: struck text beside the empty cell", struck(te, "beside") and not struck(te, "mine"))
column(te, t, 0)
check("a column with an empty first cell: its own text, not the cell beside", te.textCursor().hasComplexSelection() and lit(n) == "", lit(n))
n, te, t = table("<table><tr><td></td><td>beside</td></tr><tr><td><s>mine</s></td><td>x</td></tr></table>")
column(te, t, 0)
check("  …and lit when that text is struck", lit(n) == "S", lit(n))

for old in list(app.notes.values()): app._close_note_widget(old)
print("ALL PASS" if not fails else f"FAILED: {len(fails)}"); sys.stdout.flush()
os._exit(1 if fails else 0)
