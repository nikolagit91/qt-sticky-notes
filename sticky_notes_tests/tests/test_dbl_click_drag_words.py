"""Guard (K-153, GNOME report 2026-12-10): a drag after a double-click goes
word by word to where the pointer IS, however fast the hand moves.

Qt's own word-wise drag ignores every move whose pointer lies past the end of
the line, and over a word takes only up to the word's NEARER edge — so the
result was the last move that happened to land on text: "cd" + a drag right
rarely reached "ef", "ab" + a drag to the line end mostly stopped at the link
(p3c6/probe_dbl_drag_end.py: the same on a bare QTextEdit). Now the word
under the pointer comes whole, and past the line end the selection reaches
the line end.
"""

import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k153_")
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
from PyQt6.QtCore import Qt, QMimeData, QEvent, QPointF
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QMouseEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(460, 240); n.show(); app.processEvents(); te.setFocus()
te.open_link = lambda href: None      # the double-click's first click opens a link
vp = te.viewport()
L, NB, NM = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier

def settle():
    for _ in range(3):
        app.processEvents()

HREF = "https://example.com"
LINK = (8, 8 + len(HREF))                     # "uv xy ab" + link + "cd ef"
AB, XY = 6, 3
TEXT = "uv xy ab" + HREF + "cd ef"

def build():
    c = te.textCursor(); c.setPosition(0); te.setTextCursor(c)
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    QTest.keyClicks(te, "uv xy ab")
    md = QMimeData(); md.setText(HREF); te.insertFromMimeData(md); settle()
    QTest.keyClicks(te, "cd ef"); settle()
    QTest.qWait(700)                          # no triple-click with the last test

def pt(p):
    c = QTextCursor(te.document()); c.setPosition(p)
    return te.cursorRect(c).center() + type(te.cursorRect(c).center())(2, 0)

def left_of(p):
    """A point over the LEFT part of char p — Qt's word-wise drag takes a
    word when the pointer is nearer its start."""
    a, b = pt(p), pt(p + 1)
    return type(a)((3 * a.x() + b.x()) // 4, a.y())

def ev(t, at, btn, btns):
    QApplication.sendEvent(vp, QMouseEvent(t, QPointF(at), QPointF(vp.mapToGlobal(at)), btn, btns, NM))
    app.processEvents()

def dclick(p, drag_to=None):
    q = pt(p)
    ev(QEvent.Type.MouseButtonPress, q, L, L)
    ev(QEvent.Type.MouseButtonRelease, q, L, NB)
    ev(QEvent.Type.MouseButtonDblClick, q, L, L)
    if drag_to is not None:
        r = drag_to if not isinstance(drag_to, int) else pt(drag_to)
        ev(QEvent.Type.MouseMove, q + type(q)(1, 0), NB, L)    # a hand
        ev(QEvent.Type.MouseMove, r, NB, L)
        q = r
    ev(QEvent.Type.MouseButtonRelease, q, L, NB)
    settle()

def span():
    c = te.textCursor()
    return (c.selectionStart(), c.selectionEnd()) if c.hasSelection() else None

def sel_text():
    s = span()
    return te.toPlainText()[s[0]:s[1]] if s else ""


def drag(p, to, step):
    """Double-click char p, then a hand moving in `step`-px jumps to `to`."""
    q = pt(p)
    ev(QEvent.Type.MouseButtonPress, q, L, L)
    ev(QEvent.Type.MouseButtonRelease, q, L, NB)
    ev(QEvent.Type.MouseButtonDblClick, q, L, L)
    x = q.x()
    sgn = 1 if to.x() >= x else -1
    while (to.x() - x) * sgn > 0:
        x += sgn * min(step, abs(to.x() - x))
        ev(QEvent.Type.MouseMove, type(q)(x, to.y()), NB, L)
    ev(QEvent.Type.MouseButtonRelease, to, L, NB)
    settle()

def past_end(p):
    a = pt(p)
    return type(a)(vp.width() - 4, a.y())

END = len(TEXT)
for step in (3, 8, 20, 40, 400):
    build(); drag(END - 4, past_end(END - 1), step)
    check(f"dbl-click \"cd\" + drag past the line end ({step} px jumps): \"cd ef\"",
          span() == (LINK[1], END), (span(), sel_text()))
    build(); drag(AB, past_end(END - 1), step)
    check(f"dbl-click \"ab\" + drag past the line end ({step} px jumps): to the end",
          span() == (AB, END), (span(), sel_text()))

# Over a word the whole word comes, also over the half nearer the double-click
def right_of(p):
    a, b = pt(p), pt(p + 1)
    return type(a)((a.x() + 3 * b.x()) // 4, a.y())
for step in (3, 40):
    build(); drag(END - 1, right_of(XY + 1), step)
    check(f"dbl-click \"ef\" + drag left onto the end of \"xy\" ({step} px): from \"xy\"",
          span() == (XY, END), (span(), sel_text()))
    build(); drag(LINK[1], left_of(END - 2), step)
    check(f"dbl-click \"cd\" + drag right onto the start of \"ef\" ({step} px): \"cd ef\"",
          span() == (LINK[1], END), (span(), sel_text()))

# A wrapped line: past ITS end the drag stops there, not in the next line
WRAP = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma"
te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
QTest.keyClicks(te, WRAP); settle(); QTest.qWait(700)
lay = te.document().firstBlock().layout()
check("the wrap test text wraps", lay.lineCount() >= 2, lay.lineCount())
l0 = lay.lineAt(0)
l0_end = l0.textStart() + l0.textLength()
while WRAP[l0_end - 1] == " ":
    l0_end -= 1
for step in (8, 40):
    drag(0, past_end(l0_end - 1), step)
    check(f"wrapped line: dbl-click + drag past its end ({step} px) ends at its last word",
          span() == (0, l0_end), (span(), sel_text(), l0_end))
    QTest.qWait(700)

# Two lines, the first ending in a link: a drag to the second line's start
# stays in that line (a line's separator may carry the link's href)
te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
QTest.keyClicks(te, "go ")
md = QMimeData(); md.setText(HREF); te.insertFromMimeData(md); settle()
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, "one two"); settle()
QTest.qWait(700)
L2 = 3 + len(HREF) + 1
check("two-line text as planned", te.toPlainText() == "go " + HREF + "\none two", te.toPlainText())
a = pt(L2)
drag(L2 + 5, type(a)(1, a.y()), 40)
check("dbl-click \"two\" + drag left past the line start: from the line start",
      span() == (L2, L2 + 7), (span(), sel_text()))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
