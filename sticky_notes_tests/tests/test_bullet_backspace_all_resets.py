"""Guard: Backspacing every bullet away empties the note — the reset (default
size, placeholder) runs on the LAST Backspace, no extra Delete needed.

Bug (review 2026-11, K-11): a bullet started in an empty note also inserted a
hidden empty plain line BELOW the list (since the first commit — it kept the
note "non-empty" so the old reset-on-every-change didn't wipe the fresh bullet;
K-4 made the reset fire only on the transition to empty, so it is no longer
needed). Backspacing all items stopped at that line: the note looked empty but
kept a 30pt caret and no "Write your note here…" until Delete removed the line.
An empty bullet still counts as content (test_paste_link_keeps_bullet): the note
is "empty" only once the bullet is gone too.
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
from PyQt6.QtGui import QTextListFormat, QInputMethodEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
default = app._default_font_size

note = app.create_new_note(); te = note.text_edit; doc = te.document()
note.show(); QApplication.processEvents(); te.setFocus()
placeholder = te.placeholderText()
note._apply_font_size(30, te.textCursor())
note._fmt_bullet(QTextListFormat.Style.ListDisc); QApplication.processEvents()
check("bullet in an empty note adds no hidden extra line", doc.blockCount() == 1)
QApplication.sendEvent(te, QInputMethodEvent()); QApplication.processEvents()
check("(sanity) a fresh empty bullet survives a no-op IME event",
      doc.begin().textList() is not None)

for w in ("ab", "cd"):
    QTest.keyClicks(te, w); QTest.keyClick(te, Qt.Key.Key_Return)
QTest.keyClicks(te, "ef"); QApplication.processEvents()
check("(sanity) three items at 30", doc.blockCount() == 3 and note.font_size_label.text() == "30")

# Hold Backspace until nothing is left (generous count, like a held key).
for _ in range(20):
    QTest.keyClick(te, Qt.Key.Key_Backspace)
QApplication.processEvents()
check("Backspace alone empties the note", doc.isEmpty() and doc.blockCount() == 1)
check("…the list is gone", doc.begin().textList() is None)
check("…typing size back to the default", te.currentCharFormat().fontPointSize() == default)
check("…size box back to the default", note.font_size_label.text() == str(default))
check("…placeholder shown again", te.placeholderText() == placeholder and placeholder != "")

# ── one bullet: the last letter goes first, the bullet on the NEXT Backspace ──
note2 = app.create_new_note(); te2 = note2.text_edit; doc2 = te2.document()
note2.show(); QApplication.processEvents(); te2.setFocus()
note2._apply_font_size(30, te2.textCursor())
note2._fmt_bullet(QTextListFormat.Style.ListDisc)
QTest.keyClicks(te2, "a"); QTest.keyClick(te2, Qt.Key.Key_Backspace); QApplication.processEvents()
check("last letter deleted: the empty bullet stays (like any editor)",
      doc2.begin().textList() is not None)
check("…and keeps its size (no reset yet)", note2.font_size_label.text() == "30")
QTest.keyClick(te2, Qt.Key.Key_Backspace); QApplication.processEvents()
check("next Backspace removes the bullet", doc2.begin().textList() is None)
check("…and THAT empties the note: default size + placeholder",
      te2.currentCharFormat().fontPointSize() == default
      and note2.font_size_label.text() == str(default) and te2.placeholderText() != "")

print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
