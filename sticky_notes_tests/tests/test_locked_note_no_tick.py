"""Guard (review 2026-11 O-9, user decision 2026-12-01): on a LOCKED note a
click on a checklist box does nothing.

Before: the lock (read-only) blocked typing, the ☑ button and dragging a row by
its box — but a click on a box still ticked / unticked it (with its cascade)
and saved the note. Now the box is as frozen as the rest of the text: no tick,
no hand cursor over it. A link in a locked note still opens.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_lock_o9_")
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key


def settle():
    for _ in range(4):
        QApplication.processEvents()


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.resize(300, 300); n.show(); settle(); te.setFocus(); settle()
    return n, te


def box_point(te, bn=0):
    b = te.document().findBlockByNumber(bn)
    c = QTextCursor(b); r = te.cursorRect(c)
    c.setPosition(b.position() + 1); r2 = te.cursorRect(c)
    return QPoint((r.left() + r2.left()) // 2, r.center().y())


def click(te, pt):
    QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt)
    settle()


def hover(te, pt):
    # Off and back on: a move to the same spot sends no move event.
    QTest.mouseMove(te.viewport(), QPoint(pt.x() + 150, pt.y() + 120)); settle()
    QTest.mouseMove(te.viewport(), pt); settle()
    return te.viewport().cursor().shape()


n, te = fresh()
QTest.keyClicks(te, "milk"); n._toggle_checklist(); settle()
QTest.keyClick(te, K.Key_Return); QTest.keyClicks(te, "bread"); settle()
d = te.document()
pt = box_point(te, 0)
check("box under the point", te.anchorAt(pt) == "x-sticky-check", te.anchorAt(pt))

click(te, pt)
check("unlocked: a click ticks the box", d.begin().text()[0] == "☑", d.begin().text())
click(te, pt)
check("unlocked: a second click unticks it", d.begin().text()[0] == "☐", d.begin().text())

n.toggle_lock(True); settle()
check("note is locked (read-only)", te.isReadOnly())
html0 = te.toHtml()
click(te, pt)
check("locked: a click leaves the box as it is", d.begin().text()[0] == "☐", d.begin().text())
check("locked: nothing changed in the note", te.toHtml() == html0)
check("locked: no hand cursor over the box",
      hover(te, pt) != Qt.CursorShape.PointingHandCursor)

n.toggle_lock(False); settle()
click(te, pt)
check("unlocked again: the click ticks", d.begin().text()[0] == "☑", d.begin().text())
check("unlocked: hand cursor over the box",
      hover(te, pt) == Qt.CursorShape.PointingHandCursor)

print("a link in a locked note still opens")
n, te = fresh()
te.insertHtml('<a href="https://example.org">example</a>'); settle()
opened = []
te.open_link = lambda href: opened.append(href)
n.toggle_lock(True); settle()
c = QTextCursor(te.document()); c.setPosition(2)
lp = te.cursorRect(c).center()
check("link under the point", te.anchorAt(lp) == "https://example.org", te.anchorAt(lp))
check("locked: hand cursor over a link", hover(te, lp) == Qt.CursorShape.PointingHandCursor)
click(te, lp)
check("locked: the link opens", opened == ["https://example.org"], opened)

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
