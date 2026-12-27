"""Guard (K-223, review 2026-12 pass 7 comb 8): { } on and off again leaves a link in
its own colour. The code colour was taken off and nothing put in its place, so the link
looked like plain underlined text until the next start.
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

def lines(te):
    d = te.document(); return [d.findBlockByNumber(i) for i in range(d.blockCount())]
def at(te, t):
    """Position of the text `t`."""
    for b in lines(te):
        if t in b.text(): return b.position() + b.text().index(t)
    raise AssertionError("no " + repr(t))
def caret(te, p): select(te, p, p)
def runs(te):
    """[(text, format)] of every run of letters."""
    out = []
    for b in lines(te):
        it = b.begin()
        while not it.atEnd():
            out.append((it.fragment().text(), it.fragment().charFormat())); it += 1
    return out

LINK = '<p>see <a href="https://e.org/H">link</a> and <a href="file:///tmp">folder</a> end</p>'
def inks(te): return [(t.strip(), f.foreground().color().name() if f.foreground().style() != Qt.BrushStyle.NoBrush else "", f.isAnchor()) for t, f in runs(te) if t.strip()]
for theme in ("light", "dark"):
    app._set_theme(theme)
    n, te = new(); paste(te, LINK, "see link and folder end"); was = inks(te)
    caret(te, 0); n._toggle_code_block()
    check(f"{theme}: in code the text is code coloured", all(c == te.code_fg_color.name() for _, c, _ in inks(te)), inks(te))
    n._toggle_code_block()
    check(f"{theme}: links have their colours again", inks(te) == was, inks(te))
    check(f"{theme}: the same after a restart", inks(again(n)) == was, inks(again(n)))
    key(te, K.Key_Z, CT); key(te, K.Key_Z, CT); check(f"{theme}: two Ctrl+Z", inks(te) == was, inks(te))
app._set_theme("light")
n, te = new(); paste(te, LINK, "x"); caret(te, 0); te.toggle_checklist(); te.toggle_checkbox(0); was = inks(te)
select(te, 0, te.document().characterCount() - 1); te.toggle_checklist(); n._toggle_code_block(); n._toggle_code_block()
check("a line that was ticked before", [x for x in inks(te) if x[2]] == [("link", "#1a73e8", True), ("folder", "#b35900", True)], inks(te))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
