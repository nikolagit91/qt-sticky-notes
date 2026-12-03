"""Guard: the toolbar shows a typing format the user just PICKED (no selection)
until something is typed or the caret moves — not the character to the left.

Bug (review 2026-11): note "x" (13pt) → size 24 with no selection → the size box
said 24; refresh the toolbar with the caret still there (e.g. click back on the
same spot after the window lost focus) and it said 13 — _toolbar_fmt probes the
LEFT character so a click into a 20pt word shows 20 (the July fix) — while the
next letter would still be typed at 24. Same for the B/I/U/S buttons.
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
from PyQt6.QtGui import QTextCursor, QTextCharFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
note = app.create_new_note(); te = note.text_edit; doc = te.document()
note.show(); QApplication.processEvents()

def fresh(text="x"):
    te.setCurrentCharFormat(QTextCharFormat())
    te.setPlainText(text)
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
    note._update_toolbar_state(); QApplication.processEvents()

def caret(p):
    c = te.textCursor(); c.setPosition(p); te.setTextCursor(c); QApplication.processEvents()

# ── a picked size is shown until typed / moved ────────────────────────────────
fresh()
check("(sanity) size box starts at 13", note.font_size_label.text() == "13")
note._apply_font_size(24, te.textCursor())
note._update_toolbar_state()                 # refresh with the caret where it was
check("picked 24 (no selection): refresh at the same spot still shows 24",
      note.font_size_label.text() == "24")
check("(sanity) the next letter would be 24", te.currentCharFormat().fontPointSize() == 24)

fresh(); note._change_font_size(+3); note._update_toolbar_state()
check("▲▲▲ (no selection): refresh at the same spot shows 16", note.font_size_label.text() == "16")

fresh(); note._fmt_bold(); note._update_toolbar_state()
check("Bold (no selection): B button stays checked after a refresh", note.btn_bold.isChecked())

# typing consumes it: the box follows the text again
fresh(); note._apply_font_size(24, te.textCursor())
QTest.keyClicks(te, "a"); QApplication.processEvents(); note._update_toolbar_state()
check("after typing at 24 the box shows 24 (the typed letter)", note.font_size_label.text() == "24")
caret(1); note._update_toolbar_state()
check("caret moved back after 'x': box shows x's 13", note.font_size_label.text() == "13")

# ── the July rule still holds: a click into a sized word shows ITS size ───────
fresh("mali ")
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End)
f = QTextCharFormat(); f.setFontPointSize(20); c.insertText("VELIKI", f)
note._apply_font_size(24, te.textCursor())          # pick 24 at the end…
caret(2); note._update_toolbar_state()              # …then click into "mali"
check("pick then click into a 13pt word: box shows 13", note.font_size_label.text() == "13")
caret(8); note._update_toolbar_state()              # into "VELIKI"
check("click into a 20pt word: box shows 20", note.font_size_label.text() == "20")

print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
