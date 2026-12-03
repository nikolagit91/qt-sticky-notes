"""Guard (review 2026-11 K-44): a MOUSE selection that ends on the next
checklist row's box never leaves that box half-taken. What is highlighted is
what goes:
- released over the box's LEFT half (or left of it): the box isn't highlighted
  → the selection ends at the end of the line above; the line break and the
  row stay. Typing X used to give "☐ X☐ mlijeko" — the rows merged, a box sat
  mid-line and X took the box's (clickable) format.
- released over its RIGHT half: the box is highlighted → the selection takes
  the box and its space, so typing joins the rows cleanly ("☐ Xmlijeko").
A selection that STARTS on a box is left alone (whole rows still copy with
their box). The keyboard side is K-27 (test_checklist_keyboard_selection.py).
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}" + (f"   {detail}" if detail and not cond else ""))
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QTextCursor, QTextCharFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY, CHECK_DONE, CHECK_HREF

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
note = app.create_new_note()
te = note.text_edit
doc = te.document()
note.resize(320, 240); note.show(); te.setFocus()
E, D = CHECK_EMPTY, CHECK_DONE
L = Qt.MouseButton.LeftButton
NM = Qt.KeyboardModifier.NoModifier

def lines():
    return [doc.findBlockByNumber(i).text().replace("\u00a0", " ") for i in range(doc.blockCount())]

def setup(tick=()):
    c = te.textCursor(); c.setPosition(0); te.setTextCursor(c)   # no selection left over
    te.setCurrentCharFormat(QTextCharFormat())    # setPlainText takes the typing format
    te.setPlainText("prvi\nmlijeko\ntreci")
    for bn in range(3):
        c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position())
        te.setTextCursor(c); te.toggle_checklist()
    for bn in tick:
        te.toggle_checkbox(doc.findBlockByNumber(bn).position())
    QApplication.processEvents()

def pos(bn, off):
    return doc.findBlockByNumber(bn).position() + off

def rect(p):
    c = QTextCursor(doc); c.setPosition(p); return te.cursorRect(c)

def drag(a, b):
    """A real left-button drag on the viewport; 1 s apart so no double click."""
    vp = te.viewport()
    QTest.mousePress(vp, L, NM, a, 1000)
    QTest.mouseMove(vp, b)
    QTest.mouseRelease(vp, L, NM, b)
    QApplication.processEvents()

def sel():
    c = te.textCursor(); return (c.selectionStart(), c.selectionEnd())

def box_left_half(bn):
    r0, r1 = rect(pos(bn, 0)), rect(pos(bn, 1))
    return QPoint(r0.x() + max(1, (r1.x() - r0.x()) // 4), r0.center().y())

def box_right_half(bn):
    r0, r1 = rect(pos(bn, 0)), rect(pos(bn, 1))
    return QPoint(r1.x() - max(1, (r1.x() - r0.x()) // 4), r0.center().y())

def margin(bn):
    return QPoint(2, rect(pos(bn, 0)).center().y())

def at_text(bn, off=0):
    r = rect(pos(bn, 2 + off)); return QPoint(r.x() + 1, r.center().y())

def frag_formats(bn):
    b = doc.findBlockByNumber(bn); it = b.begin(); out = []
    while not it.atEnd():
        f = it.fragment(); it += 1
        out.append((f.text().replace("\u00a0", " "), f.charFormat().anchorHref()))
    return out

def typed_not_box(bn, ch="X"):
    return all(h != CHECK_HREF for t, h in frag_formats(bn) if ch in t)

# ── released left of the box / over its left half: the row stays ────────────
for where, end_pt in (("left of the box", margin), ("over the box's left half", box_left_half)):
    setup(); drag(at_text(0), end_pt(1))
    check(f"drag to {where}: selection ends at the end of the line above",
          sel() == (pos(0, 2), pos(0, 6)), sel())
    QTest.keyClicks(te, "X")
    check(f"drag to {where} + X: the row below stays a row",
          lines() == [f"{E} X", f"{E} mlijeko", f"{E} treci"], lines())
    check(f"drag to {where} + X: X is text, not the box", typed_not_box(0))
    te.undo()
    check(f"drag to {where} + X: one Ctrl+Z restores", lines() == [f"{E} prvi", f"{E} mlijeko", f"{E} treci"], lines())
setup(); drag(at_text(0), margin(1)); QTest.keyClick(te, Qt.Key.Key_Delete)
check("drag to left of the box + Delete: the row below stays",
      lines() == [f"{E} ", f"{E} mlijeko", f"{E} treci"], lines())
setup(); drag(at_text(0), margin(1)); QTest.keyClick(te, Qt.Key.Key_Backspace)
check("drag to left of the box + Backspace: the row below stays",
      lines() == [f"{E} ", f"{E} mlijeko", f"{E} treci"], lines())
QApplication.clipboard().setText("Z")
setup(); drag(at_text(0), margin(1)); QTest.keyClick(te, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
check("drag to left of the box + Ctrl+V: the row below stays",
      lines() == [f"{E} Z", f"{E} mlijeko", f"{E} treci"], lines())
# a checked row below: typing used to do nothing at all (the selection touched it)
setup(tick=(1,)); drag(at_text(0), margin(1)); QTest.keyClicks(te, "X")
check("checked row below, drag to left of its box + X: X replaces the text, the row stays",
      lines() == [f"{E} X", f"{D} mlijeko", f"{E} treci"], lines())

# ── released over the box's right half: the box is taken, the rows join ──────
setup(); drag(at_text(0), box_right_half(1))
check("drag over the box's right half: selection takes the box and its space",
      sel() == (pos(0, 2), pos(1, 2)), sel())
QTest.keyClicks(te, "X")
check("drag over the box's right half + X: rows join cleanly, no box mid-line",
      lines() == [f"{E} Xmlijeko", f"{E} treci"], lines())
check("drag over the box's right half + X: X is text, not the box", typed_not_box(0))

# ── unchanged: a selection that STARTS on a box (whole rows with the box) ─────
setup(); drag(at_text(1, 7), margin(0))     # end of "mlijeko" up to left of row 0's box
check("upward drag to left of a box: still starts at the row (box included)",
      sel() == (pos(0, 0), pos(1, 9)), sel())
setup(); drag(at_text(0), at_text(1, 3))
check("an ordinary drag into a row's text: untouched", sel() == (pos(0, 2), pos(1, 5)), sel())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
