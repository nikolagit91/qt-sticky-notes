"""Guard (review 2026-11 K-87): a checklist item's hanging indent follows its
box when the item's FIRST letter changes.

Before: the box is DRAWN from the item's first letter (the highlighter, live),
but the hanging indent (O-6) was measured only in the margin sweep — Enter,
indent, resize, reload. Deleting / cutting a big first letter, typing in front
of it, Ctrl+Backspace, or "More fonts…" with a size (its sweep runs before the
size is merged) shrank or grew the box at once while the indent stayed: the
item's further lines stood far right of its text (40 pt → 13 pt: 37 px), until
the next Enter or reload.
Now: after an edit the changed rows' indent is re-measured, in the SAME undo
step (one Ctrl+Z takes back the letter and the indent together).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_hang87_")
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

from PyQt6.QtWidgets import QMessageBox, QApplication, QFontDialog
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QFont
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_LEFT_MARGIN

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
M = Qt.KeyboardModifier


def settle():
    for _ in range(4):
        QApplication.processEvents()


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.resize(300, 300); n.show(); settle(); te.setFocus(); settle()
    return n, te


def sel(te, a, z):
    c = te.textCursor(); c.setPosition(a)
    c.setPosition(z, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c)


def caret(te, p):
    c = te.textCursor(); c.setPosition(p); te.setTextCursor(c)


def stale(te, bn=0):
    """How far the stored indent is from the box as drawn (0 = right)."""
    b = te.document().findBlockByNumber(bn)
    hang = te._box_hang(b)
    bf = b.blockFormat()
    return max(abs(bf.leftMargin() - (CHECK_LEFT_MARGIN + hang)),
               abs(bf.textIndent() + hang))


def big_first(n, te, upto=3):
    """'☐ Ab long item' with its first letter(s) at 40 pt."""
    QTest.keyClicks(te, "Ab long item"); n._toggle_checklist(); settle()
    sel(te, 2, upto); n._apply_font_size(40, te.textCursor()); settle()
    return stale(te)


print("first letter changed by an edit — the indent follows")
for how in ("Delete", "Backspace", "Ctrl+X", "type in front", "Ctrl+Backspace"):
    n, te = fresh()
    s0 = big_first(n, te, upto=4 if how == "Ctrl+Backspace" else 3)
    margin0 = te.document().begin().blockFormat().leftMargin()
    if how == "Delete":
        caret(te, 2); QTest.keyClick(te, K.Key_Delete)
    elif how == "Backspace":
        caret(te, 3); QTest.keyClick(te, K.Key_Backspace)
    elif how == "Ctrl+X":
        sel(te, 2, 3); QTest.keyClick(te, K.Key_X, M.ControlModifier)
    elif how == "type in front":
        caret(te, 2); QTest.keyClicks(te, "x")
    else:
        caret(te, 4); QTest.keyClick(te, K.Key_Backspace, M.ControlModifier)
    settle()
    margin1 = te.document().begin().blockFormat().leftMargin()
    check(f"{how}: indent right before", s0 < 0.5, s0)
    check(f"{how}: box changed size", abs(margin1 - margin0) > 5 or stale(te) > 5,
          (margin0, margin1))
    check(f"{how}: indent follows the box", stale(te) < 0.5, round(stale(te), 2))

print("one Ctrl+Z takes back the letter AND the indent")
n, te = fresh()
big_first(n, te)
text0 = te.document().begin().text()
margin0 = te.document().begin().blockFormat().leftMargin()
caret(te, 2); QTest.keyClick(te, K.Key_Delete); settle()
QTest.keyClick(te, K.Key_Z, M.ControlModifier); settle()
check("text back", te.document().begin().text() == text0, te.document().begin().text())
check("margin back", abs(te.document().begin().blockFormat().leftMargin() - margin0) < 0.5,
      (te.document().begin().blockFormat().leftMargin(), margin0))
check("indent right after Ctrl+Z", stale(te) < 0.5, round(stale(te), 2))
QTest.keyClick(te, K.Key_Y, M.ControlModifier); settle()
check("Ctrl+Y: indent right again", stale(te) < 0.5, round(stale(te), 2))

print("one Ctrl+Z after typing / IME / pasting in front of the big letter")
from PyQt6.QtGui import QInputMethodEvent
for how in ("type", "IME", "paste"):
    n, te = fresh()
    big_first(n, te)
    d = te.document()
    text0 = d.begin().text(); margin0 = d.begin().blockFormat().leftMargin()
    caret(te, 2)
    if how == "type":
        QTest.keyClicks(te, "2")
    elif how == "IME":
        ev = QInputMethodEvent(); ev.setCommitString("č"); te.inputMethodEvent(ev)
    else:
        QApplication.clipboard().setText("kupi ")
        QTest.keyClick(te, K.Key_V, M.ControlModifier | M.ShiftModifier)
    settle()
    check(f"{how}: indent follows", stale(te) < 0.5, round(stale(te), 2))
    QTest.keyClick(te, K.Key_Z, M.ControlModifier); settle()
    check(f"{how}: one Ctrl+Z → text back", d.begin().text() == text0, d.begin().text())
    check(f"{how}: one Ctrl+Z → margin back",
          abs(d.begin().blockFormat().leftMargin() - margin0) < 0.5,
          (d.begin().blockFormat().leftMargin(), margin0))
    check(f"{how}: caret stays in the row", te.textCursor().position() >= 2,
          te.textCursor().position())

print("typing in the middle of a row writes no margin (no extra undo step)")
n, te = fresh()
QTest.keyClicks(te, "milk"); n._toggle_checklist(); settle()
QTest.keyClicks(te, " and bread"); settle()
QTest.keyClick(te, K.Key_Z, M.ControlModifier); settle()
check("one Ctrl+Z takes the typing", te.document().begin().text().endswith("milk"),
      te.document().begin().text())

print("More fonts… with a size over a checklist item")
n, te = fresh()
QTest.keyClicks(te, "Ab long item"); n._toggle_checklist(); settle()
sel(te, 2, 14)
_orig = QFontDialog.getFont
QFontDialog.getFont = staticmethod(lambda *a, **k: (QFont("DejaVu Sans", 40), True))
try:
    n._open_full_font_picker(); settle()
finally:
    QFontDialog.getFont = _orig
check("More fonts 40 pt: indent follows the box", stale(te) < 0.5, round(stale(te), 2))

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
