"""Guard (K-156, review 2026-12 prolaz 3 češalj 8): the letter under the
pointer decides at a link's edge also where the line SOFT-WRAPS right there.

K-155 measured the edge with cursorRect(edge) — at a soft wrap that is the
START of the next visual line (x≈4, one line down), so a pointer still on the
link's last letter "/" read as past the edge: a drag from "xy" took "cdcd"
from the next line, a drag back from "ef" left the link out. A URL ending in
"/" may wrap right after it (p3c8/probe_link_edge_softwrap.log).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k156_")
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
from PyQt6.QtCore import Qt, QMimeData, QEvent, QPointF, QPoint
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QMouseEvent, QFontMetrics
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

def ev(t, at, btn, btns):
    QApplication.sendEvent(vp, QMouseEvent(t, QPointF(at), QPointF(vp.mapToGlobal(at)), btn, btns, NM))
    app.processEvents()

HREF = "https://example.com/"
TAIL = "cdcd ef"

def build(prefix):
    c = te.textCursor(); c.setPosition(0); te.setTextCursor(c)
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    QTest.keyClicks(te, prefix)
    md = QMimeData(); md.setText(HREF); te.insertFromMimeData(md); settle()
    QTest.keyClicks(te, TAIL); settle()
    QTest.qWait(700)                          # no triple-click with the last drag

def lines():
    b = te.document().begin(); lay = b.layout(); t = b.text()
    return [t[lay.lineAt(i).textStart(): lay.lineAt(i).textStart() + lay.lineAt(i).textLength()]
            for i in range(lay.lineCount())]

def rect(p):
    c = QTextCursor(te.document()); c.setPosition(p); return te.cursorRect(c)

def sel_text():
    c = te.textCursor()
    return te.document().toPlainText()[c.selectionStart():c.selectionEnd()]

def drag(p, to):
    """Double-click char p, then a hand moving in 3-px steps to `to`."""
    q = rect(p).center() + QPoint(2, 0)
    ev(QEvent.Type.MouseButtonPress, q, L, L)
    ev(QEvent.Type.MouseButtonRelease, q, L, NB)
    ev(QEvent.Type.MouseButtonDblClick, q, L, L)
    x, y = q.x(), q.y()
    while (x, y) != (to.x(), to.y()):
        x += max(-3, min(3, to.x() - x)); y += max(-3, min(3, to.y() - y))
        ev(QEvent.Type.MouseMove, QPoint(x, y), NB, L)
    ev(QEvent.Type.MouseButtonRelease, to, L, NB)
    settle()

# A prefix that makes the line wrap exactly after the link ("…/" | "cdcd ef")
prefix = None
for k in range(60):
    p = "w " * k + "xy "
    build(p)
    ls = lines()
    if len(ls) > 1 and ls[0].endswith(HREF) and ls[1].startswith("cdcd"):
        prefix = p
        break
check("set-up: the line wraps right after the link", prefix is not None, lines())
if prefix is None:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)

EDGE = len(prefix) + len(HREF)                # link end = start of "cdcd", the wrap
XY, EF = len(prefix) - 3, EDGE + len(TAIL) - 2
adv = QFontMetrics(te.document().defaultFont()).horizontalAdvance("/")
slash = rect(EDGE - 1)                        # "/" — the first line's last letter
on_slash = {f: QPoint(slash.x() + int(adv * f), slash.center().y()) for f in (0.25, 0.75)}
c_rect = rect(EDGE + 1)                       # second "c"… its line, the second
first_c = QPoint(rect(EDGE).x() + 2, c_rect.center().y())   # left part of the first "c"
check("set-up: \"/\" and \"cdcd\" on two lines", c_rect.y() > slash.y(), (slash, c_rect))

LINK_ON = te.document().toPlainText()[XY:EDGE]
for f, name in ((0.25, "left"), (0.75, "right")):
    build(prefix); drag(XY, on_slash[f])
    check(f"\"xy\" + drag onto the {name} part of the link's last \"/\": the link, not \"cdcd\"",
          sel_text() == LINK_ON, sel_text())
    build(prefix); drag(EF, on_slash[f])
    check(f"\"ef\" + drag back onto the {name} part of \"/\": the link comes",
          sel_text() == HREF + TAIL, sel_text())
build(prefix); drag(XY, first_c)
check("\"xy\" + drag onto the next line's first \"c\": \"cdcd\" comes",
      sel_text() == LINK_ON + "cdcd", sel_text())
build(prefix); drag(EF, first_c)
check("\"ef\" + drag back onto the next line's first \"c\": from \"cdcd\", no link",
      sel_text() == TAIL, sel_text())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
