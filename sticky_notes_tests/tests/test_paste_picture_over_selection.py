"""Guard (K-228, review 2026-12 pass 7 comb 10): Ctrl+V over a selection with a PICTURE on
the clipboard (a screenshot), or anything else that has no text.

A second door of K-227: the typing format was reset before the paste, which with a selection
means the SELECTED TEXT — and then Qt found nothing to insert. The text stayed, its links,
bold, colours and inline code gone, also after a restart. Now nothing happens at all.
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
from PyQt6.QtGui import QImage, QTextCursor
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
def paste(te, text="", html=None):
    m = QMimeData(); m.setText(text)
    if html is not None: m.setHtml(html)
    app.clipboard().setMimeData(m); key(te, K.Key_V, CT)
def put(te, picture=False, **data):
    m = QMimeData()
    for f, v in data.items(): m.setData(f.replace("__", "/").replace("_", "-"), v)
    if picture: m.setImageData(QImage(8, 8, QImage.Format.Format_RGB32))
    app.clipboard().setMimeData(m); key(te, K.Key_V, CT)
def formats(te):
    """Every letter with what the user sees on it."""
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            look = (c.anchorHref(), c.fontWeight(), c.foreground().color().name() if c.foreground().style().value else "",
                    tuple(c.fontFamilies() or ()), c.background().style().value)
            out += [(z, look) for z in f.text()]
        out.append(("\n", None)); b = b.next()
    return out
A = "https://a.org/"

def rich():
    n, te = new("red "); n._fmt_bold(); typ(te, "bold"); n._fmt_bold(); typ(te, " end "); paste(te, A)
    typ(te, " code"); e = te.document().characterCount() - 1
    select(te, e - 4, e); n._toggle_inline_code(); select(te, 0, 3); n._apply_text_color("#e53935")
    return n, te

NOTHING = (("a picture", dict(picture=True)), ("a png file", dict(image__png=b"\x89PNG")),
           ("an unknown format", dict(application__x_foo=b"abc")), ("rich text of Word's", dict(text__rtf=b"{\\rtf1 a}")),
           ("empty Markdown", dict(text__markdown=b"")), ("empty Qt rich text", dict(application__x_qrichtext=b"")),
           ("a picture, then Markdown Qt does not look at", dict(image__png=b"\x89PNG", text__markdown=b"**m**")))
for name, data in NOTHING:
    for way in ("left to right", "right to left"):
        n, te = rich(); e = te.document().characterCount() - 1
        select(te, *((0, e) if way == "left to right" else (e, 0)))
        before = formats(te); steps = te.document().availableUndoSteps()
        put(te, **data)
        check(f"{name}, {way}: the text keeps its look", formats(te) == before, formats(te))
        check(f"{name}, {way}: no Ctrl+Z step", te.document().availableUndoSteps() == steps)
        check(f"{name}, {way}: still selected", te.textCursor().hasSelection())

# rows: a checklist, a table
n, te = new(); n._toggle_checklist(); typ(te, "one"); key(te, K.Key_Return); typ(te, "two")
select(te, 2, te.document().characterCount() - 1); before = formats(te); put(te, picture=True)
check("a checklist keeps its look", formats(te) == before, formats(te))
n, te = new(); paste(te, "", '<table border=1><tr><td><a href="https://b.org/">A</a></td><td><b>B</b></td></tr></table>')
select(te, 0, te.document().characterCount() - 1); before = formats(te); put(te, picture=True)
check("a table keeps its look", formats(te) == before, formats(te))

# no selection: what is typed next keeps the look it had
n, te = new(); n._fmt_bold(); typ(te, "ab"); select(te, 1, 1); put(te, picture=True); typ(te, "x")
check("inside a bold word: the next letter is bold", [f[1] >= 600 for _, f in formats(te) if f] == [True] * 3, formats(te))
n, te = new("a "); n._fmt_bold(); put(te, picture=True); typ(te, "x")
check("Bold just switched on stays on", formats(te)[2][1][1] >= 600, formats(te))

# unchanged: Markdown alone still goes in, over the selection
n, te = rich(); select(te, 0, te.document().characterCount() - 1); put(te, text__markdown=b"**m**")
check("Markdown replaces the selection", te.toPlainText().strip() == "m", repr(te.toPlainText()))
n, te = rich(); select(te, 0, te.document().characterCount() - 1); put(te, application__x_qrichtext=b"<p>q</p>")
check("Qt rich text replaces the selection", te.toPlainText().strip() == "q", repr(te.toPlainText()))

# looking whether there is anything to paste reads no file (a style sheet is one)
css = os.path.join(_SB, "a.css"); os.mkfifo(css)          # reading it would wait for ever
n, te = rich(); select(te, 0, te.document().characterCount() - 1)
import signal; signal.signal(signal.SIGALRM, signal.SIG_DFL); signal.alarm(20)
put(te, application__x_qrichtext=f"<style>@import url('{css}');</style><p>q</p>".encode())
signal.alarm(0)
check("a style sheet in the pasted text is not read", te.toPlainText().strip() == "q", repr(te.toPlainText()))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
