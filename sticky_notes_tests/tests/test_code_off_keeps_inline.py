"""Guard (review 2026-12 K-219): { } off keeps the inline code in the line.

Turning a code block off gave the inline code in it the note's font — a chip not
in Monospace, until a theme change or a restart put it right (with extra Ctrl+Z
steps for the theme).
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

def blocks(te):
    d = te.document(); return [d.findBlockByNumber(i) for i in range(d.blockCount())]
def line(te, word): return next(b for b in blocks(te) if word in b.text())
def caret(te, word, at=None):
    b = line(te, word); p = b.position() + (b.length() - 1 if at is None else at); select(te, p, p)
def fonts(b):
    out, it = [], b.begin()
    while not it.atEnd():
        f = it.fragment(); it += 1; out.append((f.text(), (f.charFormat().fontFamilies() or [""])[0]))
    return out

def part(te, word):
    """(families, inline?, own colour?) of the run holding `word`."""
    for b in blocks(te):
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1
            if word in f.text():
                cf = f.charFormat(); return cf.fontFamilies(), te._is_inline_code(cf), cf.foreground().style() != Qt.BrushStyle.NoBrush
    return None
MONO = ["Monospace"]
app._code_blocks = True
def made(chip_first):
    n, te = new("abc def ghi")
    if chip_first: select(te, 4, 7); te.toggle_inline_code(); pump()
    select(te, 1, 1); n._toggle_code_block(); pump()
    if not chip_first: select(te, 4, 7); te.toggle_inline_code(); pump(); select(te, 1, 1)
    return n, te
for name, first in (("made before the block", True), ("made in the block", False)):
    n, te = made(first); on = [fonts(b) for b in blocks(te)]; n._toggle_code_block(); pump()
    check(f"inline code {name} stays Monospace", part(te, "def") == (MONO, True, False), part(te, "def"))
    for w in ("abc", "ghi"): check(f"… the text around it gets the note's font: {w}", part(te, w) == ([te._note_family()], False, False), part(te, w))
    check("… the same after a restart", part(again(n), "def") == (MONO, True, False))
    html, s = te.toHtml(), te.document().availableUndoSteps()
    app._apply_theme_live("dark"); pump(); app._apply_theme_live("light"); pump()
    check("… a theme change has nothing to put right", te.toHtml() == html)
    check("… and adds no Ctrl+Z step", te.document().availableUndoSteps() == s, (s, te.document().availableUndoSteps()))
    te.setFocus(); key(te, K.Key_Z, CT); check("… one Ctrl+Z brings the block back", [fonts(b) for b in blocks(te)] == on and te._is_code_block(blocks(te)[0]))
# The caret inside the chip: what is typed next belongs to it.
n, te = made(True); select(te, 5, 5); n._toggle_code_block(); pump(); typ(te, "x")
check("typing inside the chip is Monospace too", part(te, "dxef") == (MONO, True, False), [fonts(b) for b in blocks(te)])
n, te = made(True); select(te, 2, 2); n._toggle_code_block(); pump(); typ(te, "x")
check("typing outside it is the note's font", part(te, "abxc") == ([te._note_family()], False, False), [fonts(b) for b in blocks(te)])
# Several lines at once.
n, te = new("one two"); key(te, K.Key_Return); typ(te, "three four"); key(te, K.Key_Return); typ(te, "five")
for w in ("two", "four"):
    b = line(te, w); p = b.position() + b.text().index(w); select(te, p, p + len(w)); te.toggle_inline_code(); pump()
end = te.document().characterCount() - 1
select(te, 0, end); n._toggle_code_block(); pump(); check("(set up: all code)", all(te._is_code_block(b) for b in blocks(te)))
select(te, 0, end); n._toggle_code_block(); pump()
check("several lines: every chip stays Monospace", all(part(te, w)[:2] == (MONO, True) for w in ("two", "four")), [fonts(b) for b in blocks(te)])
check("several lines: the rest gets the note's font", all(part(te, w)[:2] == ([te._note_family()], False) for w in ("one", "three", "five")), [fonts(b) for b in blocks(te)])

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAIL'}")
sys.stdout.flush(); os._exit(1 if fails else 0)
