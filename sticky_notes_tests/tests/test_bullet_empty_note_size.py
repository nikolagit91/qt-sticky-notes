"""Guard: a bullet started in an emptied note uses the size the box SHOWS,
not the last size ever picked.

Bug (review 2026-11): note text resized to 24 → Ctrl+A, Delete → the box
resets to 13 → bullet list → the bullet line jumped to 24. The empty-note
bullet path sets the size from self._font_size, which only the size actions
wrote ("last picked") — the toolbar refresh and the empty-note reset updated
the box but not it, so the two drifted apart. The size popup's spin box opened
on the same stale value. Fixed at the two readers; _font_size itself (saved as the
note's font_size — golden-pinned) keeps its meaning.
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

from PyQt6.QtWidgets import QApplication, QMessageBox, QDialog, QSpinBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
default = app._default_font_size

def doc_first_block(te):
    return te.document().begin()

def popup_opens_on(note):
    """Open the size popup and read the number its spin box starts on."""
    seen = []
    orig = QDialog.exec
    def fake_exec(dlg):
        seen.append(dlg.findChild(QSpinBox).value()); return 0
    QDialog.exec = fake_exec
    try:
        note._open_font_size_entry()
    finally:
        QDialog.exec = orig
    return seen[0] if seen else None

def first_char_size(te):
    c = QTextCursor(te.document()); c.movePosition(QTextCursor.MoveOperation.End)
    c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat().fontPointSize()

# ── text at 24 → delete all → bullet: stays at the default ────────────────────
note = app.create_new_note(); te = note.text_edit
note.show(); QApplication.processEvents(); te.setFocus()
QTest.keyClicks(te, "veliki tekst"); QApplication.processEvents()
te.selectAll(); note._apply_font_size(24, te.textCursor())
te.selectAll(); QTest.keyClick(te, Qt.Key.Key_Delete); QApplication.processEvents()
check("(sanity) emptied note: box shows the default", note.font_size_label.text() == str(default))
note._fmt_bullet(QTextListFormat.Style.ListDisc); QApplication.processEvents()
check("bullet in the emptied note: box still shows the default",
      note.font_size_label.text() == str(default))
QTest.keyClicks(te, "a"); QApplication.processEvents()
check("bullet in the emptied note: typed letter is the default size",
      first_char_size(te) == default)
check("size popup opens on the shown size", popup_opens_on(note) == default)

# ── a size picked in the empty note IS kept by the bullet ─────────────────────
note2 = app.create_new_note(); te2 = note2.text_edit
note2.show(); QApplication.processEvents(); te2.setFocus()
note2._apply_font_size(30, te2.textCursor())
note2._fmt_bullet(QTextListFormat.Style.ListDisc); QApplication.processEvents()
QTest.keyClicks(te2, "b"); QApplication.processEvents()
check("size picked in an empty note, then bullet: typed letter is 30",
      first_char_size(te2) == 30)
# The bullet MARKER is drawn from the block's char format, not the text's: it
# stayed at the default on the first item and only the next item (Enter copies
# the caret's format into the new block) got 30.
check("…and the FIRST bullet marker is 30 too",
      note2._effective_point_size(doc_first_block(te2).charFormat()) == 30)
check("emptied note's bullet marker is the default size",
      note._effective_point_size(doc_first_block(te).charFormat()) == default)

# ── clicking into differently sized text: the popup opens on what the box shows
note3 = app.create_new_note(); te3 = note3.text_edit
note3.show(); QApplication.processEvents(); te3.setFocus()
QTest.keyClicks(te3, "mali VELIKI"); QApplication.processEvents()
c = te3.textCursor(); c.setPosition(5); c.setPosition(11, QTextCursor.MoveMode.KeepAnchor)
note3._apply_font_size(20, c)
c = te3.textCursor(); c.setPosition(2); te3.setTextCursor(c); QApplication.processEvents()
note3._update_toolbar_state()
check("(sanity) caret in 'mali': box shows 13", note3.font_size_label.text() == "13")
check("caret in 'mali': size popup opens on 13", popup_opens_on(note3) == 13)

print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
