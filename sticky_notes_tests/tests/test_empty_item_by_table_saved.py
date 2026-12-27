"""Guard (review 2026-12 K-210): a list whose first item is empty keeps its bullets next to a table.

Qt leaves an empty line out of the HTML when it stands right behind a table's or
a cell's mark: the note's first line above a table, the line right below a
table, a cell's first line. A list opens (<ul>) at its first item — with that
item left out, the whole list was read back as plain lines, bullets and numbers
gone. "Copy Note" the same.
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
def look(te):
    """[(list item?, code line?, [(text, colour, family, inline code?, weight, size)])] per line, as seen."""
    out, b = [], te.document().begin()
    while b.isValid():
        runs, it = [], b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            key_ = (c.foreground().color().name() if c.foreground().style().value else "", (c.fontFamilies() or [""])[0].replace("Sans Serif", ""),
                    c.background().style().value != 0, c.font().weight(), c.fontPointSize() or float(te.document().defaultFont().pointSize()))
            if runs and runs[-1][1:] == key_: runs[-1] = (runs[-1][0] + f.text(),) + key_
            else: runs.append((f.text(),) + key_)
        out.append((b.textList() is not None, te._is_code_block(b), runs)); b = b.next()
    return out

T = '<table border=1><tr><td>A</td><td>B</td></tr><tr><td>1</td><td>2</td></tr></table>'
def levels(te):
    """(list level, text) of each line with text — what a restart must give back."""
    return [((b.textList().format().indent() if b.textList() else 0), b.text())
            for b in (te.document().findBlockByNumber(i) for i in range(te.document().blockCount())) if b.text().strip()]
def items(n, te, style=QTextListFormat.Style.ListDisc):
    n._fmt_bullet(style); pump()
    for i, w in enumerate(("jedan", "dva", "tri")):
        if i: key(te, K.Key_Return)
        typ(te, w)
def table_on_top(style):
    n, te = new(); items(n, te, style); select(te, 0, 0); paste(te, T, "A B 1 2"); return n, te
def under_table():
    n, te = new("prije"); key(te, K.Key_Return); paste(te, T, "A B 1 2"); key(te, K.Key_End, CT)
    items(n, te); key(te, K.Key_Home, CT); key(te, K.Key_End, CT); key(te, K.Key_Up); key(te, K.Key_Up); key(te, K.Key_Home); key(te, K.Key_Return)
    return n, te
def in_cell(style):
    n, te = new("prije"); key(te, K.Key_Return); paste(te, T, "A B 1 2")
    b = te.document().begin()
    while b.text() != "B": b = b.next()
    select(te, b.position() + 1, b.position() + 1); n._fmt_bullet(style); pump(); key(te, K.Key_Return); typ(te, "dalje")
    key(te, K.Key_Up); key(te, K.Key_Home); key(te, K.Key_Return)
    return n, te
CASES = {"a table pasted on top of a bulleted note": lambda: table_on_top(QTextListFormat.Style.ListDisc),
         "a table pasted on top of a numbered note": lambda: table_on_top(QTextListFormat.Style.ListDecimal),
         "an empty first item right below a table": under_table,
         "an empty first item in a cell (bullets)": lambda: in_cell(QTextListFormat.Style.ListDisc),
         "an empty first item in a cell (numbers)": lambda: in_cell(QTextListFormat.Style.ListDecimal)}
for name, make in CASES.items():
    n, te = make(); before = levels(te)
    ok = any(l for l, t in before)
    check(f"setup: {name} — a list is there", ok, before)
    check(f"{name}: after a restart the list is still a list", levels(again(n)) == before, (before, levels(again(n))))
    n._copy_note(); pump(); copy = list(app.notes.values())[-1]
    check(f"…and so is the note's copy (Copy Note)", copy is not n and levels(copy.text_edit) == before, (before, levels(copy.text_edit)))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
