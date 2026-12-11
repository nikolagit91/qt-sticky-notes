"""Guard (K-159, review 2026-12 prolaz 3 češalj 9): ☑ over several indented
plain lines applies the K-60/K-49 rule (a new row at most one level under the
checklist row above it) to EVERY row, whatever the lines' length.

toggle_checklist took the rows' positions BEFORE putting "☐ " (2 characters)
into each; the rule's loop used those stale positions, and with short lines
findBlock hit an earlier row: "a".."d" at indent 3 came out 0, 1, 3, 3
(longer lines 0, 1, 2, 3) — p3c9/probe_toggle_checklist_stale_pos.log.
Indented plain lines come from Backspace at a ☐ item's text start.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k159_")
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

def run(lines, indent):
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    c = te.textCursor()
    for i, t in enumerate(lines):
        if i:
            c.insertBlock()
        c.insertText(t)
        bf = c.blockFormat(); bf.setIndent(indent); c.setBlockFormat(bf)
    c.setPosition(0); c.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c); settle()
    n._toggle_checklist(); settle()
    doc = te.document()
    return [doc.findBlockByNumber(i).blockFormat().indent() for i in range(doc.blockCount())]

for lines in (["a", "b", "c", "d"], ["prvi red", "drugi red", "treci red", "cetvrti"],
              ["a", "duzi drugi red", "c", "d", "e", "f"]):
    for indent in (2, 3, 5):
        got = run(lines, indent)
        want = [min(indent, i) for i in range(len(lines))]
        check(f"{len(lines)} lines {lines[0]!r}… at indent {indent}: {want}", got == want, got)
# The same rule through the real key path: ☐ rows, Backspace each (indent +1), ☑ again
te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
n._toggle_checklist(); QTest.keyClicks(te, "a")
for t in ("b", "c"):
    QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, t)
QTest.keyClick(te, Qt.Key.Key_Tab); settle()          # c under b
before = [te.document().findBlockByNumber(i).blockFormat().indent() for i in range(3)]
for bn in range(3):
    b = te.document().findBlockByNumber(bn)
    c = te.textCursor(); c.setPosition(b.position() + 2); te.setTextCursor(c)
    QTest.keyClick(te, Qt.Key.Key_Backspace); settle()
c = te.textCursor(); c.setPosition(0); c.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); n._toggle_checklist(); settle()
after = [te.document().findBlockByNumber(i).blockFormat().indent() for i in range(3)]
check("boxes off by Backspace, ☑ again: each row at most one level under the one above",
      all(after[i] <= (after[i - 1] + 1 if i else 0) for i in range(3)), (before, after))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
