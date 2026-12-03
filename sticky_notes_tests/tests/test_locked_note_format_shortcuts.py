"""Guard (review 2026-11, K-1): a LOCKED note (🔒) can't be formatted from the
keyboard. Locking only makes the editor read-only, which still allows a mouse
selection — and the Ctrl+B/I/U/S/M shortcuts used to run before any read-only
check, so a double-click + Ctrl+B bolded a locked note and the change was saved.

Goes through real input (QTest double-click + key) — not the methods directly.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QApplication, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QFont
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
note = app.create_new_note()
te = note.text_edit
doc = te.document()
note.show(); QApplication.processEvents()

def fmt_at(p):
    c = QTextCursor(doc); c.setPosition(p); c.setPosition(p + 1, QTextCursor.MoveMode.KeepAnchor)
    f = c.charFormat()
    return (f.fontWeight() >= QFont.Weight.DemiBold, f.fontItalic(), f.fontUnderline(),
            f.fontStrikeOut(), f.background().style() != Qt.BrushStyle.NoBrush)

def select_word_by_mouse():
    r = te.cursorRect(QTextCursor(doc))
    QTest.mouseDClick(te.viewport(), Qt.MouseButton.LeftButton,
                      Qt.KeyboardModifier.NoModifier, QPoint(r.x() + 20, r.center().y()))
    QApplication.processEvents()

def fresh(locked):
    note.toggle_lock(False)
    te.setCurrentCharFormat(QTextCharFormat())
    te.setPlainText("zakljucana biljeska")
    doc.setModified(False)
    note.toggle_lock(locked)
    QApplication.processEvents()
    select_word_by_mouse()

CTRL = Qt.KeyboardModifier.ControlModifier
SHORTCUTS = [("Ctrl+B", Qt.Key.Key_B), ("Ctrl+I", Qt.Key.Key_I), ("Ctrl+U", Qt.Key.Key_U),
             ("Ctrl+S", Qt.Key.Key_S), ("Ctrl+M", Qt.Key.Key_M)]

# Sanity: the user really can select in a locked note (that's what made the hole reachable).
fresh(True)
check("(sanity) a locked note is read-only", te.isReadOnly())
check("(sanity) a mouse double-click selects a word in a locked note",
      te.textCursor().selectedText() == "zakljucana")

for name, k in SHORTCUTS:
    fresh(True)
    before = fmt_at(2)
    QTest.keyClick(te, k, CTRL); QApplication.processEvents()
    check(f"{name} on a LOCKED note's selection changes nothing", fmt_at(2) == before)
    check(f"{name} on a LOCKED note doesn't mark it modified", not doc.isModified())

# The shortcuts still work on an unlocked note.
for name, k in SHORTCUTS:
    fresh(False)
    before = fmt_at(2)
    QTest.keyClick(te, k, CTRL); QApplication.processEvents()
    check(f"{name} on an UNLOCKED note still formats", fmt_at(2) != before)

note.toggle_lock(False)
print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
