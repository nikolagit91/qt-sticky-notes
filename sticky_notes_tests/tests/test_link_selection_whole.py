"""Guard (K-152, user decision 2026-12-09): a link is ONE piece. A selection
never takes part of it — an end that would land inside a link snaps to the
link's edge, so the whole link is in or the whole link is out. What is done to
the selection (type, IME, Delete, Ctrl+X, Ctrl+C, paste) is then done to the
whole link; the text can never split it.

  - mouse drag: the end inside a link spreads outward (whole link in), the
    side of the press decides the anchor — no flicker while moving inside it;
  - keyboard (Shift+arrows): the caret end jumps over the link in the
    direction it moves (Shift+Left from a link's end leaves it out again);
  - double-click on a word in a link selects the link;
  - a partial selection set by code is treated as the whole link when a key,
    the input method or a paste acts on it;
  - checklist boxes are not links here.

Before: part of a link selected + a letter → "ab htx/example.com cd", the letter
inside the link (old code) / plain text between two halves of the link (the
first K-152 fix, decision A — rejected by the user: "nema mi to logike").
"""

import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k152b_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, info=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}" + (f"   {info}" if info and not cond else ""))
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QMimeData, QEvent
from PyQt6.QtGui import QTextCursor, QInputMethodEvent, QTextCharFormat, QKeyEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(420, 240); n.show(); app.processEvents(); te.setFocus()
opened = []
te.open_link = lambda href: opened.append(href)     # a drag must never open it
vp = te.viewport()
L = Qt.MouseButton.LeftButton
NM = Qt.KeyboardModifier.NoModifier
SH = Qt.KeyboardModifier.ShiftModifier
CT = Qt.KeyboardModifier.ControlModifier

def settle():
    for _ in range(3):
        app.processEvents()

HREF = "https://example.com"
L0, L1 = 3, 3 + len(HREF)          # "ab " + link + " cd"

def build():
    c = te.textCursor(); c.setPosition(0); te.setTextCursor(c)
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    md = QMimeData(); md.setText("ab " + HREF + " cd"); te.insertFromMimeData(md); settle()

def caret(p):
    c = te.textCursor(); c.setPosition(p); te.setTextCursor(c); settle()

def sel(a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c); settle()

def span():
    c = te.textCursor()
    return (c.selectionStart(), c.selectionEnd())

def href_at(p):
    c = QTextCursor(te.document()); c.setPosition(p); c.setPosition(p + 1, QTextCursor.MoveMode.KeepAnchor)
    f = c.charFormat(); return f.anchorHref() if f.isAnchor() else ""

def keys(k, mods=NM, times=1):
    for _ in range(times):
        QTest.keyClick(te, k, mods)
    settle()

def pt(p):
    c = QTextCursor(te.document()); c.setPosition(p)
    return te.cursorRect(c).center()

# ── keyboard ─────────────────────────────────────────────────────────────────
build(); caret(L0 + 5); keys(Qt.Key.Key_Right, SH)
check("Shift+Right from inside a link selects the whole link", span() == (L0, L1), span())
keys(Qt.Key.Key_Left, SH)
check("…Shift+Left then leaves the link out again (no selection)",
      not te.textCursor().hasSelection(), span())

build(); caret(L1 + 2); keys(Qt.Key.Key_Left, SH, 3)
check("Shift+Left into a link from the right takes the whole link", span() == (L0, L1 + 2), span())
keys(Qt.Key.Key_Right, SH)
check("…Shift+Right then drops the whole link again", span() == (L1, L1 + 2), span())

build(); caret(0)
inside = []
for _ in range(8):
    keys(Qt.Key.Key_Right, SH | CT)
    c = te.textCursor()
    for p in (c.anchor(), c.position()):
        if L0 < p < L1:
            inside.append(p)
check("Ctrl+Shift+Right word steps never stop inside the link", not inside, inside)

# ── mouse ────────────────────────────────────────────────────────────────────
build(); caret(0); opened.clear()
QTest.mousePress(vp, L, NM, pt(L0 + 5), 1000)
QTest.mouseMove(vp, pt(L1 + 2)); settle()
check("drag from inside a link to the right: the whole link is in", span() == (L0, L1 + 2), span())
QTest.mouseMove(vp, pt(L0 + 9)); settle()
check("…back inside the link: the whole link (no half)", span() == (L0, L1), span())
QTest.mouseMove(vp, pt(L0 + 7)); settle()
check("…moving inside the link keeps the whole link (no flicker)", span() == (L0, L1), span())
QTest.mouseMove(vp, pt(1)); settle()
check("…on to the left past the link: still the whole link, from the left", span() == (1, L1), span())
QTest.mouseRelease(vp, L, NM, pt(1)); settle()
check("…release keeps it", span() == (1, L1), span())
check("…and a drag opens no link", not opened, opened)

build(); caret(0)
QTest.mousePress(vp, L, NM, pt(1), 1000)
QTest.mouseMove(vp, pt(L0 + 6)); settle()
QTest.mouseRelease(vp, L, NM, pt(L0 + 6)); settle()
check("drag from outside into a link: the whole link is in", span() == (1, L1), span())

build(); caret(0)
QTest.mouseDClick(vp, L, NM, pt(L0 + 10)); settle()
check("double-click on a word in a link selects the whole link", span() == (L0, L1), span())

# A word glued to a link ("abhttps://example.comcd" — typed right up to it):
# for a double-click the link's edge is a word's edge. Qt takes "abhttps" as
# the word, which spread over the whole link (GNOME report 2026-12-09).
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QMouseEvent
def glued():
    c = te.textCursor(); c.setPosition(0); te.setTextCursor(c)
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    QTest.keyClicks(te, "ab")
    md = QMimeData(); md.setText(HREF); te.insertFromMimeData(md); settle()
    QTest.keyClicks(te, "cd"); settle()
G1 = 2 + len(HREF)
glued()
check("glued: the text is ab + link + cd", te.toPlainText() == "ab" + HREF + "cd"
      and href_at(2) == HREF and not href_at(1) and not href_at(G1), te.toPlainText())

def dclick(p, jitter=False):
    """A real double-click: press, release, press (double-click), [a 1-px
    wobble with the button held — a hand], release."""
    q = pt(p) + type(pt(p))(2, 0)
    def ev(t, at, btn, btns):
        QApplication.sendEvent(vp, QMouseEvent(t, QPointF(at), QPointF(vp.mapToGlobal(at)), btn, btns, NM))
        app.processEvents()
    ev(QEvent.Type.MouseButtonPress, q, L, L)
    ev(QEvent.Type.MouseButtonRelease, q, L, Qt.MouseButton.NoButton)
    ev(QEvent.Type.MouseButtonDblClick, q, L, L)
    if jitter:
        ev(QEvent.Type.MouseMove, q + type(q)(1, 0), Qt.MouseButton.NoButton, L)
    ev(QEvent.Type.MouseButtonRelease, q, L, Qt.MouseButton.NoButton)
    settle()

for jitter in (False, True):
    tag = " (+ wobble)" if jitter else ""
    glued(); QTest.qWait(700); opened.clear(); dclick(0, jitter)
    check(f"glued: double-click on \"ab\" selects only ab{tag}", span() == (0, 2), span())
    glued(); QTest.qWait(700); dclick(G1, jitter)
    check(f"glued: double-click on \"cd\" selects only cd{tag}", span() == (G1, G1 + 2), span())
    check(f"glued: …and opens no link{tag}", not opened, opened)
glued(); QTest.qWait(700); dclick(8)
check("glued: double-click on the link selects the whole link", span() == (2, G1), span())

build(); QTest.qWait(700); dclick(L1 + 1)
check("spaced: double-click on \"cd\" selects only cd", span() == (L1 + 1, L1 + 3), span())

# ── what is done to it is done to the whole link ────────────────────────────
build(); caret(L0 + 5); keys(Qt.Key.Key_Right, SH); keys(Qt.Key.Key_Delete)
check("Delete over it removes the whole link", te.toPlainText() == "ab  cd", te.toPlainText())

build(); caret(L0 + 5); keys(Qt.Key.Key_Right, SH); keys(Qt.Key.Key_X, CT)
check("Ctrl+X cuts the whole link", te.toPlainText() == "ab  cd", te.toPlainText())
check("…the clipboard holds the whole address", QApplication.clipboard().text() == HREF,
      QApplication.clipboard().text())
keys(Qt.Key.Key_V, CT)
check("…Ctrl+V puts the link back", te.toPlainText() == "ab " + HREF + " cd"
      and href_at(L0 + 5) == HREF, (te.toPlainText(), href_at(L0 + 5)))

# A partial selection set by code: whatever acts on it takes the whole link.
build(); sel(L0 + 2, L0 + 7); keys(Qt.Key.Key_C, CT)
check("Ctrl+C over part of a link copies the whole link", QApplication.clipboard().text() == HREF,
      QApplication.clipboard().text())

for how in ("key", "ime commit", "ime preedit+commit", "Backspace", "paste"):
    build(); sel(L0 + 2, L0 + 7)
    if how == "key":
        te.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_C, NM, "x"))
    elif how == "ime commit":
        ev = QInputMethodEvent("", []); ev.setCommitString("x"); te.inputMethodEvent(ev)
    elif how == "ime preedit+commit":
        te.inputMethodEvent(QInputMethodEvent("u", [])); settle()
        ev = QInputMethodEvent("", []); ev.setCommitString("x"); te.inputMethodEvent(ev)
    elif how == "Backspace":
        keys(Qt.Key.Key_Backspace)
    else:
        md = QMimeData(); md.setText("x"); te.insertFromMimeData(md)
    settle()
    want = "ab  cd" if how == "Backspace" else "ab x cd"
    check(f"part of a link + {how}: the whole link goes", te.toPlainText() == want, te.toPlainText())
    check(f"part of a link + {how}: no piece of the link is left",
          not any(href_at(p) for p in range(len(te.toPlainText()))))

# ── checklist boxes are not links here ───────────────────────────────────────
c = te.textCursor(); c.setPosition(0); te.setTextCursor(c)
te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
QTest.keyClicks(te, "mlijeko"); te.toggle_checklist(); settle()
b = te.document().begin(); start = b.position() + te._box_len(b.text())
caret(start + 2); keys(Qt.Key.Key_Right, SH)
check("in a checklist row Shift+Right selects one letter", span() == (start + 2, start + 3), span())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
