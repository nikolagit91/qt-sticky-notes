"""Guard (K-158, review 2026-12 prolaz 3 češalj 9): the code block's Copy button
never copies lines that are no longer the block.

_copy_region kept the block numbers of the hover; with the pointer resting on
the button, a line typed above the block (or a Ctrl+Z) left them stale — the
click copied the line above with the first code line, and the button sat over
non-code text (p3c9/probe_copy_btn_stale.log). Like a scroll, an edit now hides
the button; the next pointer move over the code brings it back, right.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k158_")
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
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QMouseEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(460, 300); n.show(); app.processEvents(); te.setFocus()

def settle():
    for _ in range(3):
        app.processEvents()

QTest.keyClicks(te, "naslov"); QTest.keyClick(te, Qt.Key.Key_Return)
n._toggle_code_block(); QTest.keyClicks(te, "print(1)")
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, "print(2)"); settle()

def hover_code(line):
    c = QTextCursor(te.document()); c.setPosition(te.document().findBlockByNumber(line).position() + 2)
    p = te.cursorRect(c).center()
    QApplication.sendEvent(te.viewport(), QMouseEvent(
        QEvent.Type.MouseMove, QPointF(p), QPointF(te.viewport().mapToGlobal(p)),
        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    settle()

hover_code(1)
btn = te._copy_btn
check("set-up: hovering the code shows the Copy button", btn is not None and btn.isVisible())
QApplication.clipboard().setText("")
QTest.mouseClick(btn, Qt.MouseButton.LeftButton); settle()
check("set-up: Copy gives the code", QApplication.clipboard().text() == "print(1)\nprint(2)",
      QApplication.clipboard().text())

# a line typed ABOVE the block while the pointer rests on the button
c = te.textCursor(); c.setPosition(len("naslov")); te.setTextCursor(c)
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, "TAJNA"); settle()
check("an edit hides the Copy button (its place and lines went stale)", not btn.isVisible())
QApplication.clipboard().setText("")
btn.click(); settle()                      # a click that still reached it: copies nothing stale
check("… a click on the hidden button copies nothing", QApplication.clipboard().text() == "",
      QApplication.clipboard().text())
hover_code(2)
check("the next pointer move over the code brings it back", btn.isVisible())
QTest.mouseClick(btn, Qt.MouseButton.LeftButton); settle()
check("… and Copy gives the code again, not the line above",
      QApplication.clipboard().text() == "print(1)\nprint(2)", QApplication.clipboard().text())
# Ctrl+Z (the line goes away again): same
QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); settle()
check("Ctrl+Z hides the button too", not btn.isVisible())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
