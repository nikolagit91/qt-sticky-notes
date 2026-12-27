"""Guard (review 2026-12 K-259): a line of code that becomes the note's FIRST line stays on screen.

An empty line with a code block below it, Ctrl+Home, Delete: the first line of code was gone until a letter
was typed. Joining the lines gives the line its code font again (K-189), and when Qt writes a line's own
format on the note's first line it drops the line's layout and never makes a new one (O-120, K-258).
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

def rows(te):
    out, b = [], te.document().begin()
    while b.isValid(): out.append(b); b = b.next()
    return out
def texts(te): return [b.text() for b in rows(te)]
def drawn(te): return [b.layout().lineCount() > 0 for b in rows(te)]
def light(n):
    """Light dots (the code's letters) in the first line of the dark box, from a picture of the whole note."""
    te = n.text_edit; te.clearFocus(); pump(); im = n.grab().toImage(); s = im.devicePixelRatio(); te.setFocus(); pump()
    o = te.viewport().mapTo(n, te.viewport().rect().topLeft()); r = te.cursorRect(QTextCursor(rows(te)[0]))
    h = te.cursorRect(QTextCursor(rows(te)[-1])).height()
    dots = [im.pixelColor(int((o.x() + x) * s), int((o.y() + r.top() + y) * s)) for x in range(12, 60) for y in range(h)]
    return sum(1 for q in dots if q.lightness() > 170 and q.saturation() < 60)
def code(above, *lines):
    n, te = new(above); n.resize(300, 220); key(te, K.Key_Return); n._toggle_code_block(); pump()
    for i, t in enumerate(lines):
        if i: key(te, K.Key_Return)
        typ(te, t)
    return n, te
def at(te, pos): select(te, pos, pos)
def every(te): key(te, K.Key_A, CT)

print("── the code moves up to the first line ──", flush=True)
WAYS = (("Delete on the empty line above", "", lambda n, te: (key(te, K.Key_Home, CT), key(te, K.Key_Delete)), ["abc", "def"]),
        ("Backspace at the start of the code", "", lambda n, te: (at(te, 1), key(te, K.Key_Backspace)), ["abc", "def"]),
        ("the text above selected and deleted", "top", lambda n, te: (select(te, 0, 4), key(te, K.Key_Delete)), ["abc", "def"]),
        ("…and cut", "top", lambda n, te: (select(te, 0, 4), key(te, K.Key_X, CT)), ["abc", "def"]),
        ("a letter over the selected line above", "", lambda n, te: (select(te, 0, 1), typ(te, "z")), ["zabc", "def"]),
        ("a letter over everything", "", lambda n, te: (every(te), typ(te, "z")), ["z"]),
        ("Tab over everything", "", lambda n, te: (every(te), key(te, K.Key_Tab)), ["\t"]))
for name, above, act, want in WAYS:
    n, te = code(above, "abc", "def"); before = texts(te)
    act(n, te); pump()
    check(f"{name}: the right text", texts(te) == want, texts(te))
    check(f"{name}: every line is there", all(drawn(te)), drawn(te))
    check(f"{name}: it is code", te._is_code_block(rows(te)[0]) and rows(te)[0].charFormat().fontFamilies() == ["Monospace"], rows(te)[0].charFormat().fontFamilies())
    if want[0].strip(): check(f"{name}: its letters are drawn", light(n) > 5, light(n))
    after = texts(te); left = 0
    while texts(te) != before and left < 3: key(te, K.Key_Z, CT); left += 1
    check(f"{name}: one Ctrl+Z takes it back", texts(te) == before and left == 1 and all(drawn(te)), (left, texts(te), drawn(te)))
    key(te, K.Key_Y, CT); check(f"{name}: Ctrl+Y", texts(te) == after and all(drawn(te)), (texts(te), drawn(te)))

print("── elsewhere nothing changes ──", flush=True)
n, te = new("one"); key(te, K.Key_Return); key(te, K.Key_Return); n._toggle_code_block(); pump(); typ(te, "abc")
at(te, 4); key(te, K.Key_Delete)
check("code below other text: drawn", texts(te) == ["one"] + ["abc"] and all(drawn(te)), (texts(te), drawn(te)))
n, te = code("", "abc"); key(te, K.Key_Home, CT); key(te, K.Key_Delete); m = again(n)
check("the saved note opens the same", texts(m) == ["abc"] and m._is_code_block(rows(m)[0]), texts(m))

print(); print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
