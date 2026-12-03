"""Guard: a LOCKED note (🔒) can't be changed from the keyboard.

Bug (review 2026-11 K-16): locking = setReadOnly(True), but a click still places
the caret and keys still reach NoteTextEdit.keyPressEvent. Qt's own typing
respects read-only; OUR branches didn't: Enter in a plain line (insertBlock),
Enter / Ctrl+Enter in a code block, Enter on an empty bullet, Backspace at a
bullet's start (K-12) — e.g. "obican red" → click + Enter → "obi / can red",
and it was SAVED. Copy and caret movement must keep working.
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
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app._code_blocks = True
K, M = Qt.Key, Qt.KeyboardModifier

def bullets(n, te):
    n._fmt_bullet(QTextListFormat.Style.ListDisc); QTest.keyClicks(te, "jedan")
    QTest.keyClick(te, K.Key_Return); QTest.keyClicks(te, "dva")
def empty_item(n, te):
    n._fmt_bullet(QTextListFormat.Style.ListDisc); QTest.keyClicks(te, "jedan")
    QTest.keyClick(te, K.Key_Return)
def plain(n, te):
    QTest.keyClicks(te, "obican red")
def code(n, te):
    QTest.keyClicks(te, "x = 1"); te.toggle_code_block()

def locked(build, pos_fn):
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    build(n, te); QApplication.processEvents()
    n.toggle_lock(True); QApplication.processEvents()
    c = te.textCursor(); c.setPosition(pos_fn(te)); te.setTextCursor(c)   # = a click there
    return n, te

cases = [
    ("Enter in a plain line",            plain,      lambda te: 3, K.Key_Return, M.NoModifier),
    ("Enter in a code line",             code,       lambda te: 3, K.Key_Return, M.NoModifier),
    ("Ctrl+Enter in a code line",        code,       lambda te: 3, K.Key_Return, M.ControlModifier),
    ("Enter on an empty bullet",         empty_item, lambda te: te.document().characterCount() - 1, K.Key_Return, M.NoModifier),
    ("Enter at a bullet's end",          bullets,    lambda te: te.document().characterCount() - 1, K.Key_Return, M.NoModifier),
    ("Backspace at a bullet's start",    bullets,    lambda te: te.document().findBlockByNumber(1).position(), K.Key_Backspace, M.NoModifier),
    ("Backspace in a plain line",        plain,      lambda te: 3, K.Key_Backspace, M.NoModifier),
    ("Delete in a plain line",           plain,      lambda te: 3, K.Key_Delete, M.NoModifier),
    ("typing a letter",                  plain,      lambda te: 3, K.Key_Z, M.NoModifier),
]
for name, build, pos_fn, key, mods in cases:
    n, te = locked(build, pos_fn)
    html, steps = te.toHtml(), te.document().availableUndoSteps()
    QTest.keyClick(te, key, mods); QApplication.processEvents()
    check(f"locked note: {name} changes nothing", te.toHtml() == html)
    check(f"…and adds no undo step", te.document().availableUndoSteps() == steps)

# Reading a locked note still works: a mouse-made selection copies with Ctrl+C.
# (Read-only Qt allows MOUSE selection only — no keyboard caret; unchanged.)
n, te = locked(plain, lambda te: 0)
c = te.textCursor(); c.setPosition(2); c.setPosition(10, QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c)
QApplication.clipboard().clear()
QTest.keyClick(te, K.Key_C, M.ControlModifier)
check("locked note: Ctrl+C copies the selection", QApplication.clipboard().text() == "ican red")

# Unlocked again: Enter edits as before.
n, te = locked(plain, lambda te: 3)
n.toggle_lock(False); QApplication.processEvents()
QTest.keyClick(te, K.Key_Return); QApplication.processEvents()
check("unlocked again: Enter splits the line", te.toPlainText() == "obi\ncan red")

print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
