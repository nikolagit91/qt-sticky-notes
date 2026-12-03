"""A selection that ends at the very START of a line doesn't take that line —
for every line action alike: ☑, bullet, "Remove list", { } (review 2026-11
K-47, user decision 2026-11-26 "popravi").

Measured before: Shift+Down from the start of "a" (selection 0 → start of
"b") — { } and the toolbar left "b" out (_selected_blocks), but ☑ and the
bullet took it (findBlock(selectionEnd) / Qt's createList). With "b" a code
line the toolbar said "allowed" and ☑ made "☐ kod" inside the code box,
the bullet a list in it — what K-33/K-37 forbid.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_selend_")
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


def rows(te):
    """[(text, in a bullet list?, code?)] per line."""
    out, b = [], te.document().begin()
    while b.isValid():
        out.append((b.text().replace("\u00a0", " "), b.textList() is not None, te._is_code_block(b)))
        b = b.next()
    return out


def two_lines(n, te, second="b", code=False, first_bullet=False, second_bullet=False):
    QTest.keyClicks(te, "a")
    if first_bullet:
        n._fmt_bullet(DISC)
    key(te, K.Key_Return)
    if first_bullet and not second_bullet:
        key(te, K.Key_Return)                     # empty item → out of the list
    QTest.keyClicks(te, second)
    if code:
        n._toggle_code_block()
    QApplication.processEvents()
    c = te.textCursor(); c.setPosition(0); te.setTextCursor(c)
    key(te, K.Key_Down, Qt.KeyboardModifier.ShiftModifier)   # 0 → start of line 2
    assert te.textCursor().selectionEnd() == te.document().findBlockByNumber(1).position()


print("1: ☑ takes only the first line")
n, te = fresh(); two_lines(n, te)
n._toggle_checklist(); QApplication.processEvents()
check("1: a is a checklist item, b stays plain",
      [r[0] for r in rows(te)] == [CHECK_EMPTY + " a", "b"], rows(te))

print("2: bullet takes only the first line")
n, te = fresh(); two_lines(n, te)
n._fmt_bullet(DISC); QApplication.processEvents()
check("2: a in a list, b plain", [r[:2] for r in rows(te)] == [("a", True), ("b", False)], rows(te))

print("3: code line below: ☑ never reaches it (K-37 hole)")
n, te = fresh(); two_lines(n, te, "kod", code=True)
n._toggle_checklist(); QApplication.processEvents()
check("3: a is a checklist item, kod stays plain code",
      rows(te) == [(CHECK_EMPTY + " a", False, False), ("kod", False, True)], rows(te))

print("4: code line below: bullet never reaches it")
n, te = fresh(); two_lines(n, te, "kod", code=True)
n._fmt_bullet(DISC); QApplication.processEvents()
check("4: a in a list, kod no list item",
      rows(te) == [("a", True, False), ("kod", False, True)], rows(te))

print("5: ☑ on a bullet row only (K-46) — the checklist row below is untouched")
n, te = fresh()
QTest.keyClicks(te, "a"); key(te, K.Key_Return)
n._toggle_checklist(); QTest.keyClicks(te, "b"); QApplication.processEvents()
c = te.textCursor(); c.setPosition(0)
c.setPosition(te.document().findBlockByNumber(1).position(), QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c)
n._fmt_bullet(DISC); QApplication.processEvents()
check("5: a a bullet, ☐ b keeps its box",
      [r[:2] for r in rows(te)] == [("a", True), (CHECK_EMPTY + " b", False)], rows(te))

print("6: Remove list takes only the first line")
n, te = fresh(); two_lines(n, te, first_bullet=True, second_bullet=True)
check("6: setup — both items", [r[1] for r in rows(te)] == [True, True], rows(te))
n._fmt_bullet(None); QApplication.processEvents()
check("6: a out of the list, b still an item",
      [r[:2] for r in rows(te)] == [("a", False), ("b", True)], rows(te))

print("7: { } as before — only the first line")
n, te = fresh(); two_lines(n, te)
n._toggle_code_block(); QApplication.processEvents()
check("7: a code, b plain", [r[2] for r in rows(te)] == [True, False], rows(te))

print("8: a selection INTO line 2 still takes it")
n, te = fresh(); two_lines(n, te)
c = te.textCursor(); c.setPosition(0)
c.setPosition(te.document().findBlockByNumber(1).position() + 1, QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c)
n._toggle_checklist(); QApplication.processEvents()
check("8: both checklist items",
      [r[0] for r in rows(te)] == [CHECK_EMPTY + " a", CHECK_EMPTY + " b"], rows(te))

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
