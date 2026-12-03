"""Backspace at a checklist row's text start behaves like Backspace at the start
of a bullet item (user requests 2026-11-23), measured on the bullet:
  1st Backspace — the box goes, the text STAYS where it was (indent +1, as Qt
                  leaves a removed bullet item at indent 1);
  2nd           — the text moves to the note's edge (indent −1, Qt's own rule);
  3rd           — the line joins the one above.
The caret can't stand left of the text any more (test_checklist_caret_text_
start.py), so "Backspace in front of the box" no longer exists. Until
2026-11-23 the box was protected while the row had text (12787c0, against
Backspace eating "☐ " one char at a time). A CHECKED row still goes whole.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_bsbox_")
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
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
K = Qt.Key
RED = "#e53935"


def fresh():
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def place(te, bn, col):
    b = te.document().findBlockByNumber(bn)
    c = QTextCursor(b); c.setPosition(b.position() + col); te.setTextCursor(c)


def key(te, k, m=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents()


def block(te, bn):
    return te.document().findBlockByNumber(bn)


def indent(te, bn):
    return QTextCursor(block(te, bn)).blockFormat().indent()


def items(n, te, *texts):
    """'naslov' line, then checklist items with these texts."""
    QTest.keyClicks(te, "naslov"); key(te, K.Key_Return)
    for i, t in enumerate(texts):
        if i == 0:
            QTest.keyClicks(te, t); te.toggle_checklist()
        else:
            key(te, K.Key_Return); QTest.keyClicks(te, t)


def bs(te):
    key(te, K.Key_Backspace)


# ── the two-step exit, then the join ─────────────────────────────────────────
n, te = fresh()
items(n, te, "kruh")
place(te, 1, 2); bs(te)
check("1st Backspace: the box goes, the text stays", block(te, 1).text().replace("\u00a0", " ") == "kruh",
      repr(block(te, 1).text().replace("\u00a0", " ")))
check("1st Backspace: the line keeps its place (indent 1, like a bullet)", indent(te, 1) == 1,
      str(indent(te, 1)))
check("1st Backspace: caret at the start of the text",
      te.textCursor().position() == block(te, 1).position())
bs(te)
check("2nd Backspace: the text moves to the edge", block(te, 1).text().replace("\u00a0", " ") == "kruh" and indent(te, 1) == 0)
bs(te)
check("3rd Backspace: the line joins the one above", block(te, 0).text().replace("\u00a0", " ") == "naslovkruh")
n.hide()

# ── one Ctrl+Z after the 1st Backspace brings the box back ────────────────────
n, te = fresh()
items(n, te, "kruh")
place(te, 1, 2); html = te.toHtml(); bs(te)
key(te, K.Key_Z, Qt.KeyboardModifier.ControlModifier)
check("Ctrl+Z: the item is back as it was", te.toHtml() == html)
check("Ctrl+Z: caret back at the text start", te.textCursor().position() == block(te, 1).position() + 2)
n.hide()

# ── an empty item: the same two steps ────────────────────────────────────────
n, te = fresh()
items(n, te, "a"); key(te, K.Key_Return)
bs(te)
check("empty item, 1st Backspace: the box goes, the line stays indented",
      block(te, 2).text().replace("\u00a0", " ") == "" and indent(te, 2) == 1)
bs(te)
check("empty item, 2nd Backspace: the line is at the edge", block(te, 2).text().replace("\u00a0", " ") == "" and indent(te, 2) == 0)
n.hide()

# ── the text keeps its own colour ─────────────────────────────────────────────
n, te = fresh()
QTest.keyClicks(te, "naslov"); key(te, K.Key_Return)
n._apply_text_color(RED); te.toggle_checklist(); QTest.keyClicks(te, "crveno")
place(te, 1, 2); bs(te)
c = QTextCursor(block(te, 1)); c.setPosition(block(te, 1).position() + 2)
c.setPosition(block(te, 1).position() + 3, QTextCursor.MoveMode.KeepAnchor)
check("the text keeps its colour", c.charFormat().foreground().color().name() == RED)
n.hide()

# ── a nested item keeps its place too, then steps out level by level ─────────
n, te = fresh()
items(n, te, "roditelj", "dijete")
key(te, K.Key_Tab)                                   # "dijete" under "roditelj"
check("setup: the child is indented", indent(te, 2) == 1)
place(te, 2, 2); bs(te)
check("nested item, 1st Backspace: plain text, still in its place (indent 2)",
      block(te, 2).text().replace("\u00a0", " ") == "dijete" and indent(te, 2) == 2, str(indent(te, 2)))
bs(te); bs(te)
check("nested item: two more Backspaces → the edge", indent(te, 2) == 0)
n.hide()

# ── a parent: its children move up a level, all in one Ctrl+Z ───────────────
n, te = fresh()
items(n, te, "roditelj", "dijete")
key(te, K.Key_Tab)
html = te.toHtml()
place(te, 1, 2); bs(te); QApplication.processEvents()
check("parent: its line is plain text", block(te, 1).text().replace("\u00a0", " ") == "roditelj")
check("parent: the child is still an item, moved to the top level",
      block(te, 2).text().replace("\u00a0", " ") == CHECK_EMPTY + " dijete" and indent(te, 2) == 0)
key(te, K.Key_Z, Qt.KeyboardModifier.ControlModifier)
check("parent: one Ctrl+Z brings the box and the nesting back", te.toHtml() == html)
n.hide()

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
