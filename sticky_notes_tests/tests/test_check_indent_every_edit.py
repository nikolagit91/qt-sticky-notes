"""A checklist row's indent follows its first letter after ONE change, and in
every row the change touched (review 2026-12 T62; the rule itself is K-87).

test_checklist_hang_follows_first_letter makes its changes in several steps, so
it did not notice when a single one, or the later rows, were left out.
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextCharFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6): app.processEvents()
from sticky_notes.widgets import CHECK_LEFT_MARGIN
def new(text="", w=440, h=320):
    n = app.create_new_note(); n.resize(w, h); n.show(); n.text_edit.setFocus(); pump()
    if text: n.text_edit.textCursor().insertText(text); pump()
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def rows(te):
    """Per row: how far its stored indent is from the box as drawn."""
    out, b = [], te.document().begin()
    while b.isValid():
        hang, f = te._box_hang(b), b.blockFormat()
        out.append(round(max(abs(f.leftMargin() - CHECK_LEFT_MARGIN - hang), abs(f.textIndent() + hang)), 3)); b = b.next()
    return out
def size(te, a, b, pt):
    """One change, straight on the document."""
    c = QTextCursor(te.document()); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
    f = QTextCharFormat(); f.setFontPointSize(pt); c.mergeCharFormat(f); pump()
def checklist(*texts):
    n, te = new(); te.toggle_checklist(); pump()
    for i, t in enumerate(texts):
        if i: QTest.keyClick(te, Qt.Key.Key_Return); pump()
        QTest.keyClicks(te, t); pump()
    return te

te = checklist("Abc"); small = te._box_hang(te.document().begin())
size(te, 2, 3, 40)
check("the box did grow", te._box_hang(te.document().begin()) > small + 10)
check("one change to the first letter: the indent follows", rows(te) == [0], rows(te))
check("…nothing is left waiting", not te._hang_spans)
c = te.textCursor(); c.setPosition(3); te.setTextCursor(c); QTest.keyClick(te, Qt.Key.Key_Backspace); pump()
check("the big letter deleted: back again", rows(te) == [0], rows(te))

te = checklist("a", "b", "c"); end = te.document().characterCount() - 1
size(te, 0, end, 36)
check("one change over three rows: all three follow", rows(te) == [0, 0, 0], rows(te))
size(te, 0, end, 13)
check("…and back", rows(te) == [0, 0, 0], rows(te))
last = te.document().lastBlock().position()
size(te, last + 2, last + 3, 40)
check("one change in the last row", rows(te) == [0, 0, 0], rows(te))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
