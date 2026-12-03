"""Pasted checklist rows are REAL checklist rows on lines of their own — by
Ctrl+V and Ctrl+Shift+V alike, from a note or as text from another app
(review 2026-11 K-57, user 2026-11-29 "popravi kako misliš": option A).

Measured before (recomb4/probe.py, paste_html.py): a copied checklist
pasted with Ctrl+Shift+V into a bullet item gave "b☐ x" (a box mid-line)
and "• ☐ y" (bullet AND checklist — what K-46 forbids); on a plain line
the boxes had no x-sticky-check anchor, so a click didn't tick them while
Enter/Tab treated the rows as checklist. Ctrl+V too merged the first row
into a non-empty line: "☐ a☐ x", "ab☐ x".
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_pstrows_")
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



from PyQt6.QtCore import QMimeData
from sticky_notes.widgets import CHECK_EMPTY, CHECK_DONE, CHECK_HREF

CV = Qt.KeyboardModifier.ControlModifier
CSV = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
X, Y = CHECK_EMPTY + " x", CHECK_EMPTY + " y"


def rows(te):
    """[(text, in a bullet list?, first char is a REAL (clickable) box?)]"""
    out, b = [], te.document().begin()
    while b.isValid():
        c = QTextCursor(b); c.movePosition(QTextCursor.MoveOperation.NextCharacter,
                                           QTextCursor.MoveMode.KeepAnchor)
        out.append((b.text().replace("\u00a0", " "), b.textList() is not None,
                    c.charFormat().anchorHref() == CHECK_HREF))
        b = b.next()
    return out


def copy_checklist():
    n, te = fresh()
    n._toggle_checklist(); QTest.keyClicks(te, "x"); key(te, K.Key_Return); QTest.keyClicks(te, "y")
    te.selectAll(); te.copy()


def host(kind):
    n, te = fresh()
    if kind == "bullet":
        QTest.keyClicks(te, "a"); n._fmt_bullet(DISC); key(te, K.Key_Return); QTest.keyClicks(te, "b")
    elif kind == "check":
        n._toggle_checklist(); QTest.keyClicks(te, "a")
    elif kind == "plain":
        QTest.keyClicks(te, "ab")
    QApplication.processEvents()
    return n, te


def sound(te, tag):
    bad = [r for r in rows(te) if r[1] and te._is_check_line(r[0])]
    check(f"{tag}: no row is both bullet and checklist", not bad, rows(te))
    mid = [r for r in rows(te) if CHECK_EMPTY in r[0][1:] or CHECK_DONE in r[0][1:]]
    check(f"{tag}: no box in the middle of a line", not mid, rows(te))
    fake = [r for r in rows(te) if te._is_check_line(r[0]) and not r[2]]
    check(f"{tag}: every box is a real, clickable one", not fake, rows(te))


for mods, nm in ((CSV, "Ctrl+Shift+V"), (CV, "Ctrl+V")):
    print(f"1 ({nm}): copied checklist at the end of a bullet item")
    copy_checklist(); n, te = host("bullet"); key(te, K.Key_V, mods)
    sound(te, f"1 {nm}")
    check(f"1 {nm}: a, b stay bullets; x, y checklist rows below",
          [r[:2] for r in rows(te)] == [("a", True), ("b", True), (X, False), (Y, False)], rows(te))

    print(f"2 ({nm}): at the end of a checklist item")
    copy_checklist(); n, te = host("check"); key(te, K.Key_V, mods)
    sound(te, f"2 {nm}")
    check(f"2 {nm}: ☐ a, then x, y", [r[0] for r in rows(te)] == [CHECK_EMPTY + " a", X, Y], rows(te))

    print(f"3 ({nm}): at the end of a plain line")
    copy_checklist(); n, te = host("plain"); key(te, K.Key_V, mods)
    sound(te, f"3 {nm}")
    check(f"3 {nm}: ab, then x, y", [r[0] for r in rows(te)] == ["ab", X, Y], rows(te))

    print(f"4 ({nm}): on an empty line")
    copy_checklist(); n, te = host("empty"); key(te, K.Key_V, mods)
    sound(te, f"4 {nm}")
    check(f"4 {nm}: x, y", [r[0] for r in rows(te)] == [X, Y], rows(te))

print("5: one Ctrl+Z undoes the whole paste")
copy_checklist(); n, te = host("bullet"); before = rows(te)
key(te, K.Key_V, CSV)
te.document().undo(); QApplication.processEvents()
check("5: as before", rows(te) == before, rows(te))

print("6: text with boxes from another app (plain text): real boxes, ☑ done")
n, te = fresh()
md = QMimeData(); md.setText(CHECK_EMPTY + " kupiti\n" + CHECK_DONE + " gotovo")
QApplication.clipboard().setMimeData(md)
key(te, K.Key_V, CV)
sound(te, "6")
c = QTextCursor(te.document().findBlockByNumber(1)); c.setPosition(c.position() + 3)
check("6: the ☑ row looks done (struck through)", c.charFormat().fontStrikeOut())
te.toggle_checkbox(te.document().findBlockByNumber(0).position()); QApplication.processEvents()
check("6: the ☐ row toggles", te.document().begin().text().replace("\u00a0", " ")[0] == CHECK_DONE, rows(te))

print("7: text that doesn't START with a box still joins the line (as before)")
n, te = host("plain")
md = QMimeData(); md.setText("uh"); QApplication.clipboard().setMimeData(md)
key(te, K.Key_V, CV)
check("7: abuh", te.toPlainText() == "abuh", te.toPlainText())

print("8: into a code block a box stays text: [ ] (K-39)")
n, te = fresh(); QTest.keyClicks(te, "kod"); n._toggle_code_block(); QApplication.processEvents()
key(te, K.Key_Return)
md = QMimeData(); md.setText(CHECK_EMPTY + " x"); QApplication.clipboard().setMimeData(md)
key(te, K.Key_V, CSV)
check("8: [ ] x in the code", te.document().lastBlock().text().replace("\u00a0", " ") == "[ ] x", rows(te))

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
