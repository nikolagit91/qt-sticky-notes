"""Guard (K-226, review 2026-12 pass 7 comb 9): a line that STARTS with a link.

Asked for the format of the "character" between two lines (or two cells), Qt answers
with the next line's FIRST LETTER. When that letter is a link's, the caret at the
line's start read as inside the link:
  * Shift+Down over the line above took the next line's link along — Delete ate both
  * Backspace there did nothing, or deleted the same link at the end of the line above
  * typed and pasted text landed BEHIND the link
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

def two(above_is_link=False, bullet=False, above="red"):
    n, te = new("" if above_is_link else above)
    if above_is_link: paste(te, A)
    key(te, K.Key_Return)
    if bullet: n._fmt_bullet(QTextListFormat.Style.ListDisc); pump()
    paste(te, A)
    return n, te, te.document().lastBlock().position()
def ime(te, t):
    e = QInputMethodEvent(); e.setCommitString(t); app.sendEvent(te, e); pump()

for same in (False, True):
    up = A if same else "red"
    who = "same link above" if same else "text above"
    for name, do, want in (
        ("Backspace joins the lines", lambda te, p: (select(te, p, p), key(te, K.Key_Backspace)), [up + A]),
        ("Ctrl+Backspace joins the lines", lambda te, p: (select(te, p, p), key(te, K.Key_Backspace, CT)), [up + A]),
        ("Delete above joins the lines", lambda te, p: (select(te, p - 1, p - 1), key(te, K.Key_Delete)), [up + A]),
        ("Ctrl+Delete above joins the lines", lambda te, p: (select(te, p - 1, p - 1), key(te, K.Key_Delete, CT)), [up + A]),
        ("a letter goes in front", lambda te, p: (select(te, p, p), typ(te, "Q")), [up, "Q" + A]),
        ("a space goes in front", lambda te, p: (select(te, p, p), typ(te, " ")), [up, " " + A]),
        ("Enter pushes the link down", lambda te, p: (select(te, p, p), key(te, K.Key_Return)), [up, "", A]),
        ("an input method's letter goes in front", lambda te, p: (select(te, p, p), ime(te, "ž")), [up, "ž" + A]),
        ("pasted text goes in front", lambda te, p: (select(te, p, p), paste(te, "new")), [up, "new" + A]),
        ("two pasted lines go in front", lambda te, p: (select(te, p, p), paste(te, "n1\nn2")), [up, "n1", "n2" + A]),
        ("Shift+Down, Delete: only the line above", lambda te, p: (select(te, 0, 0), key(te, K.Key_Down, SH), key(te, K.Key_Delete)), [A]),
        ("Shift+Down, Ctrl+X: only the line above", lambda te, p: (select(te, 0, 0), key(te, K.Key_Down, SH), key(te, K.Key_X, CT)), [A]),
        ("Shift+Down, a letter: only the line above", lambda te, p: (select(te, 0, 0), key(te, K.Key_Down, SH), typ(te, "Q")), ["Q" + A]),
        ("Shift+Up from the start, Delete: only the line above", lambda te, p: (select(te, p, p), key(te, K.Key_Up, SH), key(te, K.Key_Delete)), [A]),
    ):
        n, te, p = two(same); before = formats(te)
        do(te, p)
        check(f"{who}: {name}", lines(te) == want, lines(te))
        check(f"{who}: {name}: the link is whole", hrefs(te).rstrip("|").endswith("L" * len(A)), hrefs(te))
        new_text = [f for z, f in formats(te) if z in "Qžn12"  and f and f[0] == ""] if "Q" in want[-1] or "ž" in want[-1] else None
        if new_text is not None: check(f"{who}: {name}: it is no link", bool(new_text), hrefs(te))
        key(te, K.Key_Z, CT)
        check(f"{who}: {name}: one Ctrl+Z", formats(te) == before, lines(te))

# a bullet item: Backspace takes the bullet off first, as on any item
n, te, p = two(bullet=True); select(te, p, p); key(te, K.Key_Backspace)
check("bullet: Backspace takes the bullet off", lines(te) == ["red", A], lines(te))
key(te, K.Key_Backspace); key(te, K.Key_Backspace)      # its indent, then the line — as on plain text
check("bullet: then the lines join", lines(te) == ["red" + A], lines(te))
n, te, p = two(bullet=True); select(te, p, p); typ(te, "Q")
check("bullet: a letter goes in front", lines(te) == ["red", "• Q" + A], lines(te))

# cells: the same link in two neighbours
def cells():
    n, te = new(); paste(te, "x", f'<table><tr><td><a href="{A}">one</a></td><td><a href="{A}">two</a></td></tr></table>')
    b = te.document().begin()
    while b.text() != "two": b = b.next()
    return n, te, b.position()
for name, keys in (("Backspace", (K.Key_Backspace,)), ("Ctrl+Backspace", (K.Key_Backspace, CT))):
    n, te, p = cells(); before = lines(te); select(te, p, p); key(te, *keys)
    check(f"cells: {name} at a cell's start changes nothing", lines(te) == before, lines(te))
for name, keys in (("Delete", (K.Key_Delete,)), ("Ctrl+Delete", (K.Key_Delete, CT))):
    n, te, p = cells(); before = lines(te); select(te, p - 1, p - 1); key(te, *keys)
    check(f"cells: {name} at a cell's end changes nothing", lines(te) == before, lines(te))
n, te, p = cells(); select(te, p, p); typ(te, "Q")
check("cells: a letter goes in front", "Qtwo" in lines(te) and "one" in lines(te), lines(te))

# unchanged: inside a link a letter still steps out to its end, a link still goes whole…
n, te, p = two(); select(te, p + 4, p + 4); typ(te, "Q")
check("inside the link: the letter goes behind it", lines(te) == ["red", A + "Q"], lines(te))
n, te, p = two(); end = p + len(A); select(te, end, end); key(te, K.Key_Backspace)
check("behind the link: Backspace takes it whole", lines(te) == ["red", ""], lines(te))
n, te, p = two(); select(te, p, p); key(te, K.Key_Delete)
check("in front of the link: Delete takes it whole", lines(te) == ["red", ""], lines(te))
# …and a colour over both lines leaves the link and its item's marker alone
n, te, p = two(bullet=True); select(te, 0, p + len(A)); n._apply_text_color("#e53935"); pump()
last = te.document().lastBlock()
check("colour over both: the link keeps its own", last.begin().fragment().charFormat().foreground().color().name() == "#1a73e8")
check("colour over both: so does its marker", last.charFormat().foreground().color().name() != "#e53935", last.charFormat().foreground().color().name())

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
