"""Checklist rows pasted into a bullet item stay checklist rows, on lines of
their own — a line is one kind of list, never both (review 2026-11 K-46,
user decision 2026-11-25 option A; the paste half).

Measured before: the paste put every pasted line back into the host's
bullet list (so a pasted link doesn't knock its line out of the list) —
the checklist rows became "• ☐ x"; and Qt merges the paste's first line
into the host line: "b☐ x", a box in the middle of a bullet item. Same
shape as code pasted into a list item (K-38 A): the item keeps its text,
an empty item gives way, the pasted rows go below, outside the list.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_chkpst_")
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
from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
DISC = QTextListFormat.Style.ListDisc
X, Y = CHECK_EMPTY + " x", CHECK_EMPTY + " y"


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def key(te, k):
    QTest.keyClick(te, k); QApplication.processEvents()


def rows(te):
    out, b = [], te.document().begin()
    while b.isValid():
        out.append((b.text().replace("\u00a0", " "), b.textList() is not None)); b = b.next()
    return out


def copied_checklist():
    """☐ x / ☐ y copied out of a note, as Ctrl+C makes it."""
    n, te = fresh()
    n._toggle_checklist(); QTest.keyClicks(te, "x"); key(te, K.Key_Return); QTest.keyClicks(te, "y")
    te.selectAll()
    src = te.createMimeDataFromSelection()
    md = QMimeData()
    for f in src.formats():
        md.setData(f, src.data(f))
    return md


def bullet_note(*items):
    """A bullet list a / <items…>, caret at the end of the last item."""
    n, te = fresh()
    QTest.keyClicks(te, "a"); n._fmt_bullet(DISC)
    for t in items:
        key(te, K.Key_Return); QTest.keyClicks(te, t)
    return n, te


def no_hybrid(te, tag):
    bad = [t for t, in_list in rows(te) if in_list and te._is_check_line(t)]
    check(f"{tag}: no row is both bullet and checklist", not bad, rows(te))
    mid = [t for t, _ in rows(te) if CHECK_EMPTY in t[1:]]
    check(f"{tag}: no box in the middle of a line", not mid, rows(te))


md = copied_checklist()

print("1: pasted into an EMPTY bullet item")
n, te = bullet_note("")
te.insertFromMimeData(md); QApplication.processEvents()
no_hybrid(te, "1")
check("1: a stays a bullet, the empty item gives way to x, y",
      rows(te) == [("a", True), (X, False), (Y, False)], rows(te))
te.document().undo(); QApplication.processEvents()
check("1: one Ctrl+Z → as before", rows(te) == [("a", True), ("", True)], rows(te))

print("2: pasted at the END of a bullet item with text")
n, te = bullet_note("b")
te.insertFromMimeData(md); QApplication.processEvents()
no_hybrid(te, "2")
check("2: b stays a bullet, x, y below",
      rows(te) == [("a", True), ("b", True), (X, False), (Y, False)], rows(te))

print("2b: pasted in the MIDDLE of a bullet item")
n, te = bullet_note("bc")
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.Left); te.setTextCursor(c)
te.insertFromMimeData(md); QApplication.processEvents()
no_hybrid(te, "2b")
check("2b: b above, x, y, then c an item again",
      rows(te) == [("a", True), ("b", True), (X, False), (Y, False), ("c", True)], rows(te))

print("3: plain text / a link pasted into a bullet item still stays in the list")
n, te = bullet_note("b")
m = QMimeData(); m.setHtml('<a href="https://example.com">link</a>')
te.insertFromMimeData(m); QApplication.processEvents()
check("3: link joins the item", rows(te) == [("a", True), ("blink", True)], rows(te))

print("4: checklist pasted on a plain line is unchanged (not this fix)")
n, te = fresh()
te.insertFromMimeData(md); QApplication.processEvents()
check("4: x, y as checklist rows", rows(te) == [(X, False), (Y, False)], rows(te))

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
