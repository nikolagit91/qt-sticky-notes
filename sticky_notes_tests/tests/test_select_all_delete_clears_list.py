"""Select all + Delete / Backspace / Cut empties the note COMPLETELY — no empty
bullet left behind (user report 2026-11-23). Qt keeps the first block's format
when a selection is deleted, so the first item's list survived; and since
K-11 an empty bullet counts as content (deleting the last LETTER keeps the
bullet, like any editor), so the empty-note reset never ran. Taking out the
whole note is a different act: it ends as a fresh note, in one Ctrl+Z.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_selall_")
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
from PyQt6.QtGui import QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
K = Qt.Key; M = Qt.KeyboardModifier


def key(te, k, m=M.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents()


def bullets(words):
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    n._fmt_bullet(QTextListFormat.Style.ListDisc)
    for i, w in enumerate(words):
        if i: key(te, K.Key_Return)
        QTest.keyClicks(te, w)
    return n, te


def clean(te):
    d = te.document(); b = d.begin()
    return d.isEmpty() and b.textList() is None and b.blockFormat().indent() == 0


for label, words in (("three items", ["jedan", "dva", "tri"]), ("one item", ["jedan"])):
    for kname, k, m in (("Delete", K.Key_Delete, M.NoModifier),
                        ("Backspace", K.Key_Backspace, M.NoModifier),
                        ("Ctrl+X", K.Key_X, M.ControlModifier)):
        n, te = bullets(words)
        html = te.toHtml()
        key(te, K.Key_A, M.ControlModifier)
        check(f"{label}, setup: Ctrl+A selects everything",
              te.textCursor().selectedText().replace(" ", "\n") == "\n".join(words))
        key(te, k, m)
        check(f"{label}, Ctrl+A + {kname}: the note is empty, no bullet left", clean(te),
              repr(te.toPlainText()) + f" list={te.document().begin().textList() is not None}")
        check(f"{label}, Ctrl+A + {kname}: the bullet button is off", not n.btn_bullet.isChecked())
        key(te, K.Key_Z, M.ControlModifier)
        check(f"{label}, Ctrl+A + {kname}: one Ctrl+Z brings the list back", te.toHtml() == html)
        n.hide()

# K-11 stays: Backspacing the last LETTER keeps the (empty) bullet
n, te = bullets(["a"])
key(te, K.Key_Backspace)
check("K-11 kept: deleting the last letter keeps the empty bullet",
      te.document().begin().textList() is not None)
n.hide()

# a selection of everything but not the whole list doesn't take the list away
n, te = bullets(["jedan", "dva"])
c = te.textCursor(); c.setPosition(1)
c.setPosition(len("jedan\ndva"), c.MoveMode.KeepAnchor); te.setTextCursor(c)
key(te, K.Key_Delete)
check("a partial selection keeps the bullet (only the WHOLE note resets)",
      te.document().begin().textList() is not None and te.toPlainText() == "j")
n.hide()

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
