"""The code box in a table cell is as tall as the code (review 2026-12 T63).

It covers every visual line, also when the last line wraps, and above and below
it takes the cell's own padding; without a border also half the gap to the next
cell, so two boxes never run into each other.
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

from PyQt6.QtGui import QTextCursor, QTextTableFormat, QTextLength
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6): app.processEvents()
from sticky_notes.widgets import code_box_in_cell
def new(text="", w=440, h=320):
    n = app.create_new_note(); n.resize(w, h); n.show(); n.text_edit.setFocus(); pump()
    if text: n.text_edit.textCursor().insertText(text); pump()
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()

LONG = "a long line of code that wraps " * 5
#     border, gap between cells, padding -> room above and below the code
for border, gap, pad, room in ((1, 2, 4, 4), (0, 2, 4, 5), (0, 4, 1, 3), (0, 6, 0, 3)):
    name = f"border {border}, gap {gap}, padding {pad}"
    n, te = new()
    f = QTextTableFormat(); f.setBorder(border); f.setCellSpacing(gap); f.setCellPadding(pad)
    f.setWidth(QTextLength(QTextLength.Type.PercentageLength, 60))
    t = te.textCursor().insertTable(2, 2, f)
    for row in (0, 1): t.cellAt(row, 0).firstCursorPosition().insertText("short\n" + LONG)
    pump()
    place, boxes = te.document().documentLayout().blockBoundingRect, []
    for row in (0, 1):
        first, last = t.cellAt(row, 0).firstCursorPosition().block(), t.cellAt(row, 0).lastCursorPosition().block()
        box = code_box_in_cell(first, last); boxes.append(box)
        end = last.layout().lineAt(last.layout().lineCount() - 1)
        check(f"{name}, row {row}: the last line wraps", last.layout().lineCount() > 2, last.layout().lineCount())
        check(f"{name}, row {row}: {room} px above the first line", abs(place(first).y() - box.top() - room) < 0.01, place(first).y() - box.top())
        below = box.bottom() - (place(last).y() + end.y() + end.height())
        check(f"{name}, row {row}: {room} px below the last one", abs(below - room) < 0.01, below)
    check(f"{name}: the boxes of two rows do not overlap", boxes[0].bottom() <= boxes[1].top() + 0.01, boxes)

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
