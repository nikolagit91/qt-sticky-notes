"""Ctrl+Shift+V (paste as plain text) is one undo step and follows every
paste rule Ctrl+V follows — it goes the same way, with the text only
(review 2026-11 K-48, user 2026-11-26 "popravi").

Measured before: paste_as_plain_text repeated Ctrl+V's plain branch (locked
row, code block, link step-out, linkify) without insertFromMimeData's wrap
(one edit block, marker sizes, margin sweep): "x⏎y" into a code block was
2 Ctrl+Z and the first one undid nothing visible (the code-spacing reflow
ran after the paste's edit block);
"x⏎y" at the end of "☐ a" left "y" a plain line 10 px in (the ☑ row's
margin), where Ctrl+V gives 0.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_plainpst_")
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
from PyQt6.QtGui import QTextCursor, QFont
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY, CHECK_DONE

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
CS = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier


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
    out, b = [], te.document().begin()
    while b.isValid():
        out.append((b.text().replace("\u00a0", " "), te._is_code_block(b), b.blockFormat().leftMargin()))
        b = b.next()
    return out


def plain_paste(te, text):
    """Ctrl+Shift+V; returns how many Ctrl+Z bring the note back (undone
    again with redo, so the paste stays). availableUndoSteps() is no measure:
    it counts Qt's commands inside an edit block too (Ctrl+V shows 6 and is
    one Ctrl+Z)."""
    QApplication.clipboard().setText(text)
    before = te.toHtml()
    key(te, K.Key_V, CS)
    after, k = te.toHtml(), 0
    while te.toHtml() != before and te.document().isUndoAvailable() and k < 20:
        te.document().undo(); QApplication.processEvents(); k += 1
    for _ in range(k):
        te.document().redo()
    QApplication.processEvents()
    return k if te.toHtml() == after else -1


print("1: into a code block")
n, te = fresh()
QTest.keyClicks(te, "kod"); n._toggle_code_block(); QApplication.processEvents()
before = rows(te)
d = plain_paste(te, "x\ny")
check("1: both lines code", [r[:2] for r in rows(te)] == [("kodx", True), ("y", True)], rows(te))
check("1: one Ctrl+Z brings it back", d == 1, d)
te.document().undo(); QApplication.processEvents()
check("1: one Ctrl+Z → as before", rows(te) == before, rows(te))

print("2: text with a URL")
n, te = fresh()
QTest.keyClicks(te, "z"); key(te, K.Key_Return)   # not emptied by the Ctrl+Z (K-11 reset)
d = plain_paste(te, "see https://example.com now\nline2")
check("2: text in", [r[0] for r in rows(te)] == ["z", "see https://example.com now", "line2"], rows(te))
c = QTextCursor(te.document()); c.setPosition(8)
check("2: the URL is a link", c.charFormat().anchorHref() == "https://example.com",
      c.charFormat().anchorHref())
check("2: one Ctrl+Z brings it back", d == 1, d)

print("3: two lines at the end of a checklist item")
n, te = fresh()
n._toggle_checklist(); QTest.keyClicks(te, "a"); QApplication.processEvents()
plain_paste(te, "x\ny")
r = rows(te)
check("3: y is a plain line at the edge (as Ctrl+V)",
      [x[0] for x in r] == [CHECK_EMPTY + " ax", "y"] and r[1][2] == 0.0, r)

print("4: still PLAIN — next to bold text the paste is not bold")
n, te = fresh()
QTest.keyClicks(te, "B"); te.selectAll(); n._fmt_bold()
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
plain_paste(te, "p")
c = QTextCursor(te.document()); c.setPosition(2)
check("4: pasted p not bold", c.charFormat().fontWeight() < QFont.Weight.DemiBold,
      c.charFormat().fontWeight())

print("5: still PLAIN — formatted clipboard pastes its text only")
n, te = fresh()
md = QMimeData(); md.setHtml("<b>bold</b>"); md.setText("bold")
QApplication.clipboard().setMimeData(md)
key(te, K.Key_V, CS)
c = QTextCursor(te.document()); c.setPosition(2)
check("5: text without its bold", te.toPlainText() == "bold"
      and c.charFormat().fontWeight() < QFont.Weight.DemiBold, te.toPlainText())

print("6: a checked row stays locked")
n, te = fresh()
n._toggle_checklist(); QTest.keyClicks(te, "a"); QApplication.processEvents()
te.toggle_checkbox(0); QApplication.processEvents()
d = plain_paste(te, "zz")
check("6: nothing pasted into ☑ a", te.toPlainText() == CHECK_DONE + " a", te.toPlainText())

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
