"""Guard (review 2026-12 K-205): no list item loses its bullet or level in the saved note.

A sub-list with something put in its middle stays ONE list on both sides of it.
Qt writes the second part without its <ul>: after a restart those items were
plain lines, or on another level. A web list with a sub-list pasted, then another
list or a new item inside the sub-list, was enough; so was a table in a list.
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
import itertools
from PyQt6.QtGui import QTextDocument
from sticky_notes.widgets import NoteTextEdit
def blocks(d): return [d.findBlockByNumber(i) for i in range(d.blockCount())]
def levels(d): return [(b.textList().format().indent() if b.textList() else 0, b.text().strip()) for b in blocks(d) if b.text().strip()]
def numbers(d): return [b.textList().itemText(b) if b.textList() else "" for b in blocks(d) if b.text().strip()]
SUB, FLAT, TABLE = "<ul><li>p<ul><li>q</li></ul></li><li>r</li></ul>", "<ul><li>s</li><li>t</li></ul>", "<table><tr><td>u</td><td>v</td></tr></table>"
def up_into_sub(te): key(te, K.Key_Tab); key(te, K.Key_Up)
def flat(n, te): paste(te, SUB); up_into_sub(te); paste(te, FLAT)
def twice(n, te): paste(te, SUB); up_into_sub(te); paste(te, SUB)
def item(n, te): paste(te, SUB); up_into_sub(te); key(te, K.Key_Return); key(te, K.Key_Return); n._fmt_bullet(QTextListFormat.Style.ListDisc); typ(te, "novo")
def table(n, te): bullets(te); typ(te, "a"); key(te, K.Key_Return); key(te, K.Key_Backspace); key(te, K.Key_Up, SH); paste(te, TABLE)
for name, make in (("a list pasted into a sub-list", flat), ("a list with a sub-list pasted into one", twice), ("a new item made in the middle of a sub-list", item), ("a table pasted into a list", table)):
    n, te = new(); make(n, te); pump(); a = levels(te.document()); steps = te.document().availableUndoSteps(); html = te.toHtml(); once = again(n)
    check(f"{name}: every item keeps its bullet and level", levels(once.document()) == a, (a, levels(once.document())))
    check("…nothing is written into the open note", te.toHtml() == html and te.document().availableUndoSteps() == steps)
    te.selectAll(); key(te, K.Key_C, CT); m, t2 = new(); key(t2, K.Key_V, CT)
    if name != "a table pasted into a list": check("…copied to another note too", levels(t2.document()) == a, (a, levels(t2.document())))

# Every short mix of ordinary lines (P), two lists on level 1 (A a), two on level 2 (B b) and one on level 3 (C).
INDENT = {"A": 1, "a": 1, "B": 2, "b": 2, "C": 3}
def mix(te, s, style):
    d = te.document(); te.setPlainText("\n".join(f"r{i}" for i in range(len(s)))); lists = {}
    for i, z in enumerate(s):
        if z == "P": continue
        b = d.findBlockByNumber(i)
        if z in lists: lists[z].add(b)
        else: f = QTextListFormat(); f.setStyle(style); f.setIndent(INDENT[z]); lists[z] = QTextCursor(b).createList(f)
te = NoteTextEdit(); wrong, renumbered, broken = [], [], 0
def back(html): d = QTextDocument(); d.setHtml(html); return d
for s in itertools.chain(*(itertools.product("PAaBbC", repeat=r) for r in (2, 3, 4)), ("ABPCB", "AbPCb", "ABaBA", "ABCAB", "ABAPB", "BABPC")):
    s = "".join(s); mix(te, s, QTextListFormat.Style.ListDecimal); a = levels(te.document()); plain = back(te.toHtml()); saved = back(te.saved_html())
    if levels(saved) != a: wrong.append((s, a, levels(saved)))
    if levels(plain) == a and numbers(saved) != numbers(plain): renumbered.append(s)
    broken += levels(plain) != a
check("setup: Qt alone gets some of them wrong", broken > 20, broken)
check("every mix reads back as it was", not wrong, wrong[:5])
check("a list Qt writes correctly keeps its numbers", not renumbered, renumbered[:5])

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
