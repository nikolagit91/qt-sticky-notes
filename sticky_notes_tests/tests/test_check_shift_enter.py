"""Guard: Shift+Enter in a checklist item breaks the line INSIDE the item, as in
a bullet item, and Enter after it starts the next ☐ item.

Before (user question 2026-11-29, O-6): the Enter branch of the key handler
ignored Shift, and a checklist row is not a Qt list, so Shift+Enter inserted a
new PLAIN line ("integralni" at the left edge, no box) and the Enter after it
gave yet another plain line — no new box. In a bullet item Qt's own Shift+Enter
is a line break (U+2028) inside the item. User decision: option A — same as the
bullet; the continuation starts under the box, as a long item already wraps.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_chkshent_")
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
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote
from sticky_notes import export

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
M = Qt.KeyboardModifier
LS = " "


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


def press(te, k, mod=M.NoModifier):
    QTest.keyClick(te, k, mod); settle()


def typ(te, s):
    QTest.keyClicks(te, s); settle()


def rows(te):
    d = te.document()
    return [d.findBlockByNumber(i).text().replace("\u00a0", " ") for i in range(d.blockCount())]


print("Shift+Enter stays in the item, Enter then starts a new box")
n, te = fresh()
n._toggle_checklist(); settle(); typ(te, "kruh")
press(te, K.Key_Return, M.ShiftModifier)
check("Shift+Enter: still ONE row, the break is inside the item",
      rows(te) == ["☐ kruh" + LS], rows(te))
check("…the caret is on the new line inside the item",
      te.textCursor().position() == te.document().begin().position() + len("☐ kruh" + LS))
typ(te, "integralni")
check("typing continues inside the item", rows(te) == ["☐ kruh" + LS + "integralni"], rows(te))
check("the item counts once in the progress (0/1)", te.checklist_progress() == (0, 1),
      te.checklist_progress())
press(te, K.Key_Return); typ(te, "mlijeko")
check("Enter after it: a new ☐ item", rows(te) == ["☐ kruh" + LS + "integralni", "☐ mlijeko"], rows(te))
check("TXT: continuation under the item's text, then the next item",
      export.to_plain_text(te.document()) == "[ ] kruh\n    integralni\n[ ] mlijeko\n",
      repr(export.to_plain_text(te.document())))

print("Saved and loaded back")
data = n.get_data()
back = StickyNote(app, "back", dict(data, id="back"))
check("reload keeps the break inside the item",
      rows(back.text_edit)[:2] == ["☐ kruh" + LS + "integralni", "☐ mlijeko"], rows(back.text_edit))
back.hide(); back.deleteLater()

print("One Ctrl+Z, caret back")
n, te = fresh()
n._toggle_checklist(); settle(); typ(te, "kruh")
press(te, K.Key_Return, M.ShiftModifier)
press(te, K.Key_Z, M.ControlModifier)
check("Ctrl+Z removes the break in one step", rows(te) == ["☐ kruh"], rows(te))
check("…and the caret is back after 'kruh'", te.textCursor().position() == len("☐ kruh"),
      te.textCursor().position())

print("Mid-text and over a selection inside the item")
n, te = fresh()
n._toggle_checklist(); settle(); typ(te, "kruh")
c = te.textCursor(); c.setPosition(len("☐ kr")); te.setTextCursor(c); settle()
press(te, K.Key_Return, M.ShiftModifier)
check("caret mid-text: the item is split inside itself", rows(te) == ["☐ kr" + LS + "uh"], rows(te))
n, te = fresh()
n._toggle_checklist(); settle(); typ(te, "kruh mlijeko")
c = te.textCursor(); c.setPosition(len("☐ kruh")); c.setPosition(len("☐ kruh "), QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); settle()
press(te, K.Key_Return, M.ShiftModifier)
check("a selection inside the item is replaced by the break",
      rows(te) == ["☐ kruh" + LS + "mlijeko"], rows(te))

print("Unchanged elsewhere")
n, te = fresh()
n._toggle_checklist(); settle(); typ(te, "gotovo")
r = te.cursorRect(QTextCursor(te.document().begin()))
QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, M.NoModifier, QPoint(r.x() + 1, r.center().y())); settle()
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c); settle()
before = rows(te)
check("set-up: a ticked item", before[0].startswith("☑"), before)
press(te, K.Key_Return, M.ShiftModifier)
check("☑ row: Shift+Enter still does nothing (the row is locked)", rows(te) == before, rows(te))
n, te = fresh()
n._fmt_bullet(QTextListFormat.Style.ListDisc); settle(); typ(te, "Ivan")
press(te, K.Key_Return, M.ShiftModifier); typ(te, "Ilica")
check("bullet: Shift+Enter is a break inside the item, as before", rows(te) == ["Ivan" + LS + "Ilica"], rows(te))
n, te = fresh()
typ(te, "obican"); press(te, K.Key_Return, M.ShiftModifier); typ(te, "dalje")
check("plain line: Shift+Enter starts a new line, as before", rows(te) == ["obican", "dalje"], rows(te))

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
