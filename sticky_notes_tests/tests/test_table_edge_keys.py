"""Guard (review 2026-12, pass 7, comb 7): keys at a table's edge.

Lines on two sides of a table's edge (or in two cells) are no neighbours:
  K-217  Ctrl+Delete / Ctrl+Backspace there took the whole table, or emptied both cells
  K-218  Delete at a line's end took the box off a checklist row across the edge
  O-112  a ticked row deleted right above the edge left an empty line with its margin
  O-113  Tab / Shift+Tab on a list item counted the items of the cell before
  O-114  Backspace on an empty code line at a cell's start did nothing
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
def step(name, made, act, want):
    n, te = made; was = show(te); act(te); got = show(te)
    check(name, got == want, f"{was}  ->  {got}")
    if got != was:
        key(te, K.Key_Z, CT); check(name + " — one Ctrl+Z", show(te) == was, show(te))
def press(word, k, m=NO, at=None): return lambda te: (caret(te, word, at), key(te, k, m))
def tick(te, *words):
    for w in words: te.toggle_checkbox(line(te, w).position()); pump()
def with_ticks(made, *words): tick(made[1], *words); return made
C = "[c1] | [c2] | [c3] | [c4]"
DEL, BACK = K.Key_Delete, K.Key_Backspace

def around(top="abc", bottom="isp"):
    """A line, the table, a line — nothing between."""
    n, te = new(); n.resize(500, 420); pump(); typ(te, top or "q"); key(te, K.Key_Return); paste(te, TABLE)
    e = line(te, top or "q").next()
    if e.text() == "": select(te, e.position(), e.position()); key(te, BACK)
    if not top: key(te, BACK) if te.textCursor().position() == 1 else (select(te, 0, 1), key(te, DEL))
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c); typ(te, bottom)
    return n, te
def at(bn, k, m=NO): return lambda te: (select(te, *[blocks(te)[bn].position()] * 2), key(te, k, m))

# ── K-217: deleting a word stops at the edge ────────────────────────────────
A = f"abc | {C} | isp"
check("(set up)", show(around()[1]) == A, show(around()[1]))
step("Ctrl+Delete at the end of the line above", around(), press("abc", DEL, CT), A)
step("Ctrl+Backspace at the start of the line below", around(), press("isp", BACK, CT, 0), A)
step("Ctrl+Delete at a cell's end", around(), press("c1", DEL, CT), A)
step("Ctrl+Backspace at a cell's start", around(), press("c2", BACK, CT, 0), A)
step("Ctrl+Delete at the last cell's end", around(), press("c4", DEL, CT), A)
step("Ctrl+Backspace at the first cell's start", around(), press("c1", BACK, CT, 0), A)
step("Ctrl+Delete on an empty line above", around(top=""), at(0, DEL, CT), f"- | {C} | isp")
step("Ctrl+Backspace on an empty line below", around(bottom=""), at(5, BACK, CT), f"abc | {C} | -")
n, te = around(); s = te.document().availableUndoSteps(); press("abc", DEL, CT)(te)
check("nothing to take back", te.document().availableUndoSteps() == s)
step("Ctrl+Delete at a checklist row's end above", above("a", "b"), press("b", DEL, CT), f"☐ a | ☐ b | {C} | -")
# Everywhere else a word goes as before.
step("Ctrl+Backspace inside a cell", around(), press("c2", BACK, CT), "abc | [c1] | [-] | [c3] | [c4] | isp")
step("Ctrl+Delete inside a cell", around(), press("c2", DEL, CT, 0), "abc | [c1] | [-] | [c3] | [c4] | isp")
def two_lines(): n, te = around(); caret(te, "c1"); key(te, K.Key_Return); typ(te, "x"); return n, te
step("Ctrl+Delete between two lines of a cell", two_lines(), press("c1", DEL, CT), A.replace("c1", "c1x"))
step("Ctrl+Backspace between two lines of a cell", two_lines(), press("x", BACK, CT, 0), A.replace("c1", "c1x"))
def plain(*w):
    n, te = new()
    for i, t in enumerate(w):
        if i: key(te, K.Key_Return)
        typ(te, t)
    return n, te
step("no table: Ctrl+Delete joins the lines", plain("one", "two"), press("one", DEL, CT), "onetwo")
step("no table: Ctrl+Backspace joins the lines", plain("one", "two"), press("two", BACK, CT, 0), "onetwo")

# ── K-218: Delete leaves the box across the edge ────────────────────────────
def boxed(word): n, te = around(); caret(te, word); te.toggle_checklist(); pump(); return n, te
for keyname, m in (("Delete", NO), ("Ctrl+Delete", CT)):
    step(f"{keyname}: the row in the first cell", boxed("c1"), press("abc", DEL, m), A.replace("c1", "☐ c1"))
    step(f"{keyname}: the row in the next cell", boxed("c2"), press("c1", DEL, m), A.replace("c2", "☐ c2"))
    step(f"{keyname}: the row below the table", boxed("isp"), press("c4", DEL, m), A.replace("isp", "☐ isp"))
def cell_rows(): n, te = two_lines(); caret(te, "x"); te.toggle_checklist(); pump(); return n, te
step("Delete: a row in the same cell joins", cell_rows(), press("c1", DEL), A.replace("c1", "c1x"))

# ── O-112: a ticked row before the edge goes with its line ──────────────────
def ordinary(te, bn):
    b = blocks(te)[bn]; bf = b.blockFormat()
    return b.text() == "" and (bf.indent(), bf.leftMargin(), bf.textIndent()) == (0, 0, 0)
for kn, k in (("Delete", DEL), ("Backspace", BACK)):
    step(f"{kn}: the last row above the table", with_ticks(above("a", "b"), "b"), press("b", k), f"☐ a | {C} | -")
    step(f"{kn}: the last row of a cell", with_ticks(in_cell("c1", "f"), "f"), press("f", k), "- | [☐ c1] | [c2] | [c3] | [c4] | -")
    step(f"{kn}: the first row of a cell", with_ticks(in_cell("c1", "f"), "c1"), press("c1", k), "- | [☐ f] | [c2] | [c3] | [c4] | -")
    step(f"{kn}: the only row above the table", with_ticks(above("a"), "a"), press("a", k), f"- | {C} | -")
    step(f"{kn}: the only row of a cell", with_ticks(in_cell("c2"), "c2"), press("c2", k), "- | [c1] | [-] | [c3] | [c4] | -")
    step(f"{kn}: the only row below the table", with_ticks(below("d"), "d"), press("d", k), f"- | {C} | -")
    for name, made, w, bn in (("above", above("a"), "a", 0), ("in a cell", in_cell("c2"), "c2", 2), ("below", below("d"), "d", 5)):
        n, te = with_ticks(made, w); press(w, k)(te)
        check(f"{kn}, {name}: the line left is an ordinary one", ordinary(te, bn), show(te))
        typ(te, "x"); b = line(te, "x"); f = b.begin().fragment().charFormat()
        check(f"{kn}, {name}: typing there is ordinary", b.text() == "x" and b.blockNumber() == bn and not f.fontStrikeOut()
              and not f.isAnchor() and f.foreground().style() == Qt.BrushStyle.NoBrush and b.blockFormat().leftMargin() == 0, show(te))
n, te = above("a", "b"); caret(te, "b"); key(te, K.Key_Tab); tick(te, "b"); press("b", DEL)(te)
check("a ticked sub-item above the table", show(te) == f"☑ a | {C} | -" and blocks(te)[0].blockFormat().indent() == 0, show(te))
n, te = above("a", "b"); caret(te, "b"); key(te, K.Key_Tab); tick(te, "a"); tick(te, "b"); press("a", DEL)(te)
check("a ticked parent above: its sub-item moves up a level", show(te).endswith(f"b | {C} | -") and blocks(te)[0].blockFormat().indent() == 0, show(te))
n, te = above("q", "a", "b"); q = line(te, "q"); select(te, q.position(), q.position()); te.toggle_checklist(); pump()
select(te, 0, 1); key(te, DEL); tick(te, "b"); press("b", DEL)(te); tick(te, "a"); press("a", DEL)(te)
check("an empty plain line above stays plain", show(te) == f"- | {C} | -" and ordinary(te, 0), show(te))
n, te = new(); checks(te, "a", "b", "c"); tick(te, "b"); step("no table: a middle row", (n, te), press("b", DEL), "☐ a | ☐ c")
n, te = new(); checks(te, "a", "b", "c"); tick(te, "c"); step("no table: the last row", (n, te), press("c", DEL), "☐ a | ☐ b")

# ── O-113: a list ends with its cell ────────────────────────────────────────
DEC = QTextListFormat.Style.ListDecimal
def numbers(te): return " | ".join((f"{b.textList().itemText(b)}{b.textList().format().indent()} " if b.textList() else "") + (b.text() or "-") for b in blocks(te))
def listed(*words):
    n, te = around()
    for w in words: caret(te, w); n._fmt_bullet(DEC); pump()
    return n, te
def deep(te, word, lvl=2):
    f = QTextListFormat(); f.setStyle(DEC); f.setIndent(lvl); QTextCursor(line(te, word)).createList(f); pump()
def same(name, made, act):
    n, te = made; was, s = numbers(te), te.document().availableUndoSteps(); act(te)
    check(name, numbers(te) == was and te.document().availableUndoSteps() == s, f"{was}  ->  {numbers(te)}")
same("Tab: the only item of a cell stays", listed("c1", "c2"), press("c2", K.Key_Tab))
same("Tab: the first cell's item is not under the line above", listed("abc", "c1"), press("c1", K.Key_Tab))
same("Tab: the item below is not under the last cell's", listed("c4", "isp"), press("isp", K.Key_Tab))
for prev, w in (("c1", "c2"), ("abc", "c1"), ("c4", "isp")):
    n, te = listed(prev); deep(te, w); was = numbers(te); press(w, K.Key_Backtab, SH)(te)
    check(f"Shift+Tab on {w}: it counts from 1", f"1.1 {w}" in numbers(te) and f"1.1 {prev}" in numbers(te), numbers(te))
    back = numbers(again(n)); check(f"Shift+Tab on {w}: the same after a restart", back.replace("c4 | - |", "c4 |") == numbers(te), back)   # O-55: an empty line below
    key(te, K.Key_Z, CT); check(f"Shift+Tab on {w}: one Ctrl+Z", numbers(te) == was, numbers(te))
n, te = listed("c1", "c2"); caret(te, "c1"); key(te, K.Key_Return); typ(te, "x"); key(te, K.Key_Tab)
check("Tab: a second item goes under the first of its cell", "1.1 c1 | 1.2 x | 1.1 c2" in numbers(te), numbers(te))
key(te, K.Key_Backtab, SH); check("Shift+Tab takes it back out", "1.1 c1 | 2.1 x | 1.1 c2" in numbers(te), numbers(te))
n, te = listed("c1"); caret(te, "c1"); key(te, K.Key_Return); typ(te, "x"); deep(te, "c2"); caret(te, "x"); key(te, K.Key_Tab)
check("Tab: the next cell's deeper item is no sub-item of this one", "1.1 c1 | 1.2 x | 1.2 c2" in numbers(te), numbers(te))

# ── O-114: Backspace turns an empty code line off at the edge ───────────────
def coded(word, also=None):
    n, te = around()
    if also: caret(te, also); te.toggle_code_block(); pump()
    b = line(te, word); select(te, b.position(), b.position() + b.length() - 1); key(te, DEL); te.toggle_code_block(); pump(); return n, te
for name, w, bn, also in (("at a cell's start", "c2", 2, None), ("below the table", "isp", 5, None), ("in the first cell", "c1", 1, None), ("next to a cell with code", "c2", 2, "c1"), ("in the first cell, code above", "c1", 1, "abc")):
    n, te = coded(w, also); was = show(te); check(f"(set up: empty code {name})", te._is_code_block(blocks(te)[bn]) and blocks(te)[bn].text() == "")
    key(te, BACK); check(f"Backspace: empty code {name} is off", not te._is_code_block(blocks(te)[bn]) and show(te) == was, show(te))
    if also: check(f"… and the code before it stays ({name})", te._is_code_block(line(te, also)))
    key(te, K.Key_Z, CT); check(f"… one Ctrl+Z ({name})", te._is_code_block(blocks(te)[bn]))
    key(te, BACK); typ(te, "x"); f = line(te, "x").begin().fragment().charFormat()
    check(f"… and typing is ordinary ({name})", f.fontFamilies() == [te._note_family()], f.fontFamilies())
n, te = coded("c2"); key(te, K.Key_Return); key(te, BACK)
check("a second empty code line of the cell still goes up", show(te) == A.replace("c2", "-") and te._is_code_block(blocks(te)[2]), show(te))

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAIL'}")
sys.stdout.flush(); os._exit(1 if fails else 0)
