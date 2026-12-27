"""Guard (K-240, user report 2026-12-24): a list copied in Firefox is pasted as a list.

Firefox leaves the <ul> / <ol> out of what it copies when only (a part of) one list is selected:
"<li>a</li><li>b</li>", or "a<ul>…</ul>" for an item with its sub-list. Which list it was stands in
a format of its own, text/_moz_htmlcontext. Pasted as it came, those lines had no bullets.
HTML and context below are what Firefox 161 gave for each selection.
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
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data()))).text_edit


META = '<meta http-equiv="content-type" content="text/html; charset=utf-8">'
def firefox(te, html, around, text="x", context=True):
    m = QMimeData()
    if context: m.setData("text/_moz_htmlcontext", f"<html><body>{around}</body></html>".encode("utf-16-le"))
    m.setText(text); m.setHtml(META + html)
    app.clipboard().setMimeData(m); key(te, K.Key_V, CT)
def items(te):
    out, b = [], te.document().begin()
    while b.isValid():
        l = b.textList(); out.append((l.format().indent() if l else 0, b.text())); b = b.next()
    return out
def style(te, n=0): return te.document().findBlockByNumber(n).textList().format().style()
S = QTextListFormat.Style
LINK = '<a href="https://example.org/">link</a>'
TWO = "<li>a</li><li>b</li>"

for name, html, around, want in (
        ("a whole list", f"<li>first</li><li>{LINK}</li>", '<div class="k"><ul></ul></div>', [(1, "first"), (1, "link")]),
        ("from the middle of an item to the middle of another", "<li>va</li><li>mid</li><li>thi</li>", "<ul></ul>", [(1, "va"), (1, "mid"), (1, "thi")]),
        ("a sub-list", "<li>p1</li><li>p2</li>", "<ul><li><ul></ul></li></ul>", [(1, "p1"), (1, "p2")]),
        ("items and a sub-list", "<li>x<ul><li>p1</li><li>p2</li></ul></li><li>y</li>", "<ul></ul>", [(1, "x"), (2, "p1"), (2, "p2"), (1, "y")]),
        ("an item and its sub-list", "x<ul><li>p1</li><li>p2</li></ul>", '<ul><li id="a"></li></ul>', [(1, "x"), (2, "p1"), (2, "p2")]),
        ("an item and its only sub-item", "x<ul><li>p1</li></ul>", "<ul><li></li></ul>", [(1, "x"), (2, "p1")]),
        ("items with paragraphs", "<li><p>a</p></li><li><p>b</p></li>", "<ul></ul>", [(1, "a"), (1, "b")]),
        ("a list right in a list", "<li>x</li><ul><li>p1</li></ul><li>y</li>", "<ul></ul>", [(1, "x"), (2, "p1"), (1, "y")])):
    n, te = new(); firefox(te, html, around)
    check(name, items(te) == want, items(te))
    check("  …and after a restart", items(again(n)) == want, items(again(n)))
    key(te, K.Key_Z, CT); check("  …one Ctrl+Z takes it out", te.toPlainText() == "", items(te))

# which kind of list
for around, want in (("<ul></ul>", S.ListDisc), ("<ol></ol>", S.ListDecimal), ('<ol type="a"></ol>', S.ListLowerAlpha),
                     ('<ul style="list-style-type: square;" title="a&gt;b"></ul>', S.ListSquare), ("<ul><li><ol></ol></li></ul>", S.ListDecimal)):
    n, te = new(); firefox(te, TWO, around)
    check(f"{around}: its own kind", items(te) == [(1, "a"), (1, "b")] and style(te) == want, (items(te), te.toHtml()[-400:]))
n, te = new(); firefox(te, TWO, "", context=False)
check("no context (a clipboard manager keeps only the HTML): bullets", items(te) == [(1, "a"), (1, "b")] and style(te) == S.ListDisc, items(te))

# the same as with the <ul>, wherever it is pasted
def into(where, put):
    n, te = new("above" if where != "empty" else "")
    if where == "item": n._fmt_bullet(S.ListDisc)
    if where == "line below": key(te, K.Key_Return)
    if where == "over a selection": te.selectAll()
    put(te); return items(te)
for where in ("empty", "behind text", "item", "over a selection"):
    a, b = (into(where, f) for f in (lambda te: firefox(te, TWO, "<ul></ul>"), lambda te: paste(te, f"<ul>{TWO}</ul>")))
    check(f"pasted into/{where}: as a list with its <ul>", a == b and (1, "b") in a, (a, b))

got = into("line below", lambda te: firefox(te, TWO, "<ul></ul>"))
check("pasted on an empty line: the list takes that line", got == [(0, "above"), (1, "a"), (1, "b")], got)

# what is not a list stays as it was
for name, html, around, text in (("the text of ONE item", "first item", '<ul><li id="a"></li></ul>', "first item"),
                                 ("one bare item", "<li>first item</li>", "<ul></ul>", "first item"),
                                 ("two paragraphs of one item", "<p>a</p><p>b</p>", "<ul><li></li></ul>", "a\nb"),
                                 ("a description list", "<dt>a</dt><dd>b</dd>", "<dl></dl>", "a\nb")):
    n, te = new(); firefox(te, html, around)
    check(f"{name}: plain lines", not any(l for l, _ in items(te)) and te.toPlainText() == text, items(te))
n, te = new(); firefox(te, f"<p>Intro</p><ul>{TWO}</ul>", "<div></div>")
check("a paragraph and a list (Firefox keeps the <ul>)", items(te) == [(0, "Intro"), (1, "a"), (1, "b")], items(te))
n, te = new(); firefox(te, '<table border="1"><tbody><tr><td>c1</td><td>c2</td></tr></tbody></table>', '<table border="1"><tbody><tr></tr></tbody></table>')
check("a table is a table, no list", len(te.document().rootFrame().childFrames()) == 1 and not any(l for l, _ in items(te)), items(te))
from PyQt6.QtCore import QUrl
m = QMimeData(); m.setData("text/_moz_htmlcontext", "<ul></ul>".encode("utf-16-le")); m.setHtml(TWO); m.setUrls([QUrl("https://example.org/a"), QUrl("https://example.org/b")])
app.clipboard().setMimeData(m); n, te = new(); key(te, K.Key_V, CT)
check("addresses copied along: still pasted as links", te.toPlainText() == "https://example.org/a\nhttps://example.org/b", items(te))
n, te = new("code"); te.selectAll(); te.toggle_code_block(); c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c); firefox(te, TWO, "<ul></ul>", "a\nb")
check("into a code block: plain lines of code", items(te) == [(0, "codea"), (0, "b")] and all(te._is_code_block(te.document().findBlockByNumber(i)) for i in (0, 1)), items(te))
n, te = new(); firefox(te, TWO, "<ul></ul>", "a\nb"); te.selectAll(); key(te, K.Key_V, CT | SH)
check("Ctrl+Shift+V: plain text", te.toPlainText() == "a\nb", items(te))
n = None; m = QMimeData(); m.setData("text/_moz_htmlcontext", "<html><body><ul></ul></body></html>".encode("utf-16-le")); m.setText("x"); m.setHtml(META + TWO); app.clipboard().setMimeData(m)
n = app.create_note_from_clipboard(); pump(); check("a new note from the clipboard", items(n.text_edit) == [(1, "a"), (1, "b")], items(n.text_edit))
# odd context: no crash, and quick
import time
for junk in (b"", b"\xff", b"<ul></ul>", ("<ul " * 50000).encode("utf-16-le"), ("<ul>" * 50000).encode("utf-16-le")):
    m = QMimeData(); m.setData("text/_moz_htmlcontext", junk); m.setText("a"); m.setHtml("<p>a</p>"); app.clipboard().setMimeData(m)
    n, te = new(); t = time.perf_counter(); key(te, K.Key_V, CT); check(f"odd context ({junk[:8]!r}…): pasted as it is", items(te) == [(0, "a")] and time.perf_counter() - t < 1, items(te))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
