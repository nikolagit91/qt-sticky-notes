"""Guard (K-239, review 2026-12 pass 7 comb 15): a line typed after a PASTED link is not
underlined after a restart.

Such text carries two marks: "underlined" from the web and, over it, "no line". The step that makes
a sub-item keep its own look (K-237) took the second one off as "just like the note's font", so the
first one counted again, and the line under the link above came with it.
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

def lines(te):
    """(list level, text, bold, italic, underlined, struck, colour, size) as seen, in order."""
    out, b = [], te.document().begin()
    while b.isValid():
        level, it = b.textList().format().indent() if b.textList() else 0, b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat(); x = c.font()
            look = (x.bold(), x.italic(), x.underline(), x.strikeOut(),
                    c.foreground().color().name() if c.foreground().style() != Qt.BrushStyle.NoBrush else "", c.fontPointSize() or 13)
            if out and out[-1][0] == b.blockNumber() and out[-1][3:] == look: out[-1] = out[-1][:2] + (out[-1][2] + f.text(),) + look
            else: out.append((b.blockNumber(), level, f.text()) + look)
        b = b.next()
    return [l[1:] for l in out]
def copied(te):
    """Everything in the note copied into a new one."""
    key(te, K.Key_A, CT); key(te, K.Key_C, CT); _, to = new(); key(to, K.Key_V, CT); return to

DISC = QTextListFormat.Style.ListDisc
LINK, LINE = '<a href="https://e.org">link</a>', "<u>title</u>"
def paste_last(what, how):
    n, te = new()
    if how == "list": paste(te, f"<ul><li>first</li><li>{what}</li></ul>")
    else:
        n._fmt_bullet(DISC); typ(te, "first"); key(te, K.Key_Return); paste(te, f"<p>{what}</p>")
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c); pump()
    return n, te
def enter_sub(te): key(te, K.Key_Return); typ(te, "sub"); key(te, K.Key_Tab)
def type_split(te, text):
    typ(te, text); c = te.textCursor(); c.setPosition(c.position() - 3); te.setTextCursor(c); pump()
    key(te, K.Key_Return); key(te, K.Key_Tab)

for how in ("list", "line"):
    for name, act in (("Enter, sub, Tab", enter_sub), ("typed right behind, split", lambda te: type_split(te, "sub")),
                      ("typed behind a space, split", lambda te: type_split(te, " sub"))):
        n, te = paste_last(LINK, how); act(te); seen = lines(te); what = f"link pasted as a {how}, {name}"
        check(f"{what}: setup", seen[-1][:2] == (2, "sub") and not seen[-1][4] and any(l[1].strip() == "link" and l[4] for l in seen), seen)
        check(f"{what}: the same after a restart", lines(again(n)) == seen, (seen, lines(again(n))))
        check(f"{what}: and copied", lines(copied(te)) == seen, seen)
# underlined on purpose: it stays
n, te = paste_last(LINK, "list"); key(te, K.Key_Return); n._fmt_underline(); typ(te, "sub"); key(te, K.Key_Tab); seen = lines(te)
check("underlined sub-item: stays underlined", seen[-1][4] and lines(again(n)) == seen, (seen, lines(again(n))))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
