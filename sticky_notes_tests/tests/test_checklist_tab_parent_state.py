"""Tab / Shift+Tab in a checklist keep "a parent is ☑ exactly when all its
sub-items are ☑" — through the REAL keys and the real box click (review
2026-11 K-113).

Since K-53 Tab goes through _indent_check_rows; the only test of this rule
went through the old _change_indent, which nothing in the app calls any more.
Measured: with the _reconcile_checklist() call taken out of
_indent_check_rows, all 18 tests that press Tab still passed and the random
tester was clean — while ☑ a + Tab on ☐ b left a done parent over an undone
sub-item.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_tabstate_")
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
    for _ in range(3):
        QApplication.processEvents()


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.resize(320, 360); n.show(); settle(); te.setFocus()
    return n, te


def items(n, te, *texts):
    n._toggle_checklist(); QTest.keyClicks(te, texts[0])
    for t in texts[1:]:
        QTest.keyClick(te, K.Key_Return); QTest.keyClicks(te, t)
    settle()


def caret_to(te, bn):
    b = te.document().findBlockByNumber(bn)
    c = te.textCursor(); c.setPosition(b.position() + b.length() - 1); te.setTextCursor(c)


def key(te, k, mod=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(te, k, mod); settle()


def click_box(te, bn):
    """A real mouse click on row bn's box (mouseRelease → toggle_checkbox)."""
    b = te.document().findBlockByNumber(bn)
    c = QTextCursor(b); r = te.cursorRect(c)
    c.setPosition(b.position() + 1); r2 = te.cursorRect(c)
    pt = QPoint((r.x() + r2.x()) // 2, r.center().y())
    QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt)
    settle()


def rows(te):
    out, b = [], te.document().begin()
    while b.isValid():
        out.append((b.text()[:1] + b.text()[2:], b.blockFormat().indent()))
        b = b.next()
    return out


print("1: ☑ a, Tab on ☐ b → b under a, a no longer done")
n, te = fresh(); items(n, te, "a", "b")
click_box(te, 0)
check("1: setup: a ticked by the click", rows(te) == [("☑a", 0), ("☐b", 0)], rows(te))
caret_to(te, 1); key(te, K.Key_Tab)
check("1: a ☐ over ☐ b", rows(te) == [("☐a", 0), ("☐b", 1)], rows(te))
key(te, K.Key_Z, Qt.KeyboardModifier.ControlModifier)
check("1: one Ctrl+Z → b back on 0 and a ☑ again", rows(te) == [("☑a", 0), ("☐b", 0)], rows(te))

print("2: ☐ a, Tab on ☑ b → a's only sub-item is done, so a is done")
n, te = fresh(); items(n, te, "a", "b")
click_box(te, 1)
caret_to(te, 1); key(te, K.Key_Tab)
check("2: ☑ a over ☑ b", rows(te) == [("☑a", 0), ("☑b", 1)], rows(te))

print("3: Shift+Tab takes the undone sub-item out → the parent is done")
n, te = fresh(); items(n, te, "a", "b", "c")
caret_to(te, 1); key(te, K.Key_Tab)
caret_to(te, 2); key(te, K.Key_Tab)
click_box(te, 1)
check("3: setup: ☐ a over ☑ b, ☐ c", rows(te) == [("☐a", 0), ("☑b", 1), ("☐c", 1)], rows(te))
caret_to(te, 2); key(te, K.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
check("3: a ☑ (only ☑ b left under it), c on 0", rows(te) == [("☑a", 0), ("☑b", 1), ("☐c", 0)], rows(te))

print("4: Tab carries a sub-tree under a ☑ row → that row is no longer done")
n, te = fresh(); items(n, te, "a", "b", "c")
caret_to(te, 2); key(te, K.Key_Tab)              # c under b
click_box(te, 0)
check("4: setup: ☑ a, ☐ b over ☐ c", rows(te) == [("☑a", 0), ("☐b", 0), ("☐c", 1)], rows(te))
caret_to(te, 1); key(te, K.Key_Tab)
check("4: b and c move together, a ☐", rows(te) == [("☐a", 0), ("☐b", 1), ("☐c", 2)], rows(te))

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
