"""Guard (review 2026-12 K-189, O-95, O-96): a line that becomes part of a code
block looks like code at once, in the same Ctrl+Z.

An ordinary line joined to the code above it (Backspace at its start, Delete at
the code's end, a selection over both replaced) went into the dark box in its own
dark ink and font — unreadable until a theme change or a restart. The same after
Ctrl+A in an empty code block; and lines moved with Alt+arrows kept the room of
their old place, which the next theme change then wrote into the note.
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
from PyQt6.QtGui import QInputMethodEvent, QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier
def pump():
    for _ in range(4): app.processEvents()
def key(te, k, m=M.NoModifier, times=1):
    for _ in range(times): QTest.keyClick(te, k, m)
    pump()
def lines(te):
    """[(text, is code, every letter in the code's ink and font)]"""
    out, b = [], te.document().begin()
    while b.isValid():
        good, it = True, b.begin()
        while not it.atEnd():
            f = it.fragment().charFormat(); it += 1
            good &= f.foreground().style() != Qt.BrushStyle.NoBrush and f.foreground().color() == te.code_fg_color \
                    and f.fontFamilies() == ["Monospace"]
        out.append((b.text(), te._is_code_block(b), good)); b = b.next()
    return out
def new(code="kod", plain="obican"):
    """A code line with an ordinary line below; the caret at that line's start."""
    n = app.create_new_note(); n.show(); te = n.text_edit; te.setFocus(); pump()
    te.toggle_code_block(); QTest.keyClicks(te, code); key(te, K.Key_Return)
    te.toggle_code_block(); QTest.keyClicks(te, plain); key(te, K.Key_Home)
    return n, te
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def paste(te, text=None, html=None):
    m = QMimeData()
    if html: m.setHtml(html)
    if text: m.setText(text)
    app.clipboard().setMimeData(m); key(te, K.Key_V, M.ControlModifier)
def ime(te, text):
    ev = QInputMethodEvent(); ev.setCommitString(text); app.sendEvent(te, ev); pump()
n, te = new()
check("setup: code above, an ordinary line below", [l[:2] for l in lines(te)] == [("kod", True), ("obican", False)] and lines(te)[0][2], lines(te))

# "kod" = 0–3, "obican" = 4–10
for label, act, want in (
        ("Backspace at the line's start", lambda te: key(te, K.Key_Backspace), "kodobican"),
        ("Delete at the code's end", lambda te: (key(te, K.Key_Left), key(te, K.Key_Delete)), "kodobican"),
        ("a selection over both, Delete", lambda te: (select(te, 2, 6), key(te, K.Key_Delete)), "koican"),
        ("…Ctrl+X", lambda te: (select(te, 2, 6), key(te, K.Key_X, M.ControlModifier)), "koican"),
        ("…a letter typed", lambda te: (select(te, 2, 6), key(te, K.Key_X)), "koxican"),
        ("…a letter from an input method", lambda te: (select(te, 2, 6), ime(te, "č")), "kočican"),
        ("…text pasted", lambda te: (select(te, 2, 6), paste(te, "X")), "koXican"),
        ("…two lines pasted", lambda te: (select(te, 2, 6), paste(te, "X\nY")), "koX\nYican"),
        ("…Enter", lambda te: (select(te, 2, 6), key(te, K.Key_Return)), "ko\nican")):
    n, te = new(); before = (lines(te), te.document().toHtml()); act(te); now = lines(te)
    check(f"{label}: all of it is code", "\n".join(l[0] for l in now) == want and all(c and g for _, c, g in now), now)
    key(te, K.Key_Z, M.ControlModifier)
    check("…one Ctrl+Z takes it all back", te.document().toHtml() == before[1], lines(te))
    key(te, K.Key_Y, M.ControlModifier)
    check("…and Ctrl+Y brings it again", lines(te) == now, lines(te))

# a line that stays ordinary stays as it is
n, te = new(); key(te, K.Key_Home); QTest.keyClicks(te, "x"); key(te, K.Key_Return)
check("ordinary lines under the code are left alone", [l[:2] for l in lines(te)] == [("kod", True), ("x", False), ("obican", False)], lines(te))

# ── an empty code block, Ctrl+A (O-95) ───────────────────────────────────────
for label, typed in (("typing", lambda te: QTest.keyClicks(te, "a")), ("an input method", lambda te: ime(te, "č"))):
    n = app.create_new_note(); n.show(); te = n.text_edit; te.setFocus(); pump()
    te.toggle_code_block(); key(te, K.Key_A, M.ControlModifier); typed(te); pump()
    check(f"Ctrl+A in an empty code block, {label}: code", all(c and g for _, c, g in lines(te)), lines(te))

# ── Alt+arrows past a code block's edge (O-96) ───────────────────────────────
def room(te):
    out, b = [], te.document().begin()
    while b.isValid(): out.append((b.blockFormat().topMargin(), b.blockFormat().bottomMargin())); b = b.next()
    return out
def settled(te):
    """Would a theme change write anything?"""
    h = te.toHtml(); te.normalize_code_blocks(); return te.toHtml() == h
for down in (True, False):
    n = app.create_new_note(); n.show(); te = n.text_edit; te.setFocus(); pump()
    if down: n._toggle_checklist(); QTest.keyClicks(te, "stavka"); key(te, K.Key_Return); key(te, K.Key_Return)
    te.toggle_code_block(); QTest.keyClicks(te, "a"); key(te, K.Key_Return); QTest.keyClicks(te, "b"); key(te, K.Key_Return, M.ControlModifier)
    if not down: n._toggle_checklist(); QTest.keyClicks(te, "stavka")
    if down: select(te, 4, 4)
    check(f"setup: a checklist row {'above' if down else 'below'} two code lines", [l[0] for l in lines(te)][:3] == (["☐\xa0stavka", "a", "b"] if down else ["a", "b", "☐\xa0stavka"]), lines(te))
    h = te.toHtml()
    key(te, K.Key_Down if down else K.Key_Up, M.AltModifier)
    check(f"Alt+{'Down' if down else 'Up'}: the row is between the code lines", [l[0] for l in lines(te)][:3] == ["a", "☐\xa0stavka", "b"], lines(te))
    r = room(te)
    check("…each code line has the room of its new place", settled(te) and r[0][1] > 0 and r[2][0] > 0, r)
    key(te, K.Key_Z, M.ControlModifier)
    check("…one Ctrl+Z", te.toHtml() == h, lines(te))

print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
