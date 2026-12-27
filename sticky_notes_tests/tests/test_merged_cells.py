"""Guard (K-224, review 2026-12 pass 7): tables with a merged cell (colspan).

The mark in front of a cell holds the cell's own description — how many columns it
spans. Our code wrote a letter's format over it: pasting a table with a link in a
merged cell (common on Wikipedia) crashed the whole app, and SAVING a note with a
bullet in a merged cell lost the span in the file, so the table fell apart after a
restart. A wrong span also makes Qt write past its own grid — a crash later on.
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
from PyQt6.QtGui import QTextCursor, QTextListFormat, QTextFormat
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

def lines(te):
    d = te.document(); return [d.findBlockByNumber(i) for i in range(d.blockCount())]
def at(te, t):
    """Position of the text `t`."""
    for b in lines(te):
        if t in b.text(): return b.position() + b.text().index(t)
    raise AssertionError("no " + repr(t))
def caret(te, p): select(te, p, p)
def grid(te):
    """{first text of a cell: (row, column, columns it spans, its colour)}"""
    out = {}
    for b in lines(te):
        t = QTextCursor(b).currentTable()
        if t:
            c = t.cellAt(b.position()); f = c.format()
            if c.firstCursorPosition().block() == b:
                bg = f.background()
                out[b.text()] = (c.row(), c.column(), c.columnSpan(), bg.color().name() if bg.style() != Qt.BrushStyle.NoBrush else "")
    return out
def links(te):
    out = []
    for b in lines(te):
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1
            if f.charFormat().anchorHref(): out.append((f.text(), f.charFormat().foreground().color().name()))
    return out
def bold(te):
    out = []
    for b in lines(te):
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1
            if f.charFormat().fontWeight() >= 600: out.append(f.text())
    return out
def table(first, second="<td>b</td><td>c</td>"): return f"<table><tr><td colspan=2>{first}</td></tr><tr>{second}</tr></table>"
SHAPE = {"b": (1, 0, 1, ""), "c": (1, 1, 1, "")}
BLUE = "#1a73e8"

print("== a merged cell with a list: saving keeps the span")
n, te = new("top"); key(te, K.Key_Return); paste(te, table("<ul><li>one</li><li>two</li></ul>"))
want = {"one": (0, 0, 2, ""), **SHAPE}
check("pasted", grid(te) == want, grid(te))
got = grid(again(n)); check("after a restart", {k: v for k, v in got.items() if k} == want, got)
select(te, at(te, "one"), at(te, "c") + 1); app.clipboard().clear(); key(te, K.Key_C, CT)
n, te = new("top"); key(te, K.Key_Return); key(te, K.Key_V, CT)
got = grid(te); check("copied and pasted", {k: v for k, v in got.items() if k} == want, got)

print("== a cell over two ROWS")
n, te = new("top"); key(te, K.Key_Return)
paste(te, "<table><tr><td rowspan=2><ul><li>one</li></ul></td><td>b</td></tr><tr><td>c</td></tr></table>")
want_rows = {"one": (0, 0, 1, ""), "b": (0, 1, 1, ""), "c": (1, 1, 1, "")}
check("pasted", grid(te) == want_rows, grid(te)); got = grid(again(n)); check("after a restart", got == want_rows, got)

print("== a list pasted into an empty merged cell")
n, te = new("one"); bullets(te); key(te, K.Key_Return); typ(te, "two"); select(te, 0, at(te, "two") + 3); key(te, K.Key_C, CT)
md = app.clipboard().mimeData(); keep = QMimeData()
for f in md.formats(): keep.setData(f, md.data(f))
n, te = new("top"); key(te, K.Key_Return); paste(te, table(""))
b = next(x for x in lines(te) if QTextCursor(x).currentTable()); caret(te, b.position())
app.clipboard().setMimeData(keep); key(te, K.Key_V, CT)
check("the cell keeps its span", grid(te) == want, grid(te))

print("== cells copied from a merged one with a bullet, pasted on an empty line")
n, te = new("top"); key(te, K.Key_Return); paste(te, table("<ul><li>one</li></ul>"))
select(te, at(te, "one"), at(te, "c") + 1); key(te, K.Key_C, CT)
n, te = new("top"); key(te, K.Key_Return); key(te, K.Key_V, CT)
above = [b for b in lines(te) if not QTextCursor(b).currentTable()]
check("the lines outside the table say nothing about cells", not any(b.charFormat().hasProperty(QTextFormat.Property.TableCellColumnSpan) for b in above[:2]))
check("no bullet above the table", not any(b.textList() for b in above), [(b.text(), bool(b.textList())) for b in above])
check("the table is whole", {k: v for k, v in grid(te).items() if k} == {"one": (0, 0, 2, ""), **SHAPE}, grid(te))

print("== a size or colour picked in an empty merged cell")
n, te = new("top"); key(te, K.Key_Return); paste(te, table(""))
b = next(x for x in lines(te) if QTextCursor(x).currentTable()); caret(te, b.position())
n._apply_font_size(24, te.textCursor()); n._apply_text_color("#e53935"); key(te, K.Key_B, CT); n._toggle_inline_code(); n._toggle_inline_code(); typ(te, "one")
check("the cell keeps its span", grid(te) == want, grid(te))

print("== a coloured cell from the web: no colour, and the cells beside it are left alone")
for css in ('bgcolor="#ffee00"', 'style="background:#ffee00;font-size:20px"'):
    n, te = new("top"); key(te, K.Key_Return)
    paste(te, f'<table><tr><td><b>a</b></td><td {css}><i>b</i></td></tr><tr><td><a href="https://e.org/1">c</a></td><td {css}>d</td></tr></table>')
    check(css[:7] + ": no colour", grid(te) == {"a": (0, 0, 1, ""), "b": (0, 1, 1, ""), "c": (1, 0, 1, ""), "d": (1, 1, 1, "")}, grid(te))
    check("  bold stays", bold(te) == ["a"], bold(te)); check("  the link stays", links(te) == [("c", BLUE)], links(te))
    check("  no size in pixels", not any(b.charFormat().font().pixelSize() > 0 for b in lines(te)))

print("== copying cells that cut through a merged one takes it in whole (the app hung)")
import signal                         # Qt never came back from it: end this test, not the whole run
signal.alarm(60)
T = "<table><tr><td>%s</td><td>b</td><td>c</td></tr><tr><td colspan=2>wide</td><td>k</td></tr><tr><td>f</td><td colspan=2>low</td></tr></table>"
for name, first, a, z, want in (
        ("two columns", "a", "b", "k", {"a": (0, 0, 1, ""), "b": (0, 1, 1, ""), "c": (0, 2, 1, ""), "wide": (1, 0, 2, ""), "k": (1, 2, 1, "")}),
        ("one column", "a", "c", "low", {"a": (0, 0, 1, ""), "b": (0, 1, 1, ""), "c": (0, 2, 1, ""), "wide": (1, 0, 2, ""), "k": (1, 2, 1, ""), "f": (2, 0, 1, ""), "low": (2, 1, 2, "")}),
        ("no merged cell cut", "a", "b", "c", {"b": (0, 0, 1, ""), "c": (0, 1, 1, "")})):
    for mods, k in ((CT, K.Key_C), (CT, K.Key_X)):
        n, te = new("top"); key(te, K.Key_Return); paste(te, T % first); app.clipboard().clear()
        select(te, at(te, a), at(te, z) + len(z)); key(te, k, mods)
        md = app.clipboard().mimeData(); data = {f: bytes(md.data(f)) for f in md.formats()}      # Markdown too: it hung
        check(f"{name}, Ctrl+{'CX'[k == K.Key_X]}: text", [x for x in md.text().split("\n") if x] == list(want), repr(md.text()))
        check("  every kind of copy", {"text/html", "text/markdown"} <= set(data) and (len(want) > 2 or any("opendocument" in f for f in data)), list(data))
        gone = [x for x in (first, "b", "c", "wide", "k", "f", "low") if x not in te.toPlainText().split("\n")]
        check("  whatever left the note is on the clipboard", set(gone) <= set(md.text().split("\n")) and (k == K.Key_C) == (not gone), gone)
        key(te, K.Key_Z, CT) if gone else None
        check("  one Ctrl+Z", all(x in te.toPlainText() for x in (first, "b", "c", "wide", "k", "f", "low")))
        m = QMimeData()
        for f, d in data.items(): m.setData(f, d)
        n, te = new("top"); key(te, K.Key_Return); app.clipboard().setMimeData(m); key(te, K.Key_V, CT)
        check("  pasted", grid(te) == want, grid(te))
n, te = new("top"); key(te, K.Key_Return); paste(te, (T % "a").replace("</table>", "<tr><td>g</td><td>h</td><td>z</td></tr></table>"))
select(te, at(te, "c"), at(te, "z") + 1); app.clipboard().clear(); key(te, K.Key_C, CT); got = app.clipboard().mimeData().text().split("\n")
check("one merged cell brings in another", "low" in got and "wide" in got and "a" in got, got)
n, te = new("top"); key(te, K.Key_Return); paste(te, T % "a"); caret(te, at(te, "b")); bullets(te)
select(te, at(te, "b"), at(te, "k") + 1); key(te, K.Key_C, CT); key(te, K.Key_End, CT); key(te, K.Key_V, CT)
check("from a cell with a bullet: pasted twice", te.toPlainText().count("wide") == 2, repr(te.toPlainText()))
signal.alarm(0)

print("== a link in a merged cell (crashed the app)")
for i, cell in enumerate(('<a href="https://e.org/1">one</a> x', '<b><a href="https://e.org/1">one</a> x</b>', 'one <a href="https://e.org/1">x</a>')):
    for second in ("<td>b</td><td>c</td>", '<td>b</td><td><a href="https://e.org/2">c</a></td>'):
        n, te = new("top"); key(te, K.Key_Return); paste(te, table(cell, second)); te.grab(); pump()
        check(f"shape {i}", grid(te) == {"one x": (0, 0, 2, ""), **SHAPE}, grid(te))
        got = links(te); check("  every link, in its colour", got == [(("one", "one", "x")[i], BLUE)] + ([("c", BLUE)] if "/2" in second else []), got)
        key(te, K.Key_Z, CT); check("  one Ctrl+Z", te.toPlainText().strip() == "top", te.toPlainText())

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
