"""Guard (review 2026-12 K-214): checklist rows next to, or in, a table.

Moving a row (Alt+Up/Down, a drag) or deleting ticked rows took the line break
to the next line too; with that line in a table Qt took the whole table, or both
cells — text gone. A row now moves only among the lines around it: it stays above
the table, below it or in its cell. And a row's sub-items end with its cell.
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
from PyQt6.QtCore import QPoint, QPointF, QEvent
from PyQt6.QtGui import QMouseEvent
TABLE = "<table><tr><td>c1</td><td>c2</td></tr><tr><td>c3</td><td>c4</td></tr></table>"
ALT, NO = M.AltModifier, M.NoModifier
def show(te):
    return " | ".join(("[" if QTextCursor(b).currentTable() else "") + (b.text().replace("\u00a0", " ") or "-") + ("]" if QTextCursor(b).currentTable() else "") for b in blocks(te))
def checks(te, *words):
    for i, w in enumerate(words):
        if i: key(te, K.Key_Return)
        typ(te, w)
        if i == 0: te.toggle_checklist(); pump()
def above(*words, gap=False):
    """Checklist rows, then the table; gap: with an empty line between."""
    n, te = new(); n.resize(500, 420); pump(); checks(te, *words)
    key(te, K.Key_Return); key(te, K.Key_Return); paste(te, TABLE)
    if not gap:
        b = line(te, words[-1]).next(); select(te, b.position(), b.position()); key(te, K.Key_Backspace)
    return n, te
def below(*words):
    n, te = new(); n.resize(500, 420); pump(); paste(te, TABLE)
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c); checks(te, *words)
    return n, te
def in_cell(word="c1", *more):
    n, te = new(); n.resize(500, 420); pump(); paste(te, TABLE)
    caret(te, word, 0); te.toggle_checklist(); pump(); caret(te, word)
    for w in more: key(te, K.Key_Return); typ(te, w)
    return n, te
def mouse(te, t, p, b, bs): app.sendEvent(te.viewport(), QMouseEvent(t, QPointF(p), QPointF(te.viewport().mapToGlobal(p)), b, bs, NO)); pump()
def drag(te, word, to, upper=True):
    L, N, T = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, QEvent.Type
    r = te.cursorRect(QTextCursor(line(te, word))); p = QPoint(r.x() + 5, r.center().y())
    t = te.cursorRect(QTextCursor(line(te, to))); q = QPoint(p.x(), t.top() + 1 if upper else t.bottom() - 1)
    mouse(te, T.MouseButtonPress, p, L, L); mouse(te, T.MouseMove, QPoint(p.x(), (p.y() + q.y()) // 2), N, L); mouse(te, T.MouseMove, q, N, L)
    was = te._dragging; mouse(te, T.MouseButtonRelease, q, L, N); return was
def step(name, made, act, want):
    n, te = made; was = show(te); act(te); got = show(te)
    check(name, got == want, f"{was}  ->  {got}")
    if got != was:
        key(te, K.Key_Z, CT); check(name + " — one Ctrl+Z", show(te) == was, show(te))
def alt(word, k): return lambda te: (caret(te, word), key(te, k, ALT))
def tick(te, *words):
    for w in words: te.toggle_checkbox(line(te, w).position()); pump()
def ticked(*words, keys=(K.Key_Delete, NO)):
    def act(te): a, b = line(te, words[0]), line(te, words[-1]); select(te, a.position() + 2, b.position() + b.length() - 1); key(te, *keys)
    return act
def with_ticks(made, *words): tick(made[1], *words); return made
C = "[c1] | [c2] | [c3] | [c4]"
UP, DOWN = K.Key_Up, K.Key_Down

# Right above the table.
step("above: Alt+Up", above("a", "b"), alt("b", UP), f"☐ b | ☐ a | {C} | -")
step("above: Alt+Down stays above the table", above("a", "b"), alt("b", DOWN), f"☐ a | ☐ b | {C} | -")
step("above: Alt+Down of the row before", above("a", "b"), alt("a", DOWN), f"☐ b | ☐ a | {C} | -")
step("above: Alt+Down over the empty line stays out of the table", above("a", "b", gap=True), alt("b", DOWN), f"☐ a | - | ☐ b | {C} | -")
step("above: drag up", above("a", "b"), lambda te: drag(te, "b", "a"), f"☐ b | ☐ a | {C} | -")
step("above: drag onto the table's top", above("a", "b", gap=True), lambda te: drag(te, "a", "c1"), f"☐ b | - | ☐ a | {C} | -")
step("above: drag onto the table's bottom goes below it", above("a", "b"), lambda te: drag(te, "b", "c3", False), f"☐ a | {C} | ☐ b | -")
step("above: the only line, dragged below the table", above("a"), lambda te: drag(te, "a", "c3", False), f"- | {C} | ☐ a | -")
# Below it.
step("below: Alt+Up stays below the table", below("d", "e"), alt("d", UP), f"- | {C} | ☐ d | ☐ e")
step("below: Alt+Up", below("d", "e"), alt("e", UP), f"- | {C} | ☐ e | ☐ d")
step("below: drag onto the table's top goes above it", below("d", "e"), lambda te: drag(te, "e", "c1"), f"- | ☐ e | {C} | ☐ d")
step("below: the only line, dragged above the table", below("d"), lambda te: drag(te, "d", "c1"), f"- | ☐ d | {C} | -")
# In a cell.
R = "[c2] | [c3] | [c4] | -"
step("cell: Alt+Up of the last row", in_cell("c1", "f"), alt("f", UP), f"- | [☐ f] | [☐ c1] | {R}")
step("cell: Alt+Down of the last row stays in the cell", in_cell("c1", "f"), alt("f", DOWN), f"- | [☐ c1] | [☐ f] | {R}")
step("cell: Alt+Up of the first row stays in the cell", in_cell("c1", "f"), alt("c1", UP), f"- | [☐ c1] | [☐ f] | {R}")
step("cell: Alt+Down of the first row", in_cell("c1", "f"), alt("c1", DOWN), f"- | [☐ f] | [☐ c1] | {R}")
step("cell: drag up", in_cell("c1", "f"), lambda te: drag(te, "f", "c1"), f"- | [☐ f] | [☐ c1] | {R}")
step("cell: drag out of the cell ends at its last line", in_cell("c1", "f"), lambda te: drag(te, "c1", "c3", False), f"- | [☐ f] | [☐ c1] | {R}")
step("cell, 2nd column: drag up", in_cell("c2", "f"), lambda te: drag(te, "f", "c2"), "- | [c1] | [☐ f] | [☐ c2] | [c3] | [c4] | -")
step("cell, 2nd column: drag down", in_cell("c2", "f"), lambda te: drag(te, "c2", "f", False), "- | [c1] | [☐ f] | [☐ c2] | [c3] | [c4] | -")
step("cell, a table's last: Alt+Up", in_cell("c4", "f"), alt("f", UP), "- | [c1] | [c2] | [c3] | [☐ f] | [☐ c4] | -")
step("cell, 2nd column: drag between two others", in_cell("c2", "f", "g"), lambda te: drag(te, "c2", "f", False), "- | [c1] | [☐ f] | [☐ c2] | [☐ g] | [c3] | [c4] | -")
# A table of one cell: no hop over it.
ONE = "<table><tr><td>c</td></tr></table>"
def by_one(where):
    n, te = new(); n.resize(500, 420); pump()
    if where == "above": checks(te, "a"); key(te, K.Key_Return); key(te, K.Key_Return); paste(te, ONE); b = blocks(te)[1]; select(te, b.position(), b.position()); key(te, K.Key_Backspace)
    else: paste(te, ONE); c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c); checks(te, "a")
    return n, te
step("a one-cell table: Alt+Down stays above", by_one("above"), alt("a", DOWN), "☐ a | [c] | -")
step("a one-cell table: Alt+Up stays below", by_one("below"), alt("a", UP), "- | [c] | ☐ a")
# move_range itself refuses a place inside a table, and the line it shows is right.
n, te = above("a", "b"); was = show(te); te.move_range(0, 0, line(te, "c3").blockNumber()); check("move_range: never into a table", show(te) == was, show(te))
te._drag_span = (0, 0); b = line(te, "b"); r = te.cursorRect(QTextCursor(line(te, "c1"))); got = te._drop_boundary(r.top() + 1); te._drag_span = None
check("the insertion line is drawn above the table", got == (b.blockNumber() + 1, te._block_viewport_span(b)[1]), got)
# An empty code line above the row stays code.
n, te = new(); n.resize(500, 420); pump(); checks(te, "a", "q", "b"); key(te, K.Key_Return); key(te, K.Key_Return); paste(te, TABLE)
e = line(te, "b").next(); select(te, e.position(), e.position()); key(te, K.Key_Backspace)
q = line(te, "q"); select(te, q.position(), q.position() + q.length() - 1); key(te, K.Key_Delete)
q = blocks(te)[1]; te.toggle_checklist() if te._is_check_line(q.text()) else None; pump(); te.toggle_code_block(); pump()
check("(set up: a row, an empty code line, a row, the table)", show(te) == f"☐ a | - | ☐ b | {C} | -" and te._is_code_block(blocks(te)[1]), show(te))
alt("b", UP)(te); check("the empty code line passed over is still code", show(te) == f"☐ a | ☐ b | - | {C} | -" and te._is_code_block(blocks(te)[2]), show(te))
# Several ticked rows at once: Delete and Ctrl+X.
for name, keys in (("Delete", (K.Key_Delete, NO)), ("Ctrl+X", (K.Key_X, CT))):
    step(f"{name}: all the rows above the table", with_ticks(above("a", "b"), "a", "b"), ticked("a", "b", keys=keys), f"- | {C} | -")
    step(f"{name}: the last rows above the table", with_ticks(above("q", "a", "b"), "a", "b"), ticked("a", "b", keys=keys), f"☐ q | {C} | -")
    step(f"{name}: all the rows below the table", with_ticks(below("d", "e"), "d", "e"), ticked("d", "e", keys=keys), f"- | {C} | -")
    step(f"{name}: all the rows of a cell", with_ticks(in_cell("c1", "f"), "c1", "f"), ticked("c1", "f", keys=keys), f"- | [-] | {R}")
n, te = with_ticks(above("a", "b"), "a", "b"); ticked("a", "b")(te); typ(te, "x"); b = line(te, "x")
check("the line left behind is an ordinary one", b.text() == "x" and b.blockFormat().indent() == 0 and b.blockFormat().leftMargin() == 0
      and not QTextCursor(b).charFormat().fontStrikeOut() and not b.begin().fragment().charFormat().fontStrikeOut())
# The lines around keep their formats.
n, te = above("a", "b", gap=True); caret(te, "b"); key(te, DOWN, ALT); e = blocks(te)[1]
check("the empty line passed over stays plain", e.text() == "" and e.blockFormat().leftMargin() == 0 and e.blockFormat().indent() == 0)
n, te = below("d"); drag(te, "d", "c1"); e = blocks(te)[-1]
check("the line left below stays plain", e.text() == "" and e.blockFormat().leftMargin() == 0 and e.blockFormat().textIndent() == 0)
back = show(again(n)); check("the same after a restart", back == show(te), back)
# A row's sub-items end with its cell.
n, te = in_cell("c1"); caret(te, "c2", 0); te.toggle_checklist(); pump(); caret(te, "c2"); key(te, K.Key_Tab)
check("Tab: a row has no parent in the cell before", line(te, "c2").blockFormat().indent() == 0)
bf = line(te, "c2").blockFormat(); bf.setIndent(1); QTextCursor(line(te, "c2")).setBlockFormat(bf)      # as an older note can have it
tick(te, "c1"); check("ticking a row leaves the next cell alone", show(te).startswith("- | [☑ c1] | [☐ c2]"), show(te))
check("both rows count as items", te.checklist_progress() == (1, 2), te.checklist_progress())
# Ordinary lists as before.
n, te = new(); checks(te, "a", "b", "c"); step("no table: Alt+Up of the last line", (n, te), alt("c", UP), "☐ a | ☐ c | ☐ b")
n, te = new(); checks(te, "a", "b", "c"); step("no table: drag to the end", (n, te), lambda te: drag(te, "a", "c", False), "☐ b | ☐ c | ☐ a")

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAIL'}")
sys.stdout.flush(); os._exit(1 if fails else 0)
