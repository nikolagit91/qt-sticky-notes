"""Guard (K-155, review 2026-12 prolaz 3 češalj 7): a drag after a
double-click takes the word UNDER the pointer also at a link's edge.

At "ab" glued to a link one caret position is the edge between "b" and "h":
_drag_word_edge only had that position (cursorForPosition = the nearest edge),
so with the pointer still on the right half of "b" the drag took the whole
link — half a letter early (and back from "cd ef", on the left half of "c").
Between plain words a space takes that half letter, so only a link's edge
needs the pointer's own letter. User rule (K-153): the whole word under the
pointer.
"""

import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k155_")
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

def right_of(p):
    a, b = pt(p), pt(p + 1)
    return type(a)((a.x() + 3 * b.x()) // 4, a.y())

S_AB, S_LINK = "xy ab", "xy ab" + HREF
for step in (3, 40):
    # forward from "xy": the letter under the pointer decides
    build(); drag(XY, right_of(LINK[0] - 1), step)
    check(f"\"xy\" + drag onto the right half of \"b\" ({step} px): up to \"ab\"",
          sel_text() == S_AB, sel_text())
    build(); drag(XY, left_of(LINK[0]), step)
    check(f"\"xy\" + drag onto the left half of the link's \"h\" ({step} px): the link",
          sel_text() == S_LINK, sel_text())
    build(); drag(XY, right_of(LINK[1] - 1), step)
    check(f"\"xy\" + drag onto the right half of the link's last \"m\" ({step} px): the link, not \"cd\"",
          sel_text() == S_LINK, sel_text())
    build(); drag(XY, left_of(LINK[1]), step)
    check(f"\"xy\" + drag onto the left half of \"c\" ({step} px): \"cd\" too",
          sel_text() == S_LINK + "cd", sel_text())
    # backward from "ef"
    build(); drag(END - 1, left_of(LINK[1]), step)
    check(f"\"ef\" + drag onto the left half of \"c\" ({step} px): from \"cd\"",
          sel_text() == "cd ef", sel_text())
    build(); drag(END - 1, right_of(LINK[1] - 1), step)
    check(f"\"ef\" + drag onto the right half of the link's last \"m\" ({step} px): the link",
          sel_text() == HREF + "cd ef", sel_text())
    build(); drag(END - 1, left_of(LINK[0]), step)
    check(f"\"ef\" + drag onto the left half of the link's \"h\" ({step} px): the link, not \"ab\"",
          sel_text() == HREF + "cd ef", sel_text())
    build(); drag(END - 1, right_of(LINK[0] - 1), step)
    check(f"\"ef\" + drag onto the right half of \"b\" ({step} px): \"ab\" too",
          sel_text() == "ab" + HREF + "cd ef", sel_text())

# The double-clicked word's own edge: from "ab" onto the link's first letter
build(); drag(AB, left_of(LINK[0]), 3)
check("\"ab\" + drag onto the left half of the link's \"h\": the link comes",
      sel_text() == "ab" + HREF, sel_text())
build(); drag(AB, right_of(LINK[0] - 1), 3)
check("\"ab\" + a wobble on its own \"b\": just \"ab\"", sel_text() == "ab", sel_text())
# …and from "cd" back onto the link's last letter
build(); drag(LINK[1], right_of(LINK[1] - 1), 3)
check("\"cd\" + drag onto the right half of the link's last \"m\": the link comes",
      sel_text() == HREF + "cd", sel_text())
build(); drag(LINK[1], left_of(LINK[1]), 3)
check("\"cd\" + a wobble on its own \"c\": just \"cd\"", sel_text() == "cd", sel_text())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
