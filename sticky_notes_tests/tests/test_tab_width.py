"""A Tab on a plain line is one list level wide (LIST_INDENT_WIDTH, 22 px), so
a tabbed line lines up with the list markers — everywhere in the note, code
blocks too (review 2026-11 K-50 follow-up, user 2026-11-29 "napravi kako
misliš da treba").

Measured before: Qt's default tab stop, 80 px — "x<Tab>y" jumped from x=13
to x=84 (a list level is 22 px, four spaces 18 px).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_tabw_")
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


from sticky_notes.widgets import LIST_INDENT_WIDTH


def gap_after_tab(te, bn):
    """px from the line's text start to the char after its first tab."""
    b = te.document().findBlockByNumber(bn)
    i = b.text().index("\t")
    def x(p):
        c = QTextCursor(b); c.setPosition(b.position() + p); return te.cursorRect(c).x()
    return x(i + 1) - x(0)


print("1: plain line")
n, te = fresh()
key(te, K.Key_Tab); QTest.keyClicks(te, "y")
check("1: tab is one list level wide", gap_after_tab(te, 0) == LIST_INDENT_WIDTH, gap_after_tab(te, 0))

print("2: a code block line")
n, te = fresh()
QTest.keyClicks(te, "kod"); n._toggle_code_block()
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.StartOfBlock); te.setTextCursor(c)
key(te, K.Key_Tab); QApplication.processEvents()
check("2: tab is one list level wide in code too", gap_after_tab(te, 0) == LIST_INDENT_WIDTH,
      gap_after_tab(te, 0))

print("3: after save + reload (setHtml)")
n, te = fresh()
key(te, K.Key_Tab); QTest.keyClicks(te, "y")
saved = te.toHtml()
n, te = fresh(); te.setHtml(saved); QApplication.processEvents()
check("3: still one list level", gap_after_tab(te, 0) == LIST_INDENT_WIDTH, gap_after_tab(te, 0))

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
