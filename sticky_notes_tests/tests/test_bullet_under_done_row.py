"""Guard (K-222, review 2026-12 pass 7 comb 8): Backspace at the start of a bullet
item, or an indented line, right below a TICKED row takes the bullet / one level off,
as below any other line. The lock refused the key: joining into a ticked row is not
allowed, but this Backspace joins nothing.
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

def under(kind, edge=False, ticked=True):
    n, te = new()
    if edge: paste(te, "<table><tr><td>done</td><td>line</td></tr></table>")
    else: typ(te, "done"); key(te, K.Key_Return); typ(te, "line")
    caret(te, at(te, "done")); te.toggle_checklist()
    if ticked: te.toggle_checkbox(te.document().findBlock(at(te, "done")).position())
    caret(te, at(te, "line"))
    if kind == "bullet": bullets(te)
    if kind == "indented":
        c = te.textCursor(); bf = c.blockFormat(); bf.setIndent(1); c.setBlockFormat(bf)
    caret(te, at(te, "line"))
    return n, te
def state(te):
    b = te.document().findBlock(at(te, "line")); return b.text(), b.textList() is not None, b.blockFormat().indent()
def all_text(te): return [b.text().replace("\u00a0", " ") for b in lines(te) if b.text()]

for edge in (False, True):
    where = "in the next cell" if edge else "on the next line"
    for m in (M.NoModifier, CT):
        n, te = under("bullet", edge); was = state(te); key(te, K.Key_Backspace, m)
        check(f"{'Ctrl+' if m else ''}Backspace takes the bullet off {where}", state(te)[:2] == ("line", False), state(te))
        check("  the ticked row stays", all_text(te) == ["☑ done", "line"], all_text(te))
        key(te, K.Key_Z, CT); check("  one Ctrl+Z", state(te) == was, state(te))
    n, te = under("indented", edge); key(te, K.Key_Backspace)
    check(f"an indented line steps out {where}", state(te) == ("line", False, 0), state(te))

print("== the lock itself")
n, te = under("bullet")
for _ in range(4): key(te, K.Key_Backspace)
check("then nothing joins the ticked row", all_text(te) == ["☑ done", "line"], all_text(te))
n, te = under("plain"); key(te, K.Key_Backspace); check("a plain line: refused at once", all_text(te) == ["☑ done", "line"], all_text(te))
n, te = under("plain", ticked=False); key(te, K.Key_Backspace); check("below an open item it joins", all_text(te) == ["☐ doneline"], all_text(te))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
