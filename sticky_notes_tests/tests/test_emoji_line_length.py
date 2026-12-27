"""Guard (review 2026-12 K-202): an emoji in a line doesn't shift its end.

Qt counts an emoji as two positions, Python's len(text) as one character. The
end of a line taken as position + len(text) was short by one for every emoji:
moving the last checklist row up cut the text of the row above it ("dva" → "d"),
Backspace after a link at the line's end left its last letters, and Enter at the
end of a checked row did nothing.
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
G = "\U0001F600"
def rows(te): return te.toPlainText().split("\n")
def checklist(*items):
    n, te = new(); te.setPlainText("\n".join(items)); te.selectAll(); te.toggle_checklist(); pump()
    te.moveCursor(QTextCursor.MoveOperation.End); pump(); return n, te
def whole(te):
    """No half of an emoji anywhere."""
    return not any("\ud800" <= ch <= "\udfff" for ch in te.toPlainText())

for items in (("jedan", "dva", "tri"), (G + " jedan", G + G + " dva", "tri " + G), ("jedan", G * 3 + " dva", G * 2 + " tri"), (G, G, G + G)):
    want = [f"\u2610 {i}" for i in items]
    for how, do, order in (("Alt+Up on the last row", lambda te: key(te, K.Key_Up, M.AltModifier), (0, 2, 1)),
                           ("the last row dragged to the top", lambda te: (te.move_range(2, 2, 0), pump()), (2, 0, 1)),
                           ("the last two dragged to the top", lambda te: (te.move_range(1, 2, 0), pump()), (1, 2, 0)),
                           ("the first row dragged to the end", lambda te: (te.move_range(0, 0, 3), pump()), (1, 2, 0))):
        n, te = checklist(*items); before = rows(te); do(te)
        check(f"{how}: every row whole ({items[1]})", rows(te) == [want[i] for i in order] and whole(te), rows(te))
        te.undo(); pump(); check("…one Ctrl+Z", rows(te) == before, rows(te))

L = "https://example.org/x"
for before, text, after in (("a ", "link", ""), (G + " ", "link", ""), (G * 3 + " ", "link", ""), ("a ", G + " link", ""), ("", "link " + G, ""), (G, "link", " kraj")):
    n, te = new(); paste(te, f'<p>{before}<a href="{L}">{text}</a>{after}</p>')
    u = lambda t: len(t.encode("utf-16-le")) // 2
    a, z = u(before), u(before + text)
    check(f"the link's range: {before + text + after}", te._link_run(a) == (a, z), (te._link_run(a), (a, z)))
    select(te, z, z); key(te, K.Key_Backspace)
    check("…Backspace after it takes it whole", te.toPlainText() == before + after, repr(te.toPlainText()))

for item in ("gotovo", G + " gotovo", "gotovo " + G + G):
    n, te = checklist(item); te.toggle_checkbox(0); pump(); te.moveCursor(QTextCursor.MoveOperation.End); pump(); key(te, K.Key_Return)
    check(f"Enter at the end of a checked row makes the next one: {item}", rows(te) == [f"\u2611 {item}", "\u2610 "], rows(te))
    n, te = checklist(item); te.toggle_checkbox(0); pump(); c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); c.movePosition(QTextCursor.MoveOperation.PreviousCharacter); te.setTextCursor(c); pump(); key(te, K.Key_Return)
    check("…one character before it the row stays locked", rows(te) == [f"\u2611 {item}"], rows(te))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
