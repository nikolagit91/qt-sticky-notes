"""Guard (K-246, K-247, review 2026-12): what is done to a selection goes by its first selected TEXT.

A selection can begin where there is no text: an empty row, the end of a row, a table's empty cell. Read there,
Qt answers with the next character — another row's box, or the cell BESIDE, which is not even selected:
  * <> (inline code) saw no code in it and set the code again, for ever;
  * what was typed over a table's column came out bold, big or as code like the cell beside, and a plain
    paste as code.
"""
import sys, os, tempfile, atexit, shutil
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

from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QInputMethodEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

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
def code_in(te):
    """The words that are inline code."""
    out, b = [], te.document().begin()
    while b.isValid():
        out.append("".join(te.document().characterAt(p) for a, z in te._inline_spans(b) for p in range(a, z))); b = b.next()
    return "+".join(t for t in out if t)
def paste(te, text=None, html=None):
    md = QMimeData()
    if text is not None: md.setText(text)
    if html is not None: md.setHtml(html)
    te.insertFromMimeData(md); pump()
def ime(te, t):
    e = QInputMethodEvent(); e.setCommitString(t); app.sendEvent(te, e); pump()
def table(*cells):
    n, te = new()
    paste(te, html="<p>above</p><table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in cells) + "</table><p>below</p>")
    b = te.document().begin()
    while QTextCursor(b).currentTable() is None: b = b.next()
    return n, te, QTextCursor(b).currentTable()
def cells(te, t, r0, c0, r1, c1):
    select(te, t.cellAt(r0, c0).firstCursorPosition().position(), t.cellAt(r1, c1).lastCursorPosition().position())
def look(te, ch="X"):
    """(code?, bold?, size) of the letter `ch`."""
    f = te.document().find(ch, 0, te.document().FindFlag.FindCaseSensitively).charFormat()
    return te._is_inline_code(f), f.fontWeight() > 500, f.fontPointSize()
def three_clicks(name, n, te, all_, before=""):
    seen = []
    for _ in range(3): n.btn_inline_code.click(); pump(); seen.append((code_in(te), n.btn_inline_code.isChecked()))
    check(name, seen == [(all_, True), (before, False), (all_, True)], seen)

# ── <> on, off, on (K-246)
n, te = rows("bread", "milk"); key(te, K.Key_A, CT); three_clicks("set-up: full rows", n, te, "bread+milk")
n, te = rows("", "milk"); key(te, K.Key_A, CT); three_clicks("<>: empty box first", n, te, "milk")
n, te = rows("", "", "milk"); key(te, K.Key_A, CT); three_clicks("<>: two empty boxes first", n, te, "milk")
n, te = new(); key(te, K.Key_Return); key(te, K.Key_Return); typ(te, "milk"); key(te, K.Key_A, CT)
three_clicks("<>: two empty lines first", n, te, "milk")
n, te = rows("bread", "milk"); b = te.document().begin()
select(te, b.position() + b.length() - 1, te.document().characterCount() - 1); three_clicks("<>: from the end of a row into the next", n, te, "milk")
n, te, t = table(["", "b"], ["c", "d"]); cells(te, t, 0, 0, 1, 0); three_clicks("<>: a column with an empty first cell", n, te, "c")
n, te, t = table(["", "b"], ["c", "d"]); cells(te, t, 0, 0, 0, 1); three_clicks("<>: a table's row with an empty first cell", n, te, "b")
n, te = rows("", "milk"); key(te, K.Key_A, CT); n.btn_inline_code.click(); pump(); key(te, K.Key_Z, CT)
check("  …one Ctrl+Z takes the code back", code_in(te) == "", code_in(te))

# ── typed / pasted over cells: never the look of the cell beside (K-247)
CODE = '<code style="background-color:#eee;font-family:monospace">beside</code>'
WAYS = (("typed", typ), ("input method", ime), ("pasted", paste))
for beside, name in ((CODE, "code"), ("<b>beside</b>", "bold"), ('<span style="font-size:30pt">beside</span>', "30 pt")):
    for how, do in WAYS:
        n, te, t = table(["", beside], ["c", "d"]); cells(te, t, 0, 0, 1, 0)
        check(f"set-up: a column of cells beside {name}", te.textCursor().hasComplexSelection())
        do(te, "X"); check(f"{how} over a column with an empty first cell, {name} beside: plain", look(te) == (False, False, 0.0), look(te))
        n, te, t = table(["", beside], ["", "d"]); cells(te, t, 0, 0, 1, 0)
        check(f"  …only empty cells: nothing lit", not (n.btn_bold.isChecked() or n.btn_inline_code.isChecked()) and n.font_size_label.text() != "30", n.font_size_label.text())
        do(te, "X"); check(f"  …{how} over them: plain", look(te) == (False, False, 0.0), look(te))

# ── …and the look of the first text that IS selected
for how, do in WAYS[:2]:
    n, te, t = table(["", "b"], ["<b>c</b>", "d"]); cells(te, t, 0, 0, 1, 0); do(te, "X")
    check(f"{how} over a column whose first text is bold: bold", look(te)[1], look(te))
for how, do in WAYS:
    n, te, t = table(["", "b"], [CODE, "d"]); cells(te, t, 0, 0, 1, 0); do(te, "X")
    check(f"{how} over a column whose first text is code: code", look(te)[0], look(te))
    n, te = rows("milk"); key(te, K.Key_A, CT); n.btn_inline_code.click(); pump(); key(te, K.Key_A, CT)
    check("set-up: a checklist row of code, <> lit", n.btn_inline_code.isChecked()); do(te, "X")
    check(f"{how} over a whole checklist row of code: code, as in a plain line", look(te)[0], (look(te), te.toPlainText()))

# as before: a box or a link is not carried on, a line break gives the next line's look
n, te = rows("milk"); key(te, K.Key_A, CT); typ(te, "X")
f = te.document().find("X").charFormat(); check("typed over a checklist row: no box, no link", not f.isAnchor() and te.toPlainText() == "X", te.toPlainText())
n, te = rows(""); key(te, K.Key_A, CT); typ(te, "X")
f = te.document().find("X").charFormat(); check("typed over an empty checklist row: no box, no link", not f.isAnchor() and te.toPlainText() == "X", te.toPlainText())
n, te = new(); paste(te, html="<p>ab</p><p><b>bold</b> z</p>"); select(te, 2, 4); typ(te, "X")
check("typed from the end of a line into a bold word: bold, as before", look(te)[1] and te.toPlainText() == "abXold z", (look(te), te.toPlainText()))

for old in list(app.notes.values()): app._close_note_widget(old)
print("ALL PASS" if not fails else f"FAILED: {len(fails)}"); sys.stdout.flush()
os._exit(1 if fails else 0)
