"""Guard (K-227, review 2026-12 pass 7 comb 9): web content with no text of its own
pasted OVER a selection — a single space copied in Chrome, an empty paragraph.

The typing format was reset before the paste; with a selection Qt writes that onto the
SELECTED TEXT. Normally it is replaced at once — but Qt reads such HTML as nothing and
replaces nothing: the text stayed, its links, bold, colours and checklist boxes gone.
The clipboard's plain text goes in instead (the space); with none, nothing happens.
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
from sticky_notes.widgets import CHECK_HREF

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
def paste(te, text="", html=None):
    m = QMimeData(); m.setText(text)
    if html is not None: m.setHtml(html)
    app.clipboard().setMimeData(m); key(te, K.Key_V, CT)
def lines(te):
    out, b = [], te.document().begin()
    while b.isValid():
        out.append(("• " if b.textList() else "") + b.text()); b = b.next()
    return out
def formats(te):
    """Every letter with what the user sees on it."""
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            look = (c.anchorHref(), c.fontWeight(), c.foreground().color().name() if c.foreground().style().value else "")
            out += [(z, look) for z in f.text()]
        out.append(("\n", None)); b = b.next()
    return out
def hrefs(te): return "".join("L" if f and f[0] == A else "." if f else "|" for _, f in formats(te))
A = "https://a.org/"

CHROME = '<meta charset="utf-8"><span style="color: rgb(0, 0, 0); font-size: 16px;"> </span>'
def rich():
    n, te = new("red "); n._fmt_bold(); typ(te, "bold"); n._fmt_bold(); typ(te, " end "); paste(te, A)
    return n, te
def boxes(te):
    out, b = [], te.document().begin()
    while b.isValid():
        if b.text()[:1] == "☐": out.append(b.begin().fragment().charFormat().anchorHref() == CHECK_HREF)
        b = b.next()
    return out

for way in ("left to right", "right to left"):
    def mark(te, a=0):
        e = te.document().characterCount() - 1
        select(te, *((a, e) if way == "left to right" else (e, a)))
    for name, text, html in (("an empty paragraph", "", "<p></p>"), ("two empty paragraphs", "", "<p></p><p></p>"), ("no HTML at all", "", "")):
        n, te = rich(); mark(te); before = formats(te); steps = te.document().availableUndoSteps()
        paste(te, text, html)
        check(f"{way}: {name}: the text keeps its look", formats(te) == before, hrefs(te))
        check(f"{way}: {name}: still selected", te.textCursor().hasSelection())
    for name, text in (("a space", " "), ("80 spaces", " " * 80)):
        n, te = rich(); mark(te, 4); before = formats(te)
        paste(te, text, CHROME)
        check(f"{way}: {name} replaces the selection", te.toPlainText() == "red " + text, repr(te.toPlainText()))
        key(te, K.Key_Z, CT)
        check(f"{way}: {name}: one Ctrl+Z", formats(te) == before, hrefs(te))
    n, te = new("red"); key(te, K.Key_Return); n._toggle_checklist(); typ(te, "item"); mark(te)
    paste(te, "", "<p></p>")
    check(f"{way}: a checklist box still ticks", boxes(te) == [True], boxes(te))

# unchanged: what does have content replaces the selection, without its look
for name, text, html, want in (("text", "abc", "<p>abc</p>", "abc"), ("a line break", "\n", "<p><br></p>", None),
                               ("a link", "l", '<a href="https://b.org/">l</a>', "l")):
    n, te = rich(); select(te, 4, 8); paste(te, text, html)
    got = te.toPlainText()
    check(f"{name} replaces the selection", "bold" not in got and (want is None or got.startswith(f"red {want} end")), repr(got))
    check(f"{name}: not bold", all(f[1] < 600 for _, f in formats(te) if f), formats(te))
n, te = rich(); select(te, 0, te.document().characterCount() - 1)
paste(te, "", "<table><tr><td></td><td></td></tr></table>")
check("an empty table replaces the selection", "bold" not in te.toPlainText() and "<table" in te.toHtml(), repr(te.toPlainText()))
n, te = new("ab"); paste(te, " ", CHROME)
check("no selection: the space goes in", te.toPlainText() == "ab ", repr(te.toPlainText()))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
