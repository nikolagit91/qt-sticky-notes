"""Guard (K-229, review 2026-12 pass 7 comb 10): typing on an EMPTY code line that carries
the colour of what was there before it.

{ } on the empty line after a checklist or after coloured text: the line's own format keeps
that colour, and once the caret left and came back Qt typed with it — the note's dark ink (or
red) on the dark box, barely visible. K-128 only filled in a colour that was missing. Code is
always the code ink (K-146), so any other colour in the typing format is wrong there.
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


from PyQt6.QtCore import QPoint, Qt, QMimeData
from PyQt6.QtGui import QInputMethodEvent, QTextCursor, QTextListFormat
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

def ink(te, word):
    """The colours of `word`'s letters."""
    all_ = formats(te); t = "".join(z for z, _ in all_); i = t.rindex(word)
    return {f[2] for _, f in all_[i:i + len(word)]}
def ime(te, text):
    ev = QInputMethodEvent(); ev.setCommitString(text); app.sendEvent(te, ev); pump()
def click(te, line):
    r = te.cursorRect(QTextCursor(te.document().findBlockByNumber(line)))
    QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, M.NoModifier, QPoint(r.x() + 40, r.center().y())); pump()

def after_checklist(n, te):
    n._toggle_checklist(); typ(te, "bread"); key(te, K.Key_Return); key(te, K.Key_Return)
def after_done(n, te):
    n._toggle_checklist(); typ(te, "bread"); te.toggle_checkbox(0); pump(); key(te, K.Key_Return); key(te, K.Key_Return)
def after_red(n, te):
    n._apply_text_color("#e53935"); typ(te, "red"); key(te, K.Key_Return)
def after_red_bullet(n, te):
    n._fmt_bullet(QTextListFormat.Style.ListDisc); n._apply_text_color("#e53935"); typ(te, "red")
    key(te, K.Key_Return); key(te, K.Key_Return)
def after_plain(n, te):
    typ(te, "plain"); key(te, K.Key_Return)
STARTS = (after_checklist, after_done, after_red, after_red_bullet, after_plain)
def stay(te): pass
def arrows(te): key(te, K.Key_Up); key(te, K.Key_Down)
def home(te): key(te, K.Key_Home)
def clicks(te):
    line = te.textCursor().blockNumber(); click(te, 0); click(te, line)

for start in STARTS:
    for back in (stay, arrows, home, clicks):
        n, te = new(); start(n, te); n._toggle_code_block(); back(te)
        name = f"{start.__name__}, {back.__name__}"
        check(f"{name}: on the code line", te._is_code_block(te.textCursor().block()))
        code = {te.code_fg_color.name()}
        typ(te, "code"); check(f"{name}: typed", ink(te, "code") == code, ink(te, "code"))
        key(te, K.Key_Return); typ(te, "next"); check(f"{name}: the next line", ink(te, "next") == code, ink(te, "next"))
    n, te = new(); start(n, te); n._toggle_code_block(); arrows(te); ime(te, "\u010d")
    check(f"{start.__name__}: by the input method", ink(te, "\u010d") == code, ink(te, "\u010d"))
    n, te = new(); start(n, te); n._toggle_code_block(); arrows(te); paste(te, "pasted")
    check(f"{start.__name__}: pasted", ink(te, "pasted") == code, ink(te, "pasted"))

# code from the web with a colour of its own: its empty line
n, te = new("x"); key(te, K.Key_Return)
paste(te, "aa\n\nbb", '<pre style="background-color:#f6f8fa;color:#1f2328;font-family:monospace">aa\n\nbb</pre>')
b = te.document().begin()
while b.isValid() and not (te._is_code_block(b) and b.length() == 1): b = b.next()
check("web code has an empty code line", b.isValid(), te.toPlainText())
if b.isValid():
    click(te, b.blockNumber()); typ(te, "code"); check("web code: typed on its empty line", ink(te, "code") == code, ink(te, "code"))

# a colour picked on a code line does not colour code (K-146)
n, te = new(); after_plain(n, te); n._toggle_code_block(); n._apply_text_color("#e53935"); typ(te, "code")
check("a picked colour does not colour code", ink(te, "code") == code, ink(te, "code"))

# unchanged: looking around writes nothing; outside code the colours stay
n, te = new(); after_red(n, te); n._toggle_code_block(); html, steps = te.toHtml(), te.document().availableUndoSteps()
arrows(te); home(te)
check("moving the caret changes no text and adds no Ctrl+Z step", (te.toHtml(), te.document().availableUndoSteps()) == (html, steps))
key(te, K.Key_Up); key(te, K.Key_End); typ(te, "zz")
check("the red line above goes on red", ink(te, "zz") == {"#e53935"}, ink(te, "zz"))
n, te = new(); after_checklist(n, te); n._toggle_code_block(); arrows(te); n._toggle_code_block(); typ(te, "text")
check("{ } off again: not the code ink", ink(te, "text") != code, ink(te, "text"))
check("{ } off again: not monospace", all("ono" not in "".join(f[3]) for z, f in formats(te)[-5:] if f), formats(te)[-5:])

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
