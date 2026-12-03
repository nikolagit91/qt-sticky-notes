"""Guard (review 2026-11, K-4): a size (or other typing format) picked in an
EMPTY note survives a no-op input-method event.

Measured live on GNOME (temporary instrumentation, 2026-11-22): size popup →
24 → Set; the editor gets focus back and IBus immediately sends an EMPTY
QInputMethodEvent. Qt turns it into a "contents changed" signal although nothing
changed, and _on_text_changed's "user deleted everything" reset (meant for a
note that BECOMES empty) ran on the still-empty note: typing format and the size
box snapped back to 13 within a millisecond. Offscreen/xcb runs have no IBus,
so the event is sent here by hand.

The reset itself must keep working when a note really becomes empty.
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
from PyQt6.QtGui import QTextCursor, QInputMethodEvent, QFont
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

def ibus_noop(te):
    """What IBus sends on focus-in: an input-method event with nothing in it."""
    QApplication.sendEvent(te, QInputMethodEvent())
    QApplication.processEvents()

def typed_first(te):
    c = QTextCursor(te.document()); c.setPosition(0)
    c.setPosition(1, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat()

# ── new note: size 24 survives the no-op IME event ─────────────────────────────
note = app.create_new_note(); te = note.text_edit
note.show(); QApplication.processEvents()
note._apply_font_size(24, te.textCursor())
ibus_noop(te)
check("new note: typing size stays 24 after a no-op IME event",
      te.currentCharFormat().fontPointSize() == 24)
check("new note: size box stays 24", note.font_size_label.text() == "24")
QTest.keyClicks(te, "a"); QApplication.processEvents()
check("new note: the first typed letter is 24", typed_first(te).fontPointSize() == 24)

# ── same for Bold (any typing format, not just size) ──────────────────────────
note2 = app.create_new_note(); te2 = note2.text_edit
note2.show(); QApplication.processEvents()
note2._fmt_bold()
ibus_noop(te2)
check("new note: typing Bold survives a no-op IME event",
      te2.currentCharFormat().fontWeight() >= QFont.Weight.DemiBold)

# ── emptied note: same ────────────────────────────────────────────────────────
QTest.keyClicks(te, "bc"); te.selectAll(); QTest.keyClick(te, Qt.Key.Key_Delete)
QApplication.processEvents()
note._apply_font_size(30, te.textCursor())
ibus_noop(te)
check("emptied note: typing size stays 30 after a no-op IME event",
      te.currentCharFormat().fontPointSize() == 30)
check("emptied note: size box stays 30", note.font_size_label.text() == "30")

# ── the reset still runs when a note BECOMES empty ────────────────────────────
note._apply_font_size(30, te.textCursor())
QTest.keyClicks(te, "veliko"); QApplication.processEvents()
check("(sanity) typed text is 30", typed_first(te).fontPointSize() == 30)
te.selectAll(); QTest.keyClick(te, Qt.Key.Key_Delete); QApplication.processEvents()
default = app._default_font_size
check("delete-all still resets the typing size to the default",
      te.currentCharFormat().fontPointSize() == default)
check("delete-all still resets the size box", note.font_size_label.text() == str(default))

print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
