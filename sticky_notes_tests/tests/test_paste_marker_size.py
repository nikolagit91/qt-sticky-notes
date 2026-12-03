"""Guard: text PASTED into an empty bullet item sets the marker size, like typing.

Bug (review 2026-11 K-17): K-14's rule "marker = size of the item's first
letter" was applied when typing (the size is picked first), not when pasting:
30pt text pasted into an empty item kept a 13pt marker. Pasting in the middle of
an item that already has text leaves its marker alone (the first letter didn't
change).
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
from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
default = app._default_font_size

def html(s):
    md = QMimeData(); md.setHtml(s); return md
def plain(s):
    md = QMimeData(); md.setText(s); return md

def list_with_empty_item(item_size=None):
    """Line 1 plain, line 2 an EMPTY bullet item (caret there)."""
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    QTest.keyClicks(te, "prvi"); QTest.keyClick(te, Qt.Key.Key_Return)
    if item_size:
        n._apply_font_size(item_size, te.textCursor())
    n._fmt_bullet(QTextListFormat.Style.ListDisc)
    QApplication.processEvents()
    return n, te

def marker(n, i=1):
    return n._effective_point_size(n.text_edit.document().findBlockByNumber(i).charFormat())

def first_letter(n, i=1):
    c = QTextCursor(n.text_edit.document().findBlockByNumber(i))
    c.movePosition(QTextCursor.MoveOperation.NextCharacter)
    return n._effective_point_size(c.charFormat())

n, te = list_with_empty_item()
te.insertFromMimeData(html('<span style="font-size:30pt">zalijepljeno</span>'))
check("30pt rich text pasted into an empty item: (sanity) text is 30", first_letter(n) == 30)
check("…marker is 30 too", marker(n) == 30)
te.undo(); QApplication.processEvents()
check("…ONE Ctrl+Z: item empty again with its old marker",
      te.document().findBlockByNumber(1).text() == "" and marker(n) == default)

n, te = list_with_empty_item()
te.insertFromMimeData(html('<span style="font-size:40px">web</span>'))   # pixel-sized (browser)
check("web (pixel) text pasted into an empty item: marker follows (40px = 30pt)", marker(n) == 30)

n, te = list_with_empty_item(item_size=30)
te.insertFromMimeData(plain("obican"))   # plain paste lands at the note's default size
check("plain text into an empty 30pt item: marker follows the pasted text",
      marker(n) == first_letter(n))

n, te = list_with_empty_item()
te.insertFromMimeData(html('<span style="font-size:48pt">VELIKO</span>'))
check("48pt pasted: the big marker gets its room (K-12)",
      te.document().findBlockByNumber(1).blockFormat().leftMargin() > 0)

n, te = list_with_empty_item()
QTest.keyClicks(te, "abc")
c = te.textCursor(); c.setPosition(te.document().findBlockByNumber(1).position() + 2); te.setTextCursor(c)
te.insertFromMimeData(html('<span style="font-size:30pt">X</span>'))
check("paste in the MIDDLE of an item with text: marker unchanged", marker(n) == default)

print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
