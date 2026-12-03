"""Guard (review 2026-11, K-2): the "More fonts…" dialog (QFontDialog) is ONE
formatting action like every other — one undo step, and checked checklist rows
get the family AND size while keeping their done look (struck + faded; option B,
2026-11-22). It used to apply the family through the guarded
_apply_font_family, then merge the size itself outside the guard, in a second
undo step: Ctrl+Z took two presses.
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QFontDialog
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QFont
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import _DONE_ALPHA

# The dialog is modal — answer it with DejaVu Sans 24pt.
QFontDialog.getFont = staticmethod(lambda *a, **k: (QFont("DejaVu Sans", 24), True))

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
note = app.create_new_note()
te = note.text_edit
doc = te.document()

def setup_checklist():
    te.setCurrentCharFormat(QTextCharFormat())
    te.setPlainText("prvi\nmlijeko\ntreci")
    for bn in range(3):
        c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position())
        te.setTextCursor(c); te.toggle_checklist()
    te.toggle_checkbox(doc.findBlockByNumber(1).position())   # row 1 = ☑
    doc.clearUndoRedoStacks()

def select_all():
    c = te.textCursor(); c.setPosition(0)
    c.setPosition(doc.characterCount() - 1, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)

def row(bn):
    """(sizes, families) of every fragment in row bn."""
    b = doc.findBlockByNumber(bn); sizes, fams, it = set(), set(), b.begin()
    while not it.atEnd():
        f = it.fragment().charFormat()
        sizes.add(f.fontPointSize()); fams.add(tuple(f.fontFamilies() or ())); it += 1
    return sizes, fams

setup_checklist()
select_all()
note._open_full_font_picker()
check("open row gets the dialog's size", row(0)[0] == {24.0})
check("open row gets the dialog's family", row(0)[1] == {("DejaVu Sans",)})
check("checked row gets the size too", row(1)[0] == {24.0})
check("checked row gets the family too", row(1)[1] == {("DejaVu Sans",)})
b = doc.findBlockByNumber(1); c = QTextCursor(doc); c.setPosition(b.position() + 3)
c.setPosition(b.position() + 4, QTextCursor.MoveMode.KeepAnchor); f = c.charFormat()
check("checked row still struck + faded", f.fontStrikeOut() and f.foreground().color().alpha() == _DONE_ALPHA)

# One undo step: a single Ctrl+Z puts the open rows fully back.
open_before = None
setup_checklist(); open_before = row(0); select_all()
note._open_full_font_picker()
doc.undo()
check("one Ctrl+Z reverts family AND size", row(0) == open_before)

# Plain text, no checklist: still applies both, one undo step.
te.setCurrentCharFormat(QTextCharFormat()); te.setPlainText("obican tekst"); doc.clearUndoRedoStacks()
plain_before = row(0)
c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
note._open_full_font_picker()
check("plain text gets size + family", row(0) == ({24.0}, {("DejaVu Sans",)}))
doc.undo()
check("plain text: one Ctrl+Z reverts both", row(0) == plain_before)

# EMPTY note, no selection → the dialog sets the TYPING format. IBus's no-op
# input-method event (and an empty edit block) used to fire the empty-note
# reset and drop the size (K-4, fixed in _on_text_changed) — keep it guarded here.
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QInputMethodEvent
te.setCurrentCharFormat(QTextCharFormat()); te.setPlainText(""); QApplication.processEvents()
note._open_full_font_picker(); QApplication.sendEvent(te, QInputMethodEvent()); QApplication.processEvents()
tf = te.currentCharFormat()
check("empty note: typing format keeps the dialog's size", tf.fontPointSize() == 24)
check("empty note: typing format keeps the dialog's family", "DejaVu Sans" in (tf.fontFamilies() or []))

print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
