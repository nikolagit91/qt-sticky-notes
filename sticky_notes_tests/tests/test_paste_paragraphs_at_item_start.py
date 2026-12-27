"""Guard (review 2026-12 O-108): formatted paragraphs pasted at the start of a list item.

The last one joins the item's text, and Qt gave that line the web page's line
format: the item lost its marker (the same text pasted plain kept it). Now the
line with the item's text stays the item, as with a table (O-107). On the note's
first line Qt took the item out, and it came back in a list of its own: the
numbers went 1, 2, 1, 2.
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
def lines(te):
    """(marker as shown, level, text) per line; '' = not in a list."""
    d = te.document(); B = [d.findBlockByNumber(i) for i in range(d.blockCount())]
    return [(b.textList().itemText(b) if b.textList() else "", b.textList().format().indent() if b.textList() else 0, b.text()) for b in B]
def of(te, text): return [x[:2] for x in lines(te) if x[2] == text]
def rows(style, *words, level=0):
    n, te = new(); n._fmt_bullet(style)
    for i, w in enumerate(words):
        if i: key(te, K.Key_Return)
        if i == 1:
            for _ in range(level): key(te, K.Key_Tab)
        typ(te, w)
    return n, te
def put(te, line, h, a=0, z=None):
    p = te.document().findBlockByNumber(line).position(); select(te, p + a, p + (a if z is None else z)); paste(te, h)
NUM, DISC = QTextListFormat.Style.ListDecimal, QTextListFormat.Style.ListDisc
P2 = "<p>uvod</p><p>kraj</p>"
for name, h in (("two paragraphs", P2), ("three", "<p>uvod</p><p>sred</p><p>kraj</p>"), ("two <div>s", "<div>uvod</div><div>kraj</div>"),
                ("a heading and a paragraph", "<h2>uvod</h2><p>kraj</p>"), ("a paragraph and a heading", "<p>uvod</p><h2>kraj</h2>"),
                ("a table between them", "<p>uvod</p><table><tr><td>A</td></tr></table><p>kraj</p>")):
    for i, w in enumerate(("jedan", "dva", "tri")):
        n, te = rows(NUM, "jedan", "dva", "tri"); before = lines(te); fmt = te.document().findBlockByNumber(i).blockFormat(); put(te, i, h)
        check(f"{name} before '{w}': its text stays an item, the numbers run on",
              of(te, "uvod") == [(f"{i + 1}.", 1)] and of(te, "kraj" + w)[0][1] == 1
              and [x[0] for x in lines(te) if x[0]] == [f"{k + 1}." for k in range(5 if "sred" in h else 4)], lines(te))
        b = te.document().begin()
        while b.text() != "kraj" + w: b = b.next()
        g = b.blockFormat()
        check(f"{name} before '{w}': the item's line format is as it was", (g.indent(), g.topMargin(), g.bottomMargin(), g.headingLevel())
              == (fmt.indent(), fmt.topMargin(), fmt.bottomMargin(), fmt.headingLevel()), (g.topMargin(), g.headingLevel()))
        shown = lines(te); key(te, K.Key_Z, CT); undone = lines(te); key(te, K.Key_Z, CT | Qt.KeyboardModifier.ShiftModifier)
        check(f"{name} before '{w}': one Ctrl+Z takes it all back, redo brings it", undone == before and lines(te) == shown, (undone, lines(te)))
for words in (("jedan", "dva", "tri"), ("jedan",), ("",)):
    n, te = rows(NUM, *words); put(te, 0, '<a href="http://a.b/">link</a>')
    check(f"a link before the note's first item, {len(words)} item(s) ('{words[0]}'): one list", [x[0] for x in lines(te)] == [f"{k + 1}." for k in range(len(words))]
          and lines(te)[0][2] == "link" + words[0], lines(te))
    key(te, K.Key_Z, CT); check("…Ctrl+Z", [x[2] for x in lines(te)] == list(words) and lines(te)[0][0] == "1.", lines(te))
n, te = rows(NUM, "jedan", "dva"); put(te, 0, '<p style="-qt-block-indent:2;">uvod</p><p>kraj</p>')
check("an indented line before the note's first item: indented as the list", te.document().begin().blockFormat().indent() == 0 and of(te, "uvod") == [("1.", 1)], te.document().begin().blockFormat().indent())
n, te = rows(DISC, "jedan", "dva", "tri"); put(te, 1, P2, 0, 1)
check("over the item's first letter: the rest stays an item", of(te, "krajva") == [(".", 1)], lines(te))
n, te = rows(DISC, "jedan", "dva", "tri"); put(te, 1, "<p>uvod</p><table><tr><td>A</td></tr></table>")
check("a paragraph and a table: the item's text below the table stays an item", of(te, "dva") == [(".", 1)] and of(te, "A") == [("", 0)], lines(te))
n, te = rows(DISC, "jedan", "dva", "tri", level=1); put(te, 1, P2)
check("a nested item: stays at its level", of(te, "krajdva") == [(".", 2)], lines(te))
n, te = rows(DISC, "jedan", "dva", "tri"); put(te, 0, P2); want = [x for x in lines(te)]; n2, t2 = new(); t2.setHtml(te.saved_html()); pump()
check("saved and read back: the same", lines(t2) == want, (want, lines(t2)))
# What stays as it was.
n, te = rows(NUM, "jedan", "dva", "tri"); put(te, 1, "<p>uvod</p><ul><li>kraj</li></ul>")
check("a pasted list at the end: the line keeps that list's marker", of(te, "krajdva") == [(".", 1)], lines(te))
n, te = new("jedan"); put(te, 0, P2)
check("a plain line: stays plain", all(not m for m, _, _ in lines(te)) and of(te, "krajjedan"), lines(te))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
