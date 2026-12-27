"""Guard (review 2026-12 K-263): a table in a sub-list keeps its columns when only an empty item goes on below it.

A list with a table in its middle is saved in parts when it would not read back the same (K-205, K-254).
That check compared the list level of the lines with text only: with the list going on below the table in
an EMPTY item, the table came back with one column, the second one's text in the first cell, and the check
saw nothing.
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

S = QTextListFormat.Style
def outline(*items):
    """Items (level, text), typed with Enter, Tab and Shift+Tab."""
    n, te = new(); n._fmt_bullet(S.ListDisc); pump(); at = 1
    for i, (level, text) in enumerate(items):
        if i: key(te, K.Key_Return)
        while at < level: key(te, K.Key_Tab); at += 1
        while at > level: key(te, K.Key_Tab, SH); at -= 1
        typ(te, text)
    return n, te
def end_of(te, word):
    b = te.document().begin()
    while b.text() != word: b = b.next()
    at = b.position() + b.length() - 1; select(te, at, at)
def texts(te): return [row for row in grid(te) if row[2].strip()]

CELLS = {"item": "<ul><li>c1</li></ul>", "two items": "<ul><li>c1</li><li>c2</li></ul>",
         "item with a sub-item": "<ul><li>c1<ul><li>c2</li></ul></li></ul>", "text": "c1"}
LISTS = {"sub-list": [(1, "one"), (2, "above"), (2, "below"), (2, "")],
         "third level": [(1, "one"), (2, "two"), (3, "above"), (3, "below"), (3, "")],
         "top level": [(1, "one"), (1, "above"), (1, "below"), (1, "")]}
for where, items in LISTS.items():
    for cell, html in CELLS.items():
        for last in ("", "end"):
            n, te = outline(*items[:-1], (items[-1][0], last))
            end_of(te, "above"); paste(te, f"<table><tr><td>{html}</td><td>x</td></tr></table>", "c1\tx")
            end_of(te, "below"); n._fmt_bullet(None); pump()
            was = texts(te); te = again(n)
            name = f"{where}, first cell: {cell}, last item {'with text' if last else 'empty'}"
            check(f"{name}: set-up, two columns", [r[0][:2] for r in was if r[2] == "x"] == [(1, 2)], was)
            check(f"{name}: comes back the same", texts(te) == was, (was, texts(te)))

# the lost column can be an empty one too: no text of it to compare
for where, items in LISTS.items():
    n, te = outline(*items); end_of(te, "above")
    paste(te, "<table><tr><td><ul><li>c1</li></ul></td><td></td></tr></table>", "c1")
    end_of(te, "below"); n._fmt_bullet(None); pump(); was = texts(te); te = again(n)
    check(f"{where}, empty second column: comes back the same", texts(te) == was and (1, 2) in [r[0][:2] for r in was if r[0]], (was, texts(te)))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush(); os._exit(1 if fails else 0)
