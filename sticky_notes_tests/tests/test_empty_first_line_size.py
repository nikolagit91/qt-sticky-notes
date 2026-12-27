"""Guard (review 2026-12 K-258): a size picked on the note's EMPTY first line leaves that line on screen.

A new note, a bullet list, then ▲: the bullet and the caret were gone until a letter was typed. A size
there goes into the line's own format only, and when Qt writes that alone on the note's first line it
drops the line's layout and never makes a new one (O-120).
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

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFontDialog
S = QTextListFormat.Style
def rows(te):
    out, b = [], te.document().begin()
    while b.isValid(): out.append(b); b = b.next()
    return out
def drawn(te): return [b.layout().lineCount() > 0 for b in rows(te)]
def size(te): return round(rows(te)[0].charFormat().fontPointSize())
def height(te): return te.cursorRect(QTextCursor(rows(te)[0])).height()
def ink(n):
    """Dots drawn in the first line's margin. From a picture of the whole note (the text field alone has no paper);
    a fixed strip, as the caret's place is wrong when the line is not laid out."""
    te = n.text_edit; te.clearFocus(); pump(); im = n.grab().toImage(); s = im.devicePixelRatio(); te.setFocus(); pump()
    o = te.viewport().mapTo(n, te.viewport().rect().topLeft()); paper = im.pixelColor(int((o.x() + 2) * s), int((o.y() + 80) * s)).lightness()
    return sum(1 for x in range(0, int(24 * s)) for y in range(0, int(60 * s)) if paper - im.pixelColor(int(o.x() * s) + x, int(o.y() * s) + y).lightness() > 60)
def undo(te): key(te, K.Key_Z, CT)
def redo(te): key(te, K.Key_Y, CT)
def dialog(n, font):
    real = QFontDialog.getFont; QFontDialog.getFont = staticmethod(lambda *a, **k: (font, True))
    try: n._open_full_font_picker(); pump()
    finally: QFontDialog.getFont = real
def times(k, d):
    def act(n):
        for _ in range(k): n._change_font_size(d)
    return act
WAYS = (("▲", times(6, 1), 1), ("▼", times(3, -1), -1), ("30 from the list", lambda n: n._apply_font_size(30), 1),
        ("the font window", lambda n: dialog(n, QFont("Serif", 24)), 1))

print("── an empty first item ──", flush=True)
for style in (S.ListDisc, S.ListDecimal):
    for name, act, way in WAYS:
        n, te = new(); n._fmt_bullet(style); pump(); s0, h0, i0 = size(te), height(te), ink(n)
        act(n); pump(); tag = f"{style.name[4:]}, {name}"; s1 = size(te)
        check(f"{tag}: the line is there", drawn(te) == [True], drawn(te))
        check(f"{tag}: its marker is drawn", i0 > 0 and ink(n) > 0, (i0, ink(n)))
        check(f"{tag}: marker and caret follow", (s1 - s0) * way > 0 and (height(te) - h0) * way > 0, (s0, s1, h0, height(te)))
        h1 = height(te); typ(te, "x")
        check(f"{tag}: a letter typed now changes nothing in the height", height(te) == h1 and size(te) == s1, (h1, height(te), s1, size(te)))
        for _ in range(2): undo(te)
        check(f"{tag}: Ctrl+Z keeps the line", all(drawn(te)), drawn(te))
        for _ in range(2): redo(te)
        check(f"{tag}: Ctrl+Y brings the letter back", rows(te)[0].text() == "x" and all(drawn(te)), (rows(te)[0].text(), drawn(te)))

print("── an empty first line, selected ──", flush=True)
for name, act, way in WAYS[:3]:
    n, te = new(); key(te, K.Key_Return); typ(te, "two"); select(te, 0, 1); h0 = height(te); y0 = te.cursorRect(QTextCursor(rows(te)[1])).top()
    act(n); pump(); y1 = te.cursorRect(QTextCursor(rows(te)[1])).top()
    check(f"{name}: the line is there", drawn(te) == [True, True], drawn(te))
    check(f"{name}: the text below makes room", (y1 - y0) * way > 0, (y0, y1))
    check(f"{name}: the text below keeps its size", rows(te)[1].begin().fragment().charFormat().fontPointSize() != rows(te)[0].charFormat().fontPointSize())

print("── a saved note ──", flush=True)
n, te = new(); n._fmt_bullet(S.ListDisc); n._apply_font_size(30); pump()
m = StickyNote(app, "again", json.loads(json.dumps(n.get_data()))); m.show(); pump()
check("opened again: the line is there", drawn(m.text_edit) == [True], drawn(m.text_edit))
check("…and there is nothing to undo", not m.text_edit.document().isUndoAvailable())

print(); print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
