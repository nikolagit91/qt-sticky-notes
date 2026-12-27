"""Guard (review 2026-12 K-254): a table in the middle of a sub-list stays whole, and the items below it keep their bullets.

Next to a table whose first cell opens with a deeper item, a line is put in while the note is written
(K-248). It ends the lists above, but the sub-list that goes on below the table was not made a list of
its own: its items came back as plain lines, and the table in two.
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

def grid(te):
    """(table shape, cell, list level, text) of every line — what must come back."""
    out, b = [], te.document().begin()
    while b.isValid():
        c = QTextCursor(b); t = c.currentTable()
        out.append(((t.rows(), t.columns(), t.cellAt(c).row(), t.cellAt(c).column()) if t else None,
                    b.textList().format().indent() if b.textList() else 0, b.text()))
        b = b.next()
    return out
def tables(te): return len([f for f in te.document().rootFrame().childFrames()])
def line(te, word):
    b = te.document().begin()
    while b.text() != word: b = b.next()
    return b
def end_of(te, word):
    b = line(te, word); select(te, b.position() + b.length() - 1, b.position() + b.length() - 1)
def table(first): return f"<table border=1><tr><td>{first}</td></tr><tr><td>sir</td></tr></table>"
def deep(n, word="duboko"): return "<ul>" * n + f"<li>{word}</li>" + "</ul>" * n

S = QTextListFormat.Style
def sublist(style, *items):
    """"jedan" with the sub-items `items`, typed; "+x" one level deeper than the item above it."""
    n, te = new(); n._fmt_bullet(style); pump(); typ(te, "jedan"); key(te, K.Key_Return); key(te, K.Key_Tab)
    for i, t in enumerate(items):
        if i: key(te, K.Key_Return)
        if t[0] == "+": key(te, K.Key_Tab)
        typ(te, t.lstrip("+"))
    return n, te

def typed(style):
    """Nothing but keys: three levels in the cell, then the first two deleted."""
    n, te = sublist(style, "pod a", "pod b", "pod c"); end_of(te, "pod a"); paste(te, table("sok"))
    end_of(te, "sok"); n._fmt_bullet(style); pump()
    for t in ("voda", "duboko"): key(te, K.Key_Return); key(te, K.Key_Tab); typ(te, t)
    select(te, line(te, "sok").position(), line(te, "duboko").position()); key(te, K.Key_Delete)
    return n, te
def pasted(style):
    n, te = sublist(style, "pod a", "pod b", "pod c"); end_of(te, "pod a"); paste(te, table(deep(3))); return n, te
def twice(style):
    n, te = sublist(style, "pod a", "pod b", "pod c")
    for w in ("pod b", "pod a"): end_of(te, w); paste(te, table(deep(3)))
    return n, te
def under_a_third_level(style):
    """The table stands below a sub-sub-item; the sub-list goes on below it."""
    n, te = sublist(style, "pod a", "+jos dublje"); key(te, K.Key_Return); key(te, K.Key_Backtab, SH); typ(te, "pod b")
    end_of(te, "jos dublje"); paste(te, table(deep(4))); return n, te
def and_a_level_up(style):
    n, te = sublist(style, "pod a", "pod b"); key(te, K.Key_Return); key(te, K.Key_Backtab, SH); typ(te, "dva")
    end_of(te, "pod a"); paste(te, table(deep(3))); return n, te

for make in (typed, pasted, twice, under_a_third_level, and_a_level_up):
    for style in (S.ListDisc, S.ListDecimal):
        name = f"{make.__name__.replace('_', ' ')}, {'bullets' if style == S.ListDisc else 'numbers'}"
        n, te = make(style)
        before, raw, steps = grid(te), te.toHtml(), te.document().availableUndoSteps()
        a, b = line(te, "pod a"), line(te, "pod b")
        d = [i for i, r in enumerate(before) if r[2] == "duboko"]
        check(f"setup, {name}: the sub-list goes on below a table that opens deeper than the item above it",
              a.textList().objectIndex() == b.textList().objectIndex() and before[b.blockNumber()][1] == 2
              and d and all(before[i][0][2:] == (0, 0) and before[i][1] > before[i - 1][1] > 1 for i in d), before)
        want = [r for r in before if r[2]]
        got = lambda t: [r for r in grid(t) if r[2]]
        te2 = again(n)
        check(f"{name}: after a restart the table is whole, the items below keep their level", grid(te2) == before, (want, got(te2)))
        n3 = StickyNote(app, "third", json.loads(json.dumps(StickyNote(app, "second", n.get_data()).get_data())))
        check(f"{name}: …and after the next one", grid(n3.text_edit) == before, got(n3.text_edit))
        styles = lambda t: {x.textList().format().style() for x in (t.document().findBlockByNumber(i) for i in range(t.document().blockCount())) if x.textList() and x.text() != "duboko"}
        check(f"{name}: the kind of list is kept", styles(te2) == styles(te) == {style}, (styles(te), styles(te2)))
        n._copy_note(); pump(); copy = list(app.notes.values())[-1]
        check(f"{name}: a copy of the note has it whole", copy is not n and grid(copy.text_edit) == before, got(copy.text_edit))
        check(f"{name}: saving leaves the note and its undo alone", te.toHtml() == raw and te.document().availableUndoSteps() == steps)
        te.selectAll(); pump(); key(te, K.Key_C, CT); clip = app.clipboard().mimeData().html()
        m, tm = new(); key(tm, K.Key_V, CT)
        check(f"{name}: copied and pasted it is whole", got(tm) == want and tables(tm) == tables(te), got(tm))
        left = [hex(ord(ch)) for ch in n.get_data()["content"] + clip if 0xE000 <= ord(ch) <= 0xF8FF or 0xFDD0 <= ord(ch) <= 0xFDEF]
        check(f"{name}: nothing of ours is left in the file or the clipboard", not left, left)

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
