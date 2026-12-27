"""Guard (review 2026-12 K-248): a table right below a list stays one table when its first cell opens with a deeper item.

Qt takes an item on a deeper level in the next line for a sub-item, and does not see that this line is
already in a table: it wrote the whole table INSIDE the last item above it. Read back, the table fell
into two — after a restart, in a copy of the note (Ctrl+D) and in a pasted copy.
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

def grid(te):
    """(table shape, cell, list level, text) of every line — what must come back."""
    out, b = [], te.document().begin()
    while b.isValid():
        c = QTextCursor(b); t = c.currentTable()
        out.append(((t.rows(), t.columns(), t.cellAt(c).row(), t.cellAt(c).column()) if t else None,
                    b.textList().format().indent() if b.textList() else 0, b.text()))
        b = b.next()
    return out
def tables(te): return len([f for f in te.document().rootFrame().childFrames()])
CELL = "<ul><li>jabuke<ul><li>crvene</li><li>zelene</li></ul></li></ul>"
def table(first=CELL, second="voće"):
    return f"<table border=1><tr><td>{first}</td><td>{second}</td></tr><tr><td>sir</td><td>hladnjak</td></tr></table>"
LIST = "<ul><li>mlijeko</li><li>kruh</li></ul>"
def drop(te, word):
    """Delete the line `word` the way a user does: Home, Shift+Down, Delete."""
    b = te.document().begin()
    while b.text() != word: b = b.next()
    select(te, b.position(), b.position()); key(te, K.Key_Home); key(te, K.Key_Down, SH); key(te, K.Key_Delete)
def note(html):
    n, te = new(); paste(te, html); drop(te, "jabuke"); return n, te

CASES = {"bullets": "<p>Kupiti:</p>" + LIST + table() + "<p>kraj</p>",
         "numbers": ("<p>Kupiti:</p>" + LIST + table() + "<p>kraj</p>").replace("ul>", "ol>"),
         "the note starts with the list": LIST + table(),
         "nothing but the list above": "<p>a</p>" + LIST + "<p>b</p>" + LIST + table() + LIST,
         "two such tables": LIST + table() + "<p>q</p>" + LIST + table(CELL.replace("jabuke", "sok")) + "<p>kraj</p>"}
for name, html in CASES.items():
    n, te = note(html)
    if "sok" in html: drop(te, "sok")
    before, raw, steps = grid(te), te.toHtml(), te.document().availableUndoSteps()
    ones = [i for i, r in enumerate(before) if r[0] and r[2] == "crvene"]
    check(f"setup, {name}: the first cell opens with a deeper item, right below an item",
          ones and all(before[i][1] == 2 and before[i][0][2:] == (0, 0) and before[i - 1][0] is None and before[i - 1][1] == 1 for i in ones), before)
    te2 = again(n)
    check(f"{name}: after a restart the table is whole", grid(te2) == before, (before, grid(te2)))
    n3 = StickyNote(app, "third", json.loads(json.dumps(StickyNote(app, "second", n.get_data()).get_data())))
    check(f"{name}: …and after the next one", grid(n3.text_edit) == before, grid(n3.text_edit))
    n._copy_note(); pump(); copy = list(app.notes.values())[-1]
    check(f"{name}: a copy of the note has it whole", copy is not n and grid(copy.text_edit) == before, grid(copy.text_edit))
    check(f"{name}: saving leaves the note and its undo alone", te.toHtml() == raw and te.document().availableUndoSteps() == steps)
    te.selectAll(); pump(); key(te, K.Key_C, CT); clip = app.clipboard().mimeData().html()
    m, tm = new(); key(tm, K.Key_V, CT)
    want = [r for r in before if r[2]]
    check(f"{name}: copied and pasted it is whole", [r for r in grid(tm) if r[2]] == want and tables(tm) == tables(te), grid(tm))
    marks = lambda s: [hex(ord(ch)) for ch in s if 0xE000 <= ord(ch) <= 0xF8FF or 0xFDD0 <= ord(ch) <= 0xFDEF]
    check(f"{name}: nothing of ours is left in the file or the clipboard", not marks(n.get_data()["content"] + clip), marks(n.get_data()["content"] + clip))

# A list that goes on below the table keeps counting.
n, te = note("<ol><li>a</li><li>b</li></ol>" + table() + "<p>kraj</p>")
b = te.document().begin()
while b.text() != "kraj": b = b.next()
te.document().begin().textList().add(b); pump()
number = lambda t: next(x.textList().itemNumber(x) for x in (t.document().findBlockByNumber(i) for i in range(t.document().blockCount())) if x.text() == "kraj")
check("setup: the list goes on below the table", number(te) == 2, number(te))
back = again(n)
check("the list goes on below the table: whole, and its number is kept", grid(back) == grid(te) and number(back) == 2, (number(back), grid(back)))

# Text typed over the only item of the cell, in a note opened from its file.
n = load("<p>Kupiti:</p>" + LIST + table("<ul><ul><li>x</li></ul></ul>") + "<p>kraj</p>"); te = n.text_edit; n.show(); te.setFocus(); pump()
x = te.document().findBlockByNumber(3); select(te, x.position(), x.position() + 1); key(te, K.Key_Delete); typ(te, "crvene"); before = grid(te)
check("setup: typed into the cell", before[3][1:] == (2, "crvene") and before[2][1] == 1, before)
check("typed into the cell: whole after a restart", grid(again(n)) == before, grid(again(n)))
te.selectAll(); m, tm = new(); tm.insertFromMimeData(te.createMimeDataFromSelection()); pump()
check("typed into the cell: copied whole", [r for r in grid(tm) if r[2]] == [r for r in before if r[2]], grid(tm))

# An item with a real sub-list is not pulled apart from it because there is a table in the note.
n = load("<ol><li>a<ol><li>b</li></ol></li><li>c</li></ol>" + table("a"))
def numbers(te): return [(b.text(), b.textList().itemNumber(b)) for b in (te.document().findBlockByNumber(i) for i in range(te.document().blockCount())) if b.textList()]
check("a real sub-list: saved inside its item, numbers kept", numbers(again(n)) == [("a", 0), ("b", 0), ("c", 1)]
      and n.text_edit._items_above_list_tables(n.text_edit.document()) == [], numbers(again(n)))

# What was right stays right.
for name, html in {"same level": LIST + table("<ul><li>x</li></ul>"), "a line between": LIST + "<p>q</p>" + table("a"),
                   "text in the first cell": LIST + table("a"), "the list in the second cell": LIST + table("a", CELL)}.items():
    n, te = new(); paste(te, html); before = grid(te)
    check(f"{name}: as before", grid(again(n)) == before, (before, grid(again(n))))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
