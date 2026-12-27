"""Guard (K-221, review 2026-12 pass 7 comb 8): actions on a selection in a table.

A selection over a table's COLUMN is a rectangle: Qt marks the column's cells, but
selectionStart..selectionEnd runs through the cells beside it. Our actions walked that
run: B/I/U/S never came off, the size, ☑, bullets and code changed cells that were not
selected and left out the last one that was, and a ticked row in a cell beside the
column refused typing.
The mark between two cells is no letter either: taken as one it selects BOTH cells, so
"Default colour" over a whole table wrote one format over them (links and bold gone),
and a text colour painted the links.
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
from sticky_notes.widgets import NoteTextEdit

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
def runs(te):
    """[(text, format)] of every run of letters."""
    out = []
    for b in lines(te):
        it = b.begin()
        while not it.atEnd():
            out.append((it.fragment().text(), it.fragment().charFormat())); it += 1
    return out

T = "<table><tr><td>a1</td><td>b1</td></tr><tr><td>a2</td><td>b2</td></tr><tr><td>a3</td><td>b3</td></tr></table>"
A, B, ALL = ["a1", "a2", "a3"], ["b1", "b2", "b3"], ["a1", "a2", "a3", "b1", "b2", "b3"]
def column(html=T, first="a1", last="a3", back=False):
    n, te = new("top"); key(te, K.Key_Return); paste(te, html); pick(te, first, last, back)
    return n, te
def pick(te, first="a1", last="a3", back=False):
    p, q = at(te, first), at(te, last) + len(last)
    select(te, q, p) if back else select(te, p, q)
    assert te.textCursor().hasComplexSelection()
def cells(te, has):
    """The cells' texts whose letters satisfy `has`(format, line)."""
    out = []
    for b in lines(te):
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1
            t = f.text().replace("\u00a0", " ").strip("☐☑ ")
            if t and has(f.charFormat(), b): out.append(t)
    return sorted(out)

print("== B / I / U / S: on, off, on")
for name, k, has in (("B", K.Key_B, lambda f, b: f.fontWeight() >= 600), ("I", K.Key_I, lambda f, b: f.fontItalic()),
                     ("U", K.Key_U, lambda f, b: f.fontUnderline()), ("S", K.Key_S, lambda f, b: f.fontStrikeOut())):
    for back in (False, True):
        n, te = column(back=back); got = []
        for _ in range(3): key(te, k, CT); got.append(cells(te, has))
        check(f"{name}{' (selected upwards)' if back else ''}", got == [A, [], A], got)

print("== size, inline code, code, ☑, bullets: the selected cells, all of them")
size = lambda f, b: f.fontPointSize() == 24
n, te = column(); n._apply_font_size(24, te.textCursor()); check("size 24", cells(te, size) == A, cells(te, size))
check("the column stays selected", te.textCursor().selectedTableCells() == (0, 3, 0, 1), te.textCursor().selectedTableCells())
big = lambda f, b: n._effective_point_size(f) > 13
n, te = column(); n._change_font_size(+1); n._change_font_size(+1); check("▲▲", cells(te, big) == A, cells(te, big))
def twice(name, act, has, off=True):
    n, te = column(); act(n); one = cells(te, has); check(name, one == A, one)
    if off: pick(te); act(n); two = cells(te, has); check(f"{name} off again", two == [], two)
    key(te, K.Key_Z, CT)
    if off: key(te, K.Key_Z, CT)
    check(f"{name}: Ctrl+Z", cells(te, has) == [], cells(te, has))
twice("inline code", lambda n: n._toggle_inline_code(), lambda f, b: NoteTextEdit._is_inline_code(f))
twice("code block", lambda n: n._toggle_code_block(), lambda f, b: NoteTextEdit._is_code_block(b))
twice("☑", lambda n: n._toggle_checklist(), lambda f, b: b.text()[:1] == "☐")
twice("bullets", lambda n: n._fmt_bullet(QTextListFormat.Style.ListDisc), lambda f, b: b.textList() is not None, off=False)
n, te = column(); n._fmt_bullet(QTextListFormat.Style.ListDecimal)
nums = [b.textList().itemText(b) for b in lines(te) if b.textList()]
check("each cell counts from 1, as after a restart", nums == ["1."] * 3, nums)
pick(te); n._fmt_bullet(None); check("list removed", not any(b.textList() for b in lines(te)))
n, te = column(); select(te, at(te, "b2"), at(te, "b2")); n._fmt_bullet(QTextListFormat.Style.ListDisc); pick(te); n._fmt_bullet(None)
check("a list beside the column stays", [b.text() for b in lines(te) if b.textList()] == ["b2"])
n, te = column(T.replace("a2", "")); n._apply_font_size(24, te.textCursor())
empty = [b for b in lines(te) if not b.text() and QTextCursor(b).currentTable()]
check("an empty cell in the column too", empty and empty[0].charFormat().fontPointSize() == 24)

def numbers(te): return {b.text(): b.textList().itemText(b) for b in lines(te) if b.textList()}
DEC, DISC = QTextListFormat.Style.ListDecimal, QTextListFormat.Style.ListDisc
n, te = column(); caret(te, at(te, "a1")); n._fmt_bullet(DISC); pick(te); n._fmt_bullet(DEC)
check("a list in the first cell does not take in the others", numbers(te) == {t: "1." for t in A}, numbers(te))
n, te = column(); select(te, at(te, "a1"), at(te, "b3") + 2); te.textCursor().createList(DEC); pump()   # one list over all cells
pick(te); n._fmt_bullet(DISC)
got = {b.text(): b.textList().format().style() for b in lines(te) if b.textList()}
check("one list over all cells: only the column changes", got == {**{t: DISC for t in A}, **{t: DEC for t in B}}, got)

print("== a merged cell that begins beside the column is not in it (as in Qt)")
n, te = new("top"); key(te, K.Key_Return)
paste(te, "<table><tr><td>a1</td><td>b1</td></tr><tr><td colspan=2>wide</td></tr><tr><td>a3</td><td>b3</td></tr></table>")
got = []
for _ in range(3):
    pick(te, "b1", "b3"); key(te, K.Key_B, CT); got.append(cells(te, lambda f, b: f.fontWeight() >= 600))
check("B on, off, on", got == [["b1", "b3"], [], ["b1", "b3"]], got)

print("== a ticked row")
def tick(te, t):
    select(te, at(te, t), at(te, t)); te.toggle_checklist(); te.toggle_checkbox(lines_at(te, t).position())
def lines_at(te, t): return te.document().findBlock(at(te, t))
n, te = column(); tick(te, "b2"); pick(te); typ(te, "x")
check("beside the column: typing works", "x" in te.toPlainText() and "a1" not in te.toPlainText() and "☑" in te.toPlainText(), repr(te.toPlainText()))
n, te = column(); tick(te, "b2"); pick(te); paste(te, None, "NEW")
check("beside the column: paste works", "NEW" in te.toPlainText() and "☑" in te.toPlainText(), repr(te.toPlainText()))
n, te = column(); tick(te, "a2"); pick(te); typ(te, "x")
check("in the column: locked", "x" not in te.toPlainText() and "a1" in te.toPlainText(), repr(te.toPlainText()))
for name, act in (("Delete", lambda te: key(te, K.Key_Delete)), ("Ctrl+X", lambda te: key(te, K.Key_X, CT))):
    for start in ("a1", "end of a1"):
        n, te = column(); tick(te, "a1")
        p = at(te, "a1") + (2 if start != "a1" else 0); select(te, p, at(te, "a3") + 2); act(te)
        left = [b.text() for b in lines(te) if b.text()]
        check(f"{name} from {start}, ticked: the column goes, nothing else", left == ["top", "b1", "b2", "b3"], left)
        key(te, K.Key_Z, CT); check("  one Ctrl+Z", all(t in te.toPlainText() for t in ALL), repr(te.toPlainText()))

for k, m in ((K.Key_Delete, M.NoModifier), (K.Key_X, CT)):
    n, te = column(); tick(te, "a3"); app.clipboard().setText("-"); pick(te); key(te, k, m)
    left = [b.text() for b in lines(te) if b.text()]
    check(f"the last one ticked, {'Ctrl+X' if m else 'Delete'}: it goes with the column", left == ["top", "b1", "b2", "b3"], left)
    if m:
        got = app.clipboard().text().replace("\u00a0", " ").split()
        check("  and all of it is on the clipboard", got == ["a1", "a2", "☑", "a3"], got)

print("== colour, default colour, underline: links stay links")
LT = ('<table><tr><td>a1 <a href="https://e.org/1">L1</a> end</td><td><span style="color:#2e7d32"><b>b1</b></span> '
      '<a href="https://e.org/2">L2</a></td></tr><tr><td>a2</td><td><span style="color:#2e7d32">b2</span></td></tr></table>')
ink = lambda f: f.foreground().color().name() if f.foreground().style() != Qt.BrushStyle.NoBrush else ""
def fmts(te): return {t.strip(): (ink(f), f.isAnchor(), f.fontWeight() >= 600, f.fontUnderline()) for t, f in runs(te) if t.strip() in ("a1", "L1", "b1", "L2", "a2", "b2", "end")}
BLUE = "#1a73e8"
def act_on(whole, act):
    n, te = new("top"); key(te, K.Key_Return); paste(te, LT)
    if whole: key(te, K.Key_A, CT)
    else: pick(te, "a1", "a2")
    was = fmts(te); act(n); got = fmts(te); key(te, K.Key_Z, CT)
    check("  one Ctrl+Z brings it back", fmts(te) == was, fmts(te))
    return was, got
for whole in (False, True):
    who = "everything" if whole else "a column"
    was, got = act_on(whole, lambda n: n._apply_default_text_color())
    want = dict(was)
    if whole: want["b1"] = ("",) + was["b1"][1:]; want["b2"] = ("",) + was["b2"][1:]
    check(f"default colour on {who}", got == want, got)
    was, got = act_on(whole, lambda n: n._apply_text_color("#e53935"))
    want = {t: (("#e53935",) + v[1:] if t in (("a1", "a2", "end", "b1", "b2") if whole else ("a1", "a2", "end")) else v) for t, v in was.items()}
    check(f"colour on {who}", got == want, got)
    was, got = act_on(whole, lambda n: n._fmt_underline())
    want = {t: (v[:3] + (True,) if whole or t in ("a1", "a2", "end") else v) for t, v in was.items()}
    check(f"underline on {who}", got == want, got)
n, te = new("top"); key(te, K.Key_Return); paste(te, "<table><tr><td><ul><li>i1</li></ul></td><td>b</td></tr></table>")
key(te, K.Key_A, CT); n._apply_text_color("#e53935")
check("the marker of a cell's last item takes the colour too", ink(lines_at(te, "i1").charFormat()) == "#e53935", ink(lines_at(te, "i1").charFormat()))

print("== every column bold, then all: Ctrl+B takes it off")
n, te = column()
key(te, K.Key_B, CT); pick(te, "b1", "b3"); key(te, K.Key_B, CT); select(te, at(te, "a1"), at(te, "b3") + 2); key(te, K.Key_B, CT)
bold = lambda f, b: f.fontWeight() >= 600
check("off at the first press", cells(te, bold) == [], cells(te, bold))

print("== O-115: marker room ends with the cell")
LS = "<table><tr><td><ul><li>a1</li><li>a2</li></ul></td><td><ul><li>b1</li></ul></td></tr></table>"
n, te = new(); paste(te, LS); select(te, at(te, "a1"), at(te, "a1") + 2); n._apply_font_size(60, te.textCursor())
m = {b.text(): b.blockFormat().leftMargin() for b in lines(te) if b.textList()}
check("the cell's own list shares it", m["a1"] == m["a2"] > 0, m)
check("the next cell's list does not", m["b1"] == 0, m)

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
