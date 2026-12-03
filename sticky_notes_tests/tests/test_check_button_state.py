"""Guard: the ☑ toolbar button is highlighted on a checklist row, like •≡ and { }.

Before (user, 2026-11-29): "ako imam checklistu u bilješci i kliknem kursorom na
neki red, checklist ikona mi nije highlightovana". The button was made
non-checkable in the very first commit — from when a checklist was just a ☐ in
front of the text; since K-46 a row is a bullet OR a checklist, and •≡ / { }
show the caret's row kind. ☑ follows the FIRST selected row — the row ☑ itself
judges by (add vs remove) — so a lit ☑ always means "a click removes it".
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_chkbtn_")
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
from PyQt6.QtCore import Qt, QRect
from PyQt6.QtGui import QTextCursor, QColor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key


def settle():
    for _ in range(3):
        QApplication.processEvents()


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); settle(); te.setFocus(); settle()
    return n, te


def caret(te, bn, at=1, to=None):
    """Caret in row `bn` (or a selection from row bn to row `to`)."""
    d = te.document(); c = QTextCursor(d)
    c.setPosition(d.findBlockByNumber(bn).position() + at)
    if to is not None:
        c.setPosition(d.findBlockByNumber(to).position() + 1, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c); settle()


def lit(n):
    return n.btn_check.isChecked()


def click_check(n):
    QTest.mouseClick(n.btn_check, Qt.MouseButton.LeftButton); settle()


def mid(btn):
    n = btn.window()
    img = n.grab(QRect(btn.mapTo(n, btn.rect().topLeft()), btn.size())).toImage()
    return QColor(img.pixel(4, btn.height() // 2)).name()


# rows: 0 "obican", 1 "☐ stavka", 2 "☐ druga", 3 "kraj"
n, te = fresh()
QTest.keyClicks(te, "obican"); settle()
check("plain row: ☑ not lit", not lit(n))
QTest.keyClick(te, K.Key_Return); settle()
click_check(n); QTest.keyClicks(te, "stavka"); settle()
check("clicked ☑ on an empty row: the row is a checklist item",
      te.document().findBlockByNumber(1).text().startswith("☐"), te.document().findBlockByNumber(1).text())
check("…and ☑ is lit", lit(n))
QTest.keyClick(te, K.Key_Return); QTest.keyClicks(te, "druga"); settle()
check("next checklist item (Enter): ☑ still lit", lit(n))
QTest.keyClick(te, K.Key_Return); QTest.keyClick(te, K.Key_Return); QTest.keyClicks(te, "kraj"); settle()
check("left the checklist (Enter, Enter): ☑ not lit", not lit(n))

print("Caret moves")
caret(te, 1, 3); check("caret into a checklist row: ☑ lit", lit(n))
caret(te, 0);    check("caret into a plain row: ☑ not lit", not lit(n))
caret(te, 2, 3); check("caret into another checklist row: ☑ lit", lit(n))
QTest.keyClick(te, K.Key_Down); settle()
check("arrow down out of the checklist: ☑ not lit", not lit(n))

print("Selections follow the FIRST row (the one ☑ decides by)")
caret(te, 1, 3, to=3); check("checklist row → plain row: lit (a click removes)", lit(n))
caret(te, 0, 1, to=2); check("plain row → checklist row: not lit (a click adds)", not lit(n))

print("Clicking ☑ flips the highlight with the row")
caret(te, 3, 2)
click_check(n)
check("☑ on a plain row: row becomes an item and ☑ is lit",
      te.document().findBlockByNumber(3).text().startswith("☐") and lit(n))
click_check(n)
check("☑ again: row is plain and ☑ not lit",
      not te.document().findBlockByNumber(3).text().startswith("☐") and not lit(n))

print("The highlight is visible (same look as the other buttons)")
caret(te, 1, 3)
check("lit ☑ is drawn differently from an idle button", mid(n.btn_check) != mid(n.btn_bold),
      (mid(n.btn_check), mid(n.btn_bold)))
caret(te, 0)
check("unlit ☑ looks like an idle button", mid(n.btn_check) == mid(n.btn_bold),
      (mid(n.btn_check), mid(n.btn_bold)))

print("Locked note: a click changes nothing, the highlight stays true")
caret(te, 0); html = te.toHtml()
n.toggle_lock(True); settle()
n.btn_check.click(); settle()
check("locked: text unchanged", te.toHtml() == html)
check("locked: ☑ not lit on the plain row", not lit(n))
n.toggle_lock(False); settle()

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
