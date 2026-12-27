"""Guard (review 2026-12 O-106): Ctrl+C keeps the bullets of a list next to a table.

As when saved (K-210): Qt leaves out an empty first item behind a table's or a
cell's mark, and the list with it. Copied from an ordinary line, a list item or
a code line — each goes its own way. A copy with no such item stays Qt's own.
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

T = '<table border=1><tr><td>A</td><td>B</td></tr></table>'
def levels(te):
    return [((b.textList().format().indent() if b.textList() else 0), te._is_code_block(b), b.text())
            for b in (te.document().findBlockByNumber(i) for i in range(te.document().blockCount())) if b.text().strip()]
def note(first):
    """`first` line, a table, then an empty bullet and two more right below it."""
    n, te = new("prije"); app._code_blocks = True
    if first == "a code line": n._toggle_code_block(); pump(); key(te, K.Key_Return); typ(te, "kod"); key(te, K.Key_Return, CT)
    elif first == "a list item": bullets(te); key(te, K.Key_Return); typ(te, "stavka"); key(te, K.Key_Return); key(te, K.Key_Return)
    else: key(te, K.Key_Return)
    paste(te, T, "A B"); key(te, K.Key_End, CT); bullets(te); typ(te, "dva"); key(te, K.Key_Return); typ(te, "tri")
    key(te, K.Key_Up); key(te, K.Key_Home); key(te, K.Key_Return)
    return n, te
for first in ("an ordinary line", "a list item", "a code line"):
    n, te = note(first); before = levels(te)
    check(f"setup: from {first} — a list below the table, its first item empty", te._skipped_empty_items(te.document()) and before[-1][0] == 1, before)
    te.selectAll(); key(te, K.Key_C, CT); n2, t2 = new(); key(t2, K.Key_V, CT)
    check(f"copied from {first}: the bullets come along", levels(t2) == before, (before, levels(t2)))
n, te = new("prije"); key(te, K.Key_Return); paste(te, T, "A B"); b = te.document().begin()
while b.text() != "B": b = b.next()
select(te, b.position() + 1, b.position() + 1); bullets(te); key(te, K.Key_Home); key(te, K.Key_Return); before = levels(te)
te.selectAll(); key(te, K.Key_C, CT); n2, t2 = new(); key(t2, K.Key_V, CT)
check("an empty first item in a cell: the same", before[-1][0] == 1 and levels(t2) == before, (before, levels(t2)))
from PyQt6.QtWidgets import QTextEdit
n, te = note("an ordinary line"); te.setAlignment(Qt.AlignmentFlag.AlignLeft); c = QTextCursor(te.document().begin()); f = c.blockFormat(); f.setAlignment(Qt.AlignmentFlag.AlignCenter); c.setBlockFormat(f); select(te, 1, 4)
check("a copy without that item is Qt's own", te.createMimeDataFromSelection().html() == QTextEdit.createMimeDataFromSelection(te).html())
te.selectAll(); mine, qt = te.createMimeDataFromSelection(), QTextEdit.createMimeDataFromSelection(te)
check("plain text and the other formats stay", mine.text() == qt.text() and set(mine.formats()) == set(qt.formats()) and mine.formats()[0] != "text/markdown",
      (mine.formats(), qt.formats()))
check("the note itself is untouched", levels(te)[-1][0] == 1 and te._skipped_empty_items(te.document()))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
