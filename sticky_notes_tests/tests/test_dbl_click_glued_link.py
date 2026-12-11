"""Guard (K-153): for a double-click a link's edge is a word's edge, both ways,
also while the double-click DRAGS (Qt extends word by word).

"uv xy abhttps://example.comcd ef" — text typed right up to a link: Qt takes
"abhttps" / "comcd" as words. Before: a double-click on "ab" then a drag LEFT
took the link (Qt re-takes its word on every move, its anchor inside the
link, and the link rule spread it); a double-click ON the link took "ab" or
"cd" with it. Now the drag grows from the word actually selected, and a
double-click on the link selects exactly the link.

(The drag goes to "xy", not to the line's very first letter: there Qt's own
word-wise drag does not extend at all — measured on a bare QTextEdit,
p3c6/probe_bare_dbl_drag.py.)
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

build()
check("the text is as planned", te.toPlainText() == TEXT, te.toPlainText())

# (a) a double-click on the word next to the link, then a drag AWAY from it
build(); dclick(AB, drag_to=left_of(XY))
s = span()
check("dbl-click \"ab\" + drag left: ends where \"ab\" ends", s is not None and s[1] == AB + 2, (s, sel_text()))
check("…and reaches \"xy\"", s is not None and s[0] == XY, (s, sel_text()))
build(); dclick(LINK[1], drag_to=LINK[1] + 4)
s = span()
check("dbl-click \"cd\" + drag right: starts where \"cd\" starts", s is not None and s[0] == LINK[1], (s, sel_text()))
check("…and reaches \"ef\"", s is not None and s[1] >= LINK[1] + 4, (s, sel_text()))

# …a drag ONTO the link takes the whole link (one piece)
build(); dclick(AB, drag_to=LINK[1] + 4)
s = span()
check("dbl-click \"ab\" + drag right past the link: \"ab\" + the whole link + more",
      s is not None and s[0] == AB and s[1] >= LINK[1] + 4, (s, sel_text()))

# (b) a double-click ON the link: exactly the link
for label, at in (("\"https\"", LINK[0] + 2), ("\"example\"", LINK[0] + 10), ("\"com\"", LINK[1] - 2)):
    build(); dclick(at)
    check(f"dbl-click on {label} of the link selects exactly the link", span() == LINK, (span(), sel_text()))
build(); dclick(LINK[1] - 2, drag_to=left_of(XY))
s = span()
check("dbl-click on the link + drag left: ends at the link's end", s is not None and s[1] == LINK[1], (s, sel_text()))
check("…and reaches \"xy\"", s is not None and s[0] == XY, (s, sel_text()))

# The word double-click itself still works (K-152 follow-up)
build(); dclick(AB)
check("dbl-click \"ab\" alone: just ab", span() == (AB, AB + 2), (span(), sel_text()))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
