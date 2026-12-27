"""Guard (review 2026-12 O-123): Ctrl+Z right after opening a note gives its first line back as it was.

Qt does not record the first line's own format for Ctrl+Z (K-134); the note keeps it itself, from the first
key or click on (O-120). With a toolbar button as the very first action there was nothing kept yet: an empty
"1." of size 30 came back at 13, an empty code block with the note's font.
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

def opened(n):
    """The note as it opens from the file: nothing clicked, no key pressed yet."""
    d = json.loads(json.dumps(n.get_data())); d["id"] = "o%d" % len(app.notes)
    m = StickyNote(app, d["id"], d); app.notes[d["id"]] = m; m.show(); pump(); return m, m.text_edit
def first(te):
    b = te.document().begin(); f = b.charFormat()
    return (b.textList() is not None, te._is_code_block(b), f.fontPointSize(), f.fontFamilies(), round(b.layout().boundingRect().height()))
def undone(name, n, action):
    m, te = opened(n); before = first(te); action(m); pump(); changed = first(te)
    te.setFocus(); key(te, K.Key_Z, CT)
    check(name, changed != before and first(te) == before, (before, changed, first(te)))

S = QTextListFormat.Style; app._code_blocks = True
print("a toolbar button first, then Ctrl+Z:")
for name, style in (("number", S.ListDecimal), ("bullet", S.ListDisc)):
    n, te = new(); n._fmt_bullet(style); n._apply_font_size(30)
    undone(f"an empty {name} of size 30, list removed", n, lambda m: m._fmt_bullet(None))
n, te = new(); n._toggle_code_block()
undone("an empty code block, { } off", n, lambda m: m.btn_code.click())
n, te = new(); n._toggle_code_block(); typ(te, "ab")
undone("a code block with text, { } off", n, lambda m: m.btn_code.click())
n, te = new(); typ(te, "abc")
undone("a plain line made a number", n, lambda m: m._fmt_bullet(S.ListDecimal))

print("opening alone changes nothing:")
n, te = new(); n._fmt_bullet(S.ListDecimal); n._apply_font_size(30); m, te = opened(n)
check("nothing to undo", not te.document().isUndoAvailable()); a = first(te); key(te, K.Key_Z, CT)
check("Ctrl+Z then does nothing", first(te) == a, (a, first(te)))

print(); print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
