"""Guard (review 2026-12 K-212): the chip of inline code in a table cell is under its own text.

Qt gives a line in a cell the CELL's coordinates; taken as the note's, every
chip in a table was drawn at the first column — under another cell's text.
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

app._code_blocks = True
def ink_left(te, b, at):
    """Where the letter at `at` really stands: from the caret, which knows the cell."""
    c = QTextCursor(te.document()); c.setPosition(b.position() + at); return te.cursorRect(c)
def block(te, text):
    b = te.document().begin()
    while b.isValid() and b.text() != text: b = b.next()
    return b
def chip(n, te, text, a, z):
    b = block(te, text); select(te, b.position() + a, b.position() + z); n._toggle_inline_code(); pump()
    return b, te._inline_run_rects()
for attrs in ("", ' border="1" cellpadding="6"'):
    for text in ("Header text", "Drugi", "lijevo", "sredina", "zadnja"):
        n, te = new(); n.resize(440, 300); pump()
        paste(te, f'<table{attrs}><tr><th>Header text</th><th>Drugi</th></tr><tr><td>lijevo</td><td>sredina</td></tr><tr><td>c</td><td>zadnja</td></tr></table>')
        b, r = chip(n, te, text, 1, 4); a, z = ink_left(te, b, 1), ink_left(te, b, 4)
        check(f"'{text}' in a table{' with a border' if attrs else ''}: the chip is under its letters",
              len(r) == 1 and abs(r[0].left() - a.x()) < 4 and abs(r[0].right() - z.x()) < 4 and abs(r[0].top() - a.y()) < 2, (r, a, z))
n, te = new("obican red"); b, r = chip(n, te, "obican red", 1, 4); a, z = ink_left(te, b, 1), ink_left(te, b, 4)
check("outside a table: as before", len(r) == 1 and abs(r[0].left() - a.x()) < 4 and abs(r[0].right() - z.x()) < 4, (r, a, z))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
