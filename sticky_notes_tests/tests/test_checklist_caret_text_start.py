"""The caret never stands on a checklist row's "☐ " — like a bullet marker,
which is not text at all (user request 2026-11-23). The leftmost caret place
on a checklist row is where its text starts; Left from there goes to the end
of the line above, Home goes to the text start, and a click / Up / Down that
would land on the box lands at the text start instead. Selections may still
cover the box (copying whole rows keeps it).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_caret_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + detail if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
K = Qt.Key; M = Qt.KeyboardModifier


def key(te, k, m=M.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents()


def caret(te):
    c = te.textCursor(); return (c.blockNumber(), c.positionInBlock())


def place(te, bn, col):
    b = te.document().findBlockByNumber(bn)
    c = QTextCursor(b); c.setPosition(b.position() + col); te.setTextCursor(c)
    QApplication.processEvents()


def note():
    """naslov / ☐ kruh / ☐ mlijeko / obican"""
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    QTest.keyClicks(te, "naslov"); key(te, K.Key_Return)
    QTest.keyClicks(te, "kruh"); te.toggle_checklist()
    key(te, K.Key_Return); QTest.keyClicks(te, "mlijeko")
    key(te, K.Key_Return); key(te, K.Key_Return); QTest.keyClicks(te, "obican")
    return n, te


n, te = note()
check("setup", [te.document().findBlockByNumber(i).text().replace("\u00a0", " ") for i in range(4)]
      == ["naslov", CHECK_EMPTY + " kruh", CHECK_EMPTY + " mlijeko", "obican"])

place(te, 1, 0)
check("caret put in front of the box lands at the text start", caret(te) == (1, 2), str(caret(te)))
place(te, 1, 1)
check("caret put between box and space lands at the text start", caret(te) == (1, 2), str(caret(te)))

place(te, 2, 2); key(te, K.Key_Left)
check("Left at the text start → end of the line above", caret(te) == (1, 6), str(caret(te)))
place(te, 1, 2); key(te, K.Key_Left)
check("Left at the text start of the first item → end of the plain line above",
      caret(te) == (0, 6), str(caret(te)))
place(te, 1, 2); key(te, K.Key_Left, M.ControlModifier)
check("Ctrl+Left at the text start leaves the row too (no getting stuck)",
      caret(te)[0] == 0, str(caret(te)))

place(te, 2, 5); key(te, K.Key_Home)
check("Home → the text start, not the box", caret(te) == (2, 2), str(caret(te)))
place(te, 2, 2); key(te, K.Key_Home)
check("Home at the text start stays there", caret(te) == (2, 2), str(caret(te)))
place(te, 2, 5); key(te, K.Key_Home, M.ShiftModifier)
c = te.textCursor()
check("Shift+Home selects back to the text start only",
      c.selectedText() == "mli", repr(c.selectedText()))

place(te, 3, 0); key(te, K.Key_Up)
check("Up from column 0 of the line below → the item's text start", caret(te) == (2, 2), str(caret(te)))
place(te, 0, 0); key(te, K.Key_Down)
check("Down from column 0 of the line above → the item's text start", caret(te) == (1, 2), str(caret(te)))

# a click in the margin left of the box: caret at the text start, box not toggled
b = te.document().findBlockByNumber(1)
r = te.cursorRect(QTextCursor(b))
QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, M.NoModifier, QPoint(2, r.center().y()))
QApplication.processEvents()
check("click left of the box → caret at the text start", caret(te) == (1, 2), str(caret(te)))
check("...and the box is not toggled", te.document().findBlockByNumber(1).text().replace("\u00a0", " ")[0] == CHECK_EMPTY)

# a selection may still cover the box
place(te, 2, 2); key(te, K.Key_Up, M.ShiftModifier)
check("Shift+Up from the text start still selects (not forced)", te.textCursor().hasSelection())

# first line of the note is an item: Left at its text start has nowhere to go
n2 = app.create_new_note(); te2 = n2.text_edit; n2.show(); QApplication.processEvents(); te2.setFocus()
QTest.keyClicks(te2, "prvi"); te2.toggle_checklist(); place(te2, 0, 2); key(te2, K.Key_Left)
check("Left at the text start of the note's first item stays put", caret(te2) == (0, 2), str(caret(te2)))

# Delete pulls the row below up onto an empty line (user report 2026-11-23):
# the caret didn't move, so nothing put it off the box — it sat left of it.
# Like a bullet, where it lands at the start of the pulled-up word.
n3 = app.create_new_note(); te3 = n3.text_edit; n3.show(); QApplication.processEvents(); te3.setFocus()
QTest.keyClicks(te3, "jedan"); te3.toggle_checklist()
key(te3, K.Key_Return); QTest.keyClicks(te3, "dva"); key(te3, K.Key_Return); QTest.keyClicks(te3, "tri")
place(te3, 1, 2)
for _ in range(4):                       # "dva" gone, then the box
    key(te3, K.Key_Delete)
check("setup: the middle line is empty and plain", te3.document().findBlockByNumber(1).text().replace("\u00a0", " ") == "")
key(te3, K.Key_Delete)                   # pulls "☐ tri" up
check("Delete pulled the next item up", te3.document().findBlockByNumber(1).text().replace("\u00a0", " ") == CHECK_EMPTY + " tri")
check("...and the caret is at its text start, not left of the box", caret(te3) == (1, 2), str(caret(te3)))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
