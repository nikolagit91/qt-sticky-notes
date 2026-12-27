"""Guard (review 2026-12 O-107): a table pasted at the start of a list item.

The item was left empty above the table, where Qt gives an empty line no height:
its marker was drawn over the table's first letters. The item's text, below the
table, lost its marker. Now the text stays the item, and the line above the
table is a plain one. Owner's GNOME check 2026-12-22.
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

from PyQt6.QtGui import QTextListFormat
T = "<table><tr><th>Glava</th><th>H</th></tr><tr><td>c</td><td>z</td></tr></table>"
CELLS = ["Glava", "H", "c", "z"]
def lines(te):
    """(marker as shown, text) per line; '' = not in a list."""
    d = te.document(); B = [d.findBlockByNumber(i) for i in range(d.blockCount())]
    return [(b.textList().itemText(b) if b.textList() else "", b.text()) for b in B]
def full(te): return [x for x in lines(te) if x[1]]
def rows(style, *words):
    n, te = new(); n._fmt_bullet(style)
    for i, w in enumerate(words):
        if i: key(te, K.Key_Return)
        typ(te, w)
    return n, te
def put(te, line, a=0, z=None, h=T):
    p = te.document().findBlockByNumber(line).position(); select(te, p + a, p + (a if z is None else z)); paste(te, h)
def over_table(te):
    """Empty list items right above a table: their marker lands on it."""
    d = te.document(); B = [d.findBlockByNumber(i) for i in range(d.blockCount())]
    return [b.blockNumber() for b in B if b.textList() and b.length() == 1 and d.characterAt(b.position()) == "\ufdd0"]
W = ("jedan", "dva", "tri")
for name, style in (("bullets", QTextListFormat.Style.ListDisc), ("numbers", QTextListFormat.Style.ListDecimal)):
    for i in range(3):
        n, te = rows(style, *W); before = lines(te); fmts = [te.document().findBlockByNumber(k).blockFormat() for k in range(3)]
        put(te, i)
        want = before[:i] + [("", c) for c in CELLS] + before[i:]
        check(f"{name}, before '{W[i]}': every item keeps its marker, the table and the line above have none",
              full(te) == want and not over_table(te), (lines(te), want))
        b = te.document().begin()
        while b.text() != W[i]: b = b.next()
        check(f"{name}, before '{W[i]}': the item's line format is as it was", b.blockFormat().indent() == fmts[i].indent()
              and b.blockFormat().leftMargin() == fmts[i].leftMargin() and b.blockFormat().topMargin() == fmts[i].topMargin(), b.blockFormat().indent())
        above = te.document().findBlockByNumber(i)
        check(f"{name}, before '{W[i]}': the line above the table is not indented", above.length() == 1 and above.blockFormat().indent() == 0, above.blockFormat().indent())
        check(f"{name}, before '{W[i]}': the caret is before the item", te.textCursor().block().text() == W[i] and te.textCursor().positionInBlock() == 0)
        shown = lines(te); key(te, K.Key_Z, CT); undone = lines(te); key(te, K.Key_Z, CT | Qt.KeyboardModifier.ShiftModifier)
        check(f"{name}, before '{W[i]}': one Ctrl+Z takes it all back, redo brings it", undone == before and lines(te) == shown, (undone, lines(te)))
D = QTextListFormat.Style.ListDisc
n, te = rows(D, "jedan", ""); put(te, 1)
check("into an empty item: no marker on the table", not over_table(te) and full(te)[0][0] != "" and [t for m, t in full(te)][1:] == CELLS, lines(te))
check("into an empty item: nor an empty item left below", lines(te)[-1] == ("", ""), lines(te))
n, te = rows(QTextListFormat.Style.ListDecimal, *W); put(te, 0, h=T + "<ul><li>x</li><li>y</li></ul>")
check("a table with a list of its own under it: that list keeps its markers", [m for m, t in full(te) if t.startswith(("x", "y"))] == [".", "."] and not over_table(te), lines(te))
n, te = rows(D, *W); put(te, 0, 0, 3)
check("over the item's first letters: the rest keeps the marker", not over_table(te) and [(bool(m), t) for m, t in full(te)][4] == (True, "an"), lines(te))
n, te = rows(D, *W); put(te, 0, h=T + T)
check("two tables: the same", not over_table(te) and [(bool(m), t) for m, t in full(te)][8:] == [(True, w) for w in W], lines(te))
n, te = rows(D, *W); put(te, 0); html = te.saved_html(); n2, t2 = new(); t2.setHtml(html); pump()
check("saved and read back: the same markers", [(bool(m), t) for m, t in full(t2)] == [(bool(m), t) for m, t in full(te)] and not over_table(t2), (lines(te), lines(t2)))
# What was right stays.
n, te = rows(D, *W); put(te, 0, 5)
check("at an item's end: the item stays above the table", [(bool(m), t) for m, t in full(te)] == [(True, "jedan")] + [(False, c) for c in CELLS] + [(True, "dva"), (True, "tri")], lines(te))
n, te = rows(D, *W); put(te, 1, h="<b>uvod</b>")
check("a paste without a table: as before", [(bool(m), t) for m, t in full(te)] == [(True, "jedan"), (True, "uvoddva"), (True, "tri")], lines(te))
n, te = rows(D, *W); put(te, 1, h='<p style="-qt-paragraph-type:empty;"><br /></p><p>x</p>')
check("an empty line pasted with no table: the item it landed in stays an item", lines(te)[1] == (".", ""), lines(te))
n, te = new("jedan"); te.setAlignment(Qt.AlignmentFlag.AlignRight); put(te, 0)
check("a plain line: the line above the table keeps its alignment", te.document().begin().blockFormat().alignment() & Qt.AlignmentFlag.AlignRight, lines(te))
n, te = new("jedan"); put(te, 0)
check("a plain line: stays plain", all(not m for m, _ in lines(te)) and full(te)[-1] == ("", "jedan"), lines(te))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
