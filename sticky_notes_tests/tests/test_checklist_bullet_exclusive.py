"""A line is a bullet item OR a checklist item, never both: ☑ on a bullet row
turns it into a checklist item, a bullet style on a checklist row turns it
into a bullet item (user decision 2026-11-25, option A — convert, as most
editors do; lists next to each other on separate lines stay allowed).

Review 2026-11 K-46 (user report 2026-11-25): both buttons stacked on one
line — "• ☐ kruh". The bullet is Qt's list (marker drawn from the block),
the box is our own character with our own margin sweep; on a row that was
both, the sweep gave the box's 10 px and Qt drew the disc in it: the row
jumped right of its neighbours ("• a" / "• ☐ b"), and Enter, Backspace,
Tab, paste and export each had a path for one kind, none for both.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_chkbul_")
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
from sticky_notes.widgets import CHECK_EMPTY, CHECK_DONE

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
DISC = QTextListFormat.Style.ListDisc
DECIMAL = QTextListFormat.Style.ListDecimal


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
    """[(text, in a bullet list?, list indent or block indent)] per line."""
    out, b = [], te.document().begin()
    while b.isValid():
        lst = b.textList()
        out.append((b.text().replace("\u00a0", " "), lst is not None,
                    lst.format().indent() if lst else b.blockFormat().indent()))
        b = b.next()
    return out


def no_hybrid(te, tag):
    bad = [t for t, in_list, _ in rows(te) if in_list and te._is_check_line(t)]
    check(f"{tag}: no row is both bullet and checklist", not bad, rows(te))


def text_x(te, bn):
    """x of the item's first text character (after the box, if any)."""
    b = te.document().findBlockByNumber(bn)
    i = 2 if te._is_check_line(b.text().replace("\u00a0", " ")) else 0
    c = QTextCursor(b); c.setPosition(b.position() + i)
    return te.cursorRect(c).x()


def undo_once(te):
    te.document().undo(); QApplication.processEvents()


print("1: bullet, then ☑ on the same line")
n, te = fresh()
QTest.keyClicks(te, "kruh"); n._fmt_bullet(DISC); QApplication.processEvents()
before = rows(te)
n._toggle_checklist(); QApplication.processEvents()
no_hybrid(te, "1")
check("1: row is a checklist item", rows(te)[0][0] == CHECK_EMPTY + " kruh", rows(te))
undo_once(te)
check("1: one Ctrl+Z → the bullet again", rows(te) == before, rows(te))

print("2: ☑, then a bullet on the same line")
n, te = fresh()
n._toggle_checklist(); QTest.keyClicks(te, "kruh"); QApplication.processEvents()
before = rows(te)
n._fmt_bullet(DISC); QApplication.processEvents()
no_hybrid(te, "2")
check("2: row is a bullet item 'kruh'", rows(te)[0][:2] == ("kruh", True), rows(te))
undo_once(te)
check("2: one Ctrl+Z → the checklist item again", rows(te) == before, rows(te))

print("3: bullets a, b → ☑ on b, Enter, c")
n, te = fresh()
QTest.keyClicks(te, "a"); n._fmt_bullet(DISC); key(te, K.Key_Return); QTest.keyClicks(te, "b")
n._toggle_checklist(); key(te, K.Key_Return); QTest.keyClicks(te, "c"); QApplication.processEvents()
no_hybrid(te, "3")
r = rows(te)
check("3: a stays a bullet", r[0][:2] == ("a", True), r)
check("3: b and c are checklist items", [x[0] for x in r[1:]] ==
      [CHECK_EMPTY + " b", CHECK_EMPTY + " c"], r)
check("3: b's text lines up with c's", text_x(te, 1) == text_x(te, 2),
      (text_x(te, 1), text_x(te, 2)))

print("4: checklist a, Enter, bullet on the empty item, b, Enter, c")
n, te = fresh()
n._toggle_checklist(); QTest.keyClicks(te, "a"); key(te, K.Key_Return)
n._fmt_bullet(DISC); QTest.keyClicks(te, "b"); key(te, K.Key_Return); QTest.keyClicks(te, "c")
QApplication.processEvents()
no_hybrid(te, "4")
r = rows(te)
check("4: a is a checklist item", r[0][0] == CHECK_EMPTY + " a", r)
check("4: b and c are bullet items", [x[:2] for x in r[1:]] == [("b", True), ("c", True)], r)

print("5: nested bullet → checklist keeps its level")
n, te = fresh()
QTest.keyClicks(te, "a"); n._fmt_bullet(DISC); key(te, K.Key_Return)
QTest.keyClicks(te, "b"); n._fmt_bullet(DISC); QApplication.processEvents()   # style in a list = sub-list
lvl_b = rows(te)[1][2]
c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
n._toggle_checklist(); QApplication.processEvents()
no_hybrid(te, "5")
r = rows(te)
check("5: sub-bullet was a level deeper (setup)", lvl_b == 2, lvl_b)
check("5: a → checklist level 0, b → level 1",
      [(x[0], x[2]) for x in r] == [(CHECK_EMPTY + " a", 0), (CHECK_EMPTY + " b", 1)], r)

print("6: a selection of checklist rows + Decimal → all numbered, no boxes")
n, te = fresh()
n._toggle_checklist(); QTest.keyClicks(te, "a"); key(te, K.Key_Return); QTest.keyClicks(te, "b")
te.selectAll(); n._fmt_bullet(DECIMAL); QApplication.processEvents()
no_hybrid(te, "6")
r = rows(te)
check("6: both rows numbered, text kept", [x[:2] for x in r] == [("a", True), ("b", True)], r)

print("7: a checked (☑) row → bullet: plain text again, not struck")
n, te = fresh()
n._toggle_checklist(); QTest.keyClicks(te, "a"); QApplication.processEvents()
te.toggle_checkbox(0); QApplication.processEvents()
check("7: row checked (setup)", te.document().begin().text().replace("\u00a0", " ")[0] == CHECK_DONE)
n._fmt_bullet(DISC); QApplication.processEvents()
no_hybrid(te, "7")
c = QTextCursor(te.document()); c.setPosition(1)
check("7: text not struck through", not c.charFormat().fontStrikeOut())
check("7: done badge gone", not n.check_progress.isVisible() if hasattr(n, "check_progress") else True)

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
