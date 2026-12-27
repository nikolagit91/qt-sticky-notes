"""Guard (review 2026-12 K-216): a double-click drag by a link, in a table cell.

The word glued to a link stays alone until the pointer is past its last letter
(K-155). In a cell the letter's place was counted from the cell's edge, not the
note's, so the link came in half a letter early.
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

L, N, T = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, QEvent.Type
def mouse(te, t, p, b, bs): app.sendEvent(te.viewport(), QMouseEvent(t, QPointF(p), QPointF(te.viewport().mapToGlobal(p)), b, bs, M.NoModifier)); pump()
def dragged(te, word, part):
    """Double-click `word`, move to `part` of the letter at its end (over 1 = past it)."""
    b = line(te, word); p0 = b.position() + b.text().index(word)
    def x(i): c = QTextCursor(te.document()); c.setPosition(i); return te.cursorRect(c)
    y, a, u, v = x(p0).center().y(), x(p0).x() + 2, x(p0 + len(word) - 1).x(), x(p0 + len(word)).x()
    te._dbl_ms = 0; at, to = QPoint(a, y), QPoint(round(u + part * (v - u)), y)
    mouse(te, T.MouseButtonPress, at, L, L); mouse(te, T.MouseButtonRelease, at, L, N); mouse(te, T.MouseButtonDblClick, at, L, L)
    mouse(te, T.MouseMove, QPoint(a + 3, y), N, L); mouse(te, T.MouseMove, to, N, L)
    got = te.textCursor().selectedText(); mouse(te, T.MouseButtonRelease, to, L, N); te._dbl_ms = 0; return got
A = 'abc<a href="https://e.org/x">link tu</a>'
for where, h in (("an ordinary line", f"<p>{A}</p>"), ("the 1st column", f"<table><tr><td>{A}</td><td>z</td></tr></table>"),
                 ("the 2nd column", f"<table><tr><td>lijevo nesto dugo</td><td>{A}</td></tr></table>")):
    for part, want in ((0.3, "abc"), (0.75, "abc"), (1.4, "abclink tu")):
        n, te = new(); n.resize(500, 300); pump(); paste(te, h); got = dragged(te, "abc", part)
        check(f"{where}: pointer at {part} of the last letter", got == want, got)

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAIL'}")
sys.stdout.flush(); os._exit(1 if fails else 0)
