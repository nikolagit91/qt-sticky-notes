"""Every way to set a size allows the same range, 8–96 pt — the "More
fonts…" dialog too (review 2026-11 K-52, user 2026-11-26 "popravi").

Measured before: the dialog cut the size to 72 while the size popup and
▲▼ go to 96 — an 80 pt pick came out 72.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_fontmax_")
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
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat, QFont
from PyQt6.QtWidgets import QFontDialog
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
DISC = QTextListFormat.Style.ListDisc


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def key(te, k, mod=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(te, k, mod); QApplication.processEvents()



picked = {"font": None}
QFontDialog.getFont = staticmethod(lambda *a, **k: (picked["font"], True))

print("1: 80 pt from the dialog on a selection")
n, te = fresh()
QTest.keyClicks(te, "abc"); te.selectAll()
picked["font"] = QFont("DejaVu Sans", 80)
n._open_full_font_picker(); QApplication.processEvents()
c = QTextCursor(te.document()); c.setPosition(2)
check("1: text is 80 pt", c.charFormat().fontPointSize() == 80, c.charFormat().fontPointSize())
check("1: the box says 80", n.font_size_label.text() == "80", n.font_size_label.text())

print("2: 80 pt from the dialog with a caret only (typing size)")
n, te = fresh()
QTest.keyClicks(te, "a")
n._open_full_font_picker(); QApplication.processEvents()
QTest.keyClicks(te, "b")
c = QTextCursor(te.document()); c.setPosition(2)
check("2: typed b is 80 pt", c.charFormat().fontPointSize() == 80, c.charFormat().fontPointSize())

print("3: 120 pt is cut to 96, like the popup and ▲▼")
n, te = fresh()
QTest.keyClicks(te, "abc"); te.selectAll()
picked["font"] = QFont("DejaVu Sans", 120)
n._open_full_font_picker(); QApplication.processEvents()
c = QTextCursor(te.document()); c.setPosition(2)
check("3: text is 96 pt", c.charFormat().fontPointSize() == 96, c.charFormat().fontPointSize())

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
