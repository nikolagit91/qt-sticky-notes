"""An error inside the bullet action never leaves the document in an OPEN
edit block (review 2026-11, third re-comb of passes 1+2: _fmt_bullet caught
every exception and only printed it — after beginEditBlock, so the block
stayed open: no textChanged (no save), every later edit inside the same
Ctrl+Z). The error is still caught: an exception escaping a Qt slot aborts
the app under PyQt6.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_bulerr_")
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
from PyQt6.QtGui import QTextCursor, QTextListFormat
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



n, te = fresh()
QTest.keyClicks(te, "a"); QApplication.processEvents()
def boom(*a, **k):
    raise RuntimeError("simulated")
te.size_markers_to_text = boom          # fails mid-action, inside the edit block
n._fmt_bullet(DISC); QApplication.processEvents()
del te.size_markers_to_text

hits = []
te.textChanged.connect(lambda: hits.append(1))
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
QTest.keyClicks(te, "x"); QApplication.processEvents()
check("typing after the error emits textChanged (edit block closed → saved)", len(hits) >= 1, hits)
check("the text is there", te.toPlainText().endswith("x"), te.toPlainText())

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
