"""Guard (review 2026-12 K-256, K-257): a colour reaches the empty line below a table, and "Default colour" takes it off list numbers and empty lines too.

Since K-221 a selection is written piece by piece, and the last piece — an empty line right below a
table — got nothing: Ctrl+A + a colour or U, and what was typed there had neither. The empty first line
above a table did get it, but Qt keeps the note's first line out of Ctrl+Z, so it stayed coloured.
"Default colour" left the line's own format alone: the numbers 2., 3. stayed red, and so did what was
typed in an empty line or cell.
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

RED = "#e53935"
TABLE = "<table border=1><tr><td>a</td><td></td></tr><tr><td>c</td><td>d</td></tr></table>"
def rows(te):
    out, b = [], te.document().begin()
    while b.isValid(): out.append(b); b = b.next()
    return out
def own(b):
    """The colour in the line's own format — the one its number is drawn in; None = the note's ink."""
    f = b.charFormat()
    return f.foreground().color().name() if f.foreground().style() != Qt.BrushStyle.NoBrush else None
def owns(te): return [(own(b), b.charFormat().fontUnderline()) for b in rows(te)]
def typed(te, number):
    """(colour, underlined) of a letter typed at the start of the text of line `number`."""
    b = rows(te)[number]; p = te._text_start(b); select(te, p, p); typ(te, "x")
    c = te.textCursor(); f = c.charFormat(); key(te, K.Key_Backspace)
    return (f.foreground().color().name() if f.foreground().style() != Qt.BrushStyle.NoBrush else None, f.fontUnderline())
def every(te): key(te, K.Key_A, CT)
def red(n): n._apply_text_color(RED); pump()
def default(n): n._apply_default_text_color(); pump()
def with_table(after=None):
    n, te = new(); paste(te, TABLE)
    if after: after(n); pump()
    return n, te
def numbered(*items):
    n, te = new(); n._fmt_bullet(QTextListFormat.Style.ListDecimal); pump()
    for i, t in enumerate(items):
        if i: key(te, K.Key_Return)
        typ(te, t)
    return n, te

print("── K-256: the empty line below a table ──", flush=True)
for name, after in (("an empty line", None), ("an empty bullet", lambda n: n._fmt_bullet(QTextListFormat.Style.ListDisc)),
                    ("two empty lines", lambda n: key(n.text_edit, K.Key_Return))):
    n, te = with_table(after); every(te); red(n)
    check(f"Ctrl+A + red reaches {name} below the table", typed(te, 5)[0] == RED, typed(te, 5))
    n, te = with_table(after); every(te); n._fmt_underline(); pump()
    check(f"Ctrl+A + U reaches {name} below the table", typed(te, 5)[1], typed(te, 5))
n, te = with_table(); every(te); red(n)
end = te.document().characterCount() - 1; select(te, end, end); typ(te, "red")
check("…and what was typed there is red in the saved note", again(n).document().lastBlock().begin().fragment().charFormat().foreground().color().name() == RED)
n, te = with_table(); d = rows(te)[4]; select(te, d.position(), te.document().characterCount() - 1); red(n)
check("a selection from the last cell down to it too", typed(te, 5)[0] == RED)
def cells_and_list():
    n, te = new(); paste(te, TABLE.replace("<td>a</td>", "<td><p>a1</p><p>a2</p></td>"))
    n._fmt_bullet(QTextListFormat.Style.ListDecimal); pump(); typ(te, "one"); key(te, K.Key_Return); typ(te, "two")
    return n, te
n, te = cells_and_list(); every(te); red(n)
check("the first number below the table and a cell's first line too", [own(b) for b in rows(te)] == [None] + [RED] * 7, owns(te))
every(te); default(n)
check("…and Default colour takes it off", [own(b) for b in rows(te)] == [None] * 8, owns(te))
n, te = cells_and_list(); select(te, rows(te)[1].position(), rows(te)[3].position()); red(n)
check("two cells: nothing outside them", [own(b) for b in rows(te)] == [None] + [RED] * 3 + [None] * 4, owns(te))
n, te = with_table(lambda n: typ(n.text_edit, "below")); d = rows(te)[4]
select(te, d.position(), rows(te)[5].position()); red(n)
check("a line with text that only ends the selection stays as it was", own(rows(te)[5]) is None and typed(te, 5)[0] is None)

def links_below():
    """An empty line below the table, then two items that start with a link."""
    n = load(TABLE + "<ol>" + '<li><a href="https://e.org/">there</a> and</li>' * 2 + "</ol>")
    n.show(); n.text_edit.setFocus(); pump(); return n, n.text_edit
n, te = links_below(); before = owns(te); every(te); red(n)
check("items that start with a link keep their numbers, the empty line above them does not",
      [o == b for o, b in zip(owns(te), before)][5:] == [False, True, True], (before, owns(te)))
every(te); default(n)
check("…and Default colour leaves the two alone as well", owns(te)[5:] == [(None, False)] + before[6:], (before, owns(te)))
n, te = links_below(); p = rows(te)[5].position(); select(te, p, p); key(te, K.Key_Delete); before = owns(te)
check("(a link right below the table)", rows(te)[5].text() == "there and", [b.text() for b in rows(te)])
every(te); red(n)
check("a link right below the table: its number keeps its colour too", owns(te)[5:] == before[5:], (before, owns(te)))

print("── one Ctrl+Z brings every line back, the first one included ──", flush=True)
for name, act in (("red", red), ("U", lambda n: (n._fmt_underline(), pump()))):
    n, te = with_table(); before = owns(te); every(te); act(n); key(te, K.Key_Z, CT)
    check(f"{name}, Ctrl+Z: as before", owns(te) == before, owns(te))
    check(f"{name}, Ctrl+Z: typed in the first line is plain", typed(te, 0) == (None, False), typed(te, 0))

print("── K-257: Default colour ──", flush=True)
n, te = numbered("one", "two", "three"); every(te); red(n)
check("(the numbers are red)", [own(b) for b in rows(te)][1:] == [RED, RED])
coloured = owns(te); every(te); default(n)
check("no number keeps the colour", [own(b) for b in rows(te)] == [None] * 3, owns(te))
key(te, K.Key_Z, CT)
check("one Ctrl+Z brings it back", owns(te) == coloured, owns(te))
n, te = numbered("one", "two", "three"); every(te); red(n)
b = rows(te)[1]; select(te, b.position() - 1, b.position() + 3); default(n)
check("only in the selected lines", [own(b) for b in rows(te)][1:] == [None, RED], owns(te))

n, te = new("abc"); key(te, K.Key_Return); key(te, K.Key_Return); typ(te, "def"); key(te, K.Key_Return)
every(te); red(n); every(te); default(n)
check("typed in an empty line: the note's ink", [typed(te, i)[0] for i in (1, 3)] == [None, None], [typed(te, i) for i in (1, 3)])
check("…and in the saved note", [typed(again(n), i)[0] for i in (1, 3)] == [None, None])
n, te = with_table(); every(te); red(n); every(te); default(n)
check("typed in an empty cell and around the table too", [typed(te, i)[0] for i in (0, 2, 5)] == [None] * 3, [typed(te, i) for i in (0, 2, 5)])

n, te = new("a"); app._code_blocks = True; n._toggle_code_block(); pump()
key(te, K.Key_Return); key(te, K.Key_Return); typ(te, "b"); light = te.code_fg_color.name()
every(te); red(n); every(te); default(n)
check("an empty code line has the code colour", own(rows(te)[1]) == light and typed(te, 1)[0] == light, owns(te))
n, te = new(); n._toggle_checklist(); typ(te, "a"); key(te, K.Key_Return); typ(te, "b"); before = owns(te)
every(te); red(n); every(te); default(n)
check("checklist lines keep the ink of their boxes", owns(te) == before, (before, owns(te)))

print(); print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
