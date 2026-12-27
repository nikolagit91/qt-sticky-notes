"""Guard (review 2026-12 K-209): code that is a table cell's first line stays alone in the cell.

Reading the note, Qt gives the cell the background of its first line — the code
block's marker. The next save wrote it as the cell's (<td bgcolor="transparent">),
and the next reading gave it to EVERY line in the cell: an ordinary line below
the code became code after the second restart.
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
def lines(te):
    return [("code" if te._is_code_block(b) else "", b.text())
            for b in (te.document().findBlockByNumber(i) for i in range(te.document().blockCount())) if b.text()]
def in_cell(cell, how):
    n, te = new("prije"); key(te, K.Key_Return); paste(te, T, "A B 1 2")
    b = te.document().begin()
    while b.text() != cell: b = b.next()
    p = b.position(); select(te, p + 1, p + 1); key(te, K.Key_Return); typ(te, "ispod"); select(te, p + 1, p + 1)
    if how == "{ }": n._toggle_code_block(); pump()
    else: key(te, K.Key_Home); paste(te, '<pre style="background:#eee">kod1\nkod2</pre>', "kod1\nkod2")
    return n, te
for how in ("{ }", "pasted code"):
    for cell in ("A", "2"):
        n, te = in_cell(cell, how); first = lines(te); x = n; seen = []
        for _ in range(3):
            x = StickyNote(app, "again", json.loads(json.dumps(x.get_data()))); seen.append(lines(x.text_edit))
        check(f"{how} as cell {cell}'s first line: after three restarts the line below is still plain",
              all(s == first for s in seen) and ("", "ispod") in first, (first, seen))
        check(f"…and the saved cell has no background of its own", 'bgcolor="transparent"' not in x.get_data()["content"])
OLD = ('<table><tr><td bgcolor="transparent"><p style="background-color:transparent;"><span style=" font-family:\'Monospace\';">kod</span></p>'
       '<p>ispod</p></td><td>B</td></tr></table>')
te = load(OLD).text_edit
check("a note saved so already: the plain line in the cell is plain again", lines(te) == [("code", "kod"), ("", "ispod"), ("", "B")], lines(te))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
