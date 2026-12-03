"""Guard: a bullet MARKER is the size of its item's text, wherever the list starts.

Bug (review 2026-11 K-14): the marker is drawn from the BLOCK char format, not
the text's. K-10 set it only for a list started in an EMPTY note; a list
started on a later line (line 2 of a note), or a size picked AFTER clicking
the bullet (no selection = only the typing format changes), left the first
marker at the default while the text was 30 — only the next item matched,
because Enter copies the caret format into the new block.
Rule now: marker = size of the item's first character; an empty item = the
size about to be typed (what the box shows).
K-29 (re-comb 2026-11-23): "More fonts…" set the typing size without that
rule — an empty bullet kept a 13 marker beside 24pt text; an empty checklist
item's box took the font but not the size.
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

from PyQt6.QtWidgets import QApplication, QMessageBox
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
DISC = QTextListFormat.Style.ListDisc

def note_with_first_line():
    """A note with text on line 1 and the caret on an empty line 2."""
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    QTest.keyClicks(te, "prvi red"); QTest.keyClick(te, Qt.Key.Key_Return)
    QApplication.processEvents()
    return n, te

def marker(n, i):
    return n._effective_point_size(n.text_edit.document().findBlockByNumber(i).charFormat())

def left_margin(n, i):
    return n.text_edit.document().findBlockByNumber(i).blockFormat().leftMargin()

# ── size picked on an empty line 2, then bullet ──────────────────────────────
n, te = note_with_first_line()
n._apply_font_size(30, te.textCursor())
n._fmt_bullet(DISC); QTest.keyClicks(te, "a")
check("line 2: pick 30, bullet → first marker is 30", marker(n, 1) == 30)
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, "b")
check("…and the next item's marker is 30 too", marker(n, 2) == 30)
check("…line 1 (not in the list) untouched", marker(n, 0) == default)

# ── text typed at 30, then bullet ────────────────────────────────────────────
n, te = note_with_first_line()
n._apply_font_size(30, te.textCursor()); QTest.keyClicks(te, "xyz")
n._fmt_bullet(DISC)
check("line 2: typed at 30, then bullet → marker is 30", marker(n, 1) == 30)

# ── bullet first, then the size (no selection), then type ────────────────────
n, te = note_with_first_line()
n._fmt_bullet(DISC); n._apply_font_size(48, te.textCursor()); QTest.keyClicks(te, "a")
check("line 2: bullet, then pick 48 → marker is 48", marker(n, 1) == 48)
fc = QTextCursor(te.document().findBlockByNumber(1)); fc.movePosition(QTextCursor.MoveOperation.Right)
check("…and the typed letter is 48", n._effective_point_size(fc.charFormat()) == 48)
check("…and the big marker gets its room (K-12)", left_margin(n, 1) > 0)

n, te = note_with_first_line()
n._fmt_bullet(DISC); n._change_font_size(+1)
check("line 2: bullet, then ▲ → marker follows (default+1)", marker(n, 1) == default + 1)

e = app.create_new_note(); ete = e.text_edit
e.show(); QApplication.processEvents(); ete.setFocus()
e._fmt_bullet(DISC); e._apply_font_size(30, ete.textCursor()); QTest.keyClicks(ete, "a")
check("empty note: bullet, then pick 30 → marker is 30", marker(e, 0) == 30)

# ── existing lines of different sizes → each marker follows its own text ─────
n, te = note_with_first_line()
QTest.keyClicks(te, "VELIKI")
c = te.textCursor(); blk = te.document().findBlockByNumber(1)
c.setPosition(blk.position()); c.setPosition(blk.position() + 6, QTextCursor.MoveMode.KeepAnchor)
n._apply_font_size(30, c)
te.selectAll(); n._fmt_bullet(DISC)
check("two lines → list: 13pt line keeps a 13pt marker", marker(n, 0) == default)
check("two lines → list: 30pt line gets a 30pt marker", marker(n, 1) == 30)

# ── an item that already has text: picking a size at its END doesn't move it ─
n, te = note_with_first_line()
n._fmt_bullet(DISC); QTest.keyClicks(te, "abc")
n._apply_font_size(30, te.textCursor()); QTest.keyClicks(te, "D")
check("item with text: size picked at its end → marker stays with the first letter",
      marker(n, 1) == default)

# ── "More fonts…" (font + size dialog) on an EMPTY item (K-29) ───────────────
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFontDialog
from sticky_notes.widgets import CHECK_EMPTY
QFontDialog.getFont = staticmethod(lambda *a, **k: (QFont("DejaVu Sans", 24), True))
n, te = note_with_first_line()
n._fmt_bullet(DISC); n._open_full_font_picker(); QApplication.processEvents()
check("More fonts… 24 on an empty bullet → marker is 24", marker(n, 1) == 24)
QTest.keyClicks(te, "x")
check("…and the typed text is 24", n._effective_point_size(te.textCursor().charFormat()) == 24)

n, te = note_with_first_line()
te.toggle_checklist(); QApplication.processEvents()
te.document().clearUndoRedoStacks()
n._open_full_font_picker(); QApplication.processEvents()
c = QTextCursor(te.document().findBlockByNumber(1)); c.setPosition(c.position() + 1, QTextCursor.MoveMode.KeepAnchor)
box = c.charFormat()
check("More fonts… 24 on an empty checklist item → the box is 24", n._effective_point_size(box) == 24)
check("…and in the picked font", box.fontFamilies() == ["DejaVu Sans"])
te.document().undo(); QApplication.processEvents()
c = QTextCursor(te.document().findBlockByNumber(1)); c.setPosition(c.position() + 1, QTextCursor.MoveMode.KeepAnchor)
check("…and ONE Ctrl+Z puts the box back as it was (size and font)",
      n._effective_point_size(c.charFormat()) == default and c.charFormat().fontFamilies() != ["DejaVu Sans"])

print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
