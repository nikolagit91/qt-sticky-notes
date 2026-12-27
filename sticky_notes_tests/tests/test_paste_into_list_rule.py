"""Guard (review 2026-12 O-109): formatted text pasted into a list — one rule.

Every pasted paragraph is an item of that list, as when the same text is pasted
plain; a table, and the empty lines next to it, never are. Before, only the
first line was an item, the rest of an item split by the paste lost its marker,
and on the note's first line the table's cells got markers.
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

from PyQt6.QtGui import QTextListFormat, QTextFormat
NUM, DISC = QTextListFormat.Style.ListDecimal, QTextListFormat.Style.ListDisc
def lines(te):
    d = te.document(); B = [d.findBlockByNumber(i) for i in range(d.blockCount())]
    return [(b.textList().itemText(b) if b.textList() else "") + ("[" + b.text() + "]" if QTextCursor(b).currentTable() else b.text()) for b in B]
def rows(style, *words, top=True, level=0):
    n, te = new("" if top else "iznad")
    if not top: key(te, K.Key_Return)
    n._fmt_bullet(style)
    for i, w in enumerate(words):
        if i: key(te, K.Key_Return)
        if i == 1:
            for _ in range(level): key(te, K.Key_Tab)
        typ(te, w)
    return n, te
def put(te, word, a, z, h):
    b = te.document().begin()
    while b.text() != word: b = b.next()
    select(te, b.position() + a, b.position() + z); paste(te, h, "x")
P2, P3 = "<p>u</p><p>k</p>", "<p>u</p><p>s</p><p>k</p>"
TAB = "<table><tr><td>A</td><td>B</td></tr></table>"
for top in (True, False):
    for name, a, z, l, r in (("at the start", 0, 0, "", "dva"), ("in the middle", 1, 1, "d", "va"), ("at the end", 3, 3, "dva", ""), ("over the whole item", 0, 3, "", "")):
        for h, mid in ((P2, []), (P3, ["s"]), ("<h2>u</h2><div>s</div><p>k</p>", ["s"])):
            for word, before, after in (("dva", ["jedan"], ["tri"]), ("dva", [], ["tri"])):
                n, te = rows(NUM, *before, "dva", *after, top=top); was = lines(te); put(te, word, a, z, h)
                T = before + [l + "u"] + mid + ["k" + r] + after; want = ([] if top else ["iznad"]) + [f"{i + 1}.{t}" for i, t in enumerate(T)]
                check(f"{'top' if top else 'below a line'}, {name} of item {len(before) + 1}, {len(mid) + 2} paragraphs: all items, numbers run on", lines(te) == want, (lines(te), want))
                shown = lines(te); key(te, K.Key_Z, CT); undone = lines(te); key(te, K.Key_Z, CT | Qt.KeyboardModifier.ShiftModifier)
                check("…one Ctrl+Z, and redo", undone == was and lines(te) == shown, (undone, lines(te)))
    pre = [] if top else ["iznad"]
    n, te = rows(NUM, "dva", "tri", top=top); put(te, "dva", 0, 0, "<p>u</p>" + TAB + "<p>k</p>"); got = lines(te)
    check(f"{'top' if top else 'below a line'}: a table between paragraphs — its cells and the empty lines by it are no items", [x for x in got if x] == pre + ["1.u", "[A]", "[B]", "2.kdva", "3.tri"], got)
    n, te = rows(NUM, "dva", "tri", top=top); put(te, "dva", 1, 1, TAB); got = lines(te)
    check(f"{'top' if top else 'below a line'}: a table in the middle of an item — both parts are items", got == pre + ["1.d", "[A]", "[B]", "2.va", "3.tri"], got)
    n, te = rows(NUM, "dva", "tri", top=top); put(te, "dva", 3, 3, TAB); got = lines(te)
    check(f"{'top' if top else 'below a line'}: a table at an item's end — the empty line below is no item", got == pre + ["1.dva", "[A]", "[B]", "", "2.tri"], got)
    n, te = rows(NUM, "q", "tri", top=top); put(te, "q", 0, 1, "<p>u</p>" + TAB); got = lines(te)
    check(f"{'top' if top else 'below a line'}: a paragraph and a table over an item", got == pre + ["1.u", "[A]", "[B]", "", "2.tri"], got)
n, te = rows(DISC, "jedan", "dva", "tri", level=1); put(te, "dva", 1, 1, P3); B = te.document()
check("a nested item: the pasted items are at its level", [B.findBlockByNumber(i).textList().format().indent() for i in range(5)] == [1, 2, 2, 2, 2], lines(te))
n, te = rows(NUM, "jedan", "dva", "tri"); put(te, "dva", 0, 0, "<p>u</p><ul><li>x</li><li>y</li></ul><p>k</p>")
check("a pasted list between paragraphs keeps its own markers", lines(te) == ["1.jedan", "2.u", ".x", ".y", "3.kdva", "4.tri"], lines(te))
n, te = rows(NUM, "jedan", "dva"); put(te, "dva", 1, 1, "<p>u</p><pre style='background:#eee'>kod1\nkod2</pre><p>k</p>")
check("a code block between paragraphs stays a code block, out of the list", lines(te) == ["1.jedan", "2.du", "kod1", "kod2", "3.kva"]
      and [te._is_code_block(te.document().findBlockByNumber(i)) for i in range(5)] == [False, False, True, True, False], lines(te))
n, te = rows(DISC, "jedan", "dva", "tri"); put(te, "dva", 3, 3, "<p>u</p><hr><p>k</p>"); R = QTextFormat.Property.BlockTrailingHorizontalRulerWidth
hr = [b for b in (te.document().findBlockByNumber(i) for i in range(te.document().blockCount())) if b.blockFormat().hasProperty(R)]
check("a ruler stays a ruler, not an item", len(hr) == 1 and hr[0].textList() is None and ".k" in lines(te), lines(te))
n, te = rows(DISC, "jedan", "dva", "tri"); put(te, "dva", 3, 3, '<p>u</p><p align="right" style="margin-top:40px; -qt-block-indent:3;">k</p>')
b, o = te.document().findBlockByNumber(2), te.document().findBlockByNumber(3); f, g = b.blockFormat(), o.blockFormat()
check("a pasted item is laid out as the others", (f.indent(), f.topMargin(), f.alignment().value) == (g.indent(), g.topMargin(), g.alignment().value), (f.indent(), f.topMargin(), f.alignment()))
n, te = new("obican"); put(te, "obican", 3, 3, P3)
check("a plain line: nothing becomes an item", lines(te) == ["obiu", "s", "kcan"], lines(te))
n, te = new(); te.setHtml('<table><tr><td>c</td><td>z</td></tr></table>'); pump(); b = te.document().begin()
while b.text() != "z": b = b.next()
select(te, b.position(), b.position()); n._fmt_bullet(DISC); put(te, "z", 1, 1, P2)
check("a list in a table cell: the pasted paragraphs are items there", [x for x in lines(te) if x] == ["[c]", ".[zu]", ".[k]"], lines(te))
n, te = rows(NUM, "dva", "tri"); put(te, "dva", 1, 1, "<p>u</p><table><tr><td>A</td><td>" + TAB + "<p>iza</p></td><td>C</td></tr></table><p>k</p>"); got = [x for x in lines(te) if x and x != "[]"]
check("a table in a table: none of its cells is an item", got == ["1.du", "[A]", "[A]", "[B]", "[iza]", "[C]", "2.kva", "3.tri"], got)
n, te = rows(DISC, "jedan", "dva"); put(te, "dva", 1, 1, P3); want = lines(te); n2, t2 = new(); t2.setHtml(te.saved_html()); pump()
check("saved and read back: the same", lines(t2) == want, (want, lines(t2)))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
