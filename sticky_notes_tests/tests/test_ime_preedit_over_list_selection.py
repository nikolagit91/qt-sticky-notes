"""Guard (K-149): an input method that COMPOSES (a dead key, Compose, a CJK
IME — the letter first shows underlined) over a selection that spans lines
refits a list's marker room (K-15), as a key or a direct commit does (K-147).

Before (review 2026-12, pass 3 comb 4): Qt removes the selection on the first
PREEDIT event; the commit then arrived with no selection, so the K-147 refit
(commit only) never ran — list 13 / 48 / 13pt, selection from the 1st item
into the 3rd, "ˇ" then "č": the 48 px room stayed. Cancelling the composition
leaves the selection deleted too. Qt itself makes this two Ctrl+Z (deletion,
then the letter — the same on a bare QTextEdit, O-59); the deletion's step
carries the room with it.
"""

import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k149_")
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
def check(name, cond, info=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}" + (f"   {info}" if info and not cond else ""))
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat, QInputMethodEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(420, 300); n.show(); app.processEvents(); te.setFocus()

def settle():
    for _ in range(3):
        app.processEvents()

def build(style):
    te.clear(); settle()
    for i, w in enumerate(("aaa", "BIG", "ccc")):
        if i:
            QTest.keyClick(te, Qt.Key.Key_Return)
        QTest.keyClicks(te, w)
    settle()
    c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
    n._fmt_bullet(style); settle()
    b = te.document().findBlockByNumber(1)
    c = te.textCursor(); c.setPosition(b.position()); c.setPosition(b.position() + 3, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)
    n._apply_font_size(48, c); settle()

def select_over_big():
    d = te.document()
    c = te.textCursor()
    c.setPosition(d.findBlockByNumber(0).position() + 1)
    c.setPosition(d.findBlockByNumber(2).position() + 1, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)

def margins():
    out, b = [], te.document().begin()
    while b.isValid():
        out.append(round(b.blockFormat().leftMargin(), 1)); b = b.next()
    return out

def preedit(s):
    te.inputMethodEvent(QInputMethodEvent(s, []))

def commit(s):
    ev = QInputMethodEvent("", []); ev.setCommitString(s); te.inputMethodEvent(ev)

def undo():
    QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); settle()

for style in (QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListDecimal):
    build(style); select_over_big()
    QTest.keyClick(te, Qt.Key.Key_Delete); settle()
    want = margins()
    check(f"{style.name}: the 48pt item set the room before", want[0] == 0.0, want)

    build(style); before_text = te.toPlainText(); before = margins()
    select_over_big()
    preedit("ˇ"); settle()
    check(f"{style.name} preedit: room refit as soon as the selection goes",
          margins() == want, (margins(), want))
    commit("č"); settle()
    check(f"{style.name} preedit+commit: text", te.toPlainText() == "ačcc", te.toPlainText())
    check(f"{style.name} preedit+commit: room refit like Delete", margins() == want, (margins(), want))
    undo()
    check(f"{style.name}: 1st Ctrl+Z takes the letter, room stays fit",
          te.toPlainText() == "acc" and margins() == want, (te.toPlainText(), margins()))
    undo()
    check(f"{style.name}: 2nd Ctrl+Z gives back text and room together",
          te.toPlainText() == before_text and margins() == before,
          (te.toPlainText(), margins(), before))

    build(style); select_over_big()
    preedit("ˇ"); settle(); preedit(""); settle()        # composition cancelled
    check(f"{style.name} cancelled: selection gone, room refit",
          te.toPlainText() == "acc" and margins() == want, (te.toPlainText(), margins()))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
