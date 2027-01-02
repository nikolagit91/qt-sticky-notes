"""Deleting a letter in a checklist with many sub-items under one item (review
2026-12 O-152).

Each sub-item looked for its parent by walking back over all the others: 300
sub-items took 0.24 s per Backspace, 1300 took 4 s. Counted in lines looked at,
not in time. What gets promoted stays as it was.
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

from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6):
        app.processEvents(); app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

import random
from sticky_notes.widgets import NoteTextEdit, CHECK_EMPTY, CHECK_HREF
from PyQt6.QtGui import QTextCursor
n = app.create_new_note(); n.show(); te = n.text_edit; te.setFocus(); pump()
def fill(rows):
    """rows: an indent for a checklist line, None for a plain one."""
    te.setPlainText("\n".join("plain" if r is None else f"{CHECK_EMPTY}\u00a0item {i}" for i, r in enumerate(rows)))
    for i, r in enumerate(rows):
        c = QTextCursor(te.document().findBlockByNumber(i)); f = c.blockFormat()
        f.setIndent(r or 0); c.setBlockFormat(f)
    pump()
def indents():
    return [te._check_indent(i) for i in range(te.document().blockCount())]

N = 300
fill([0] + [1] * N)
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c); pump()
looked = []
plain = NoteTextEdit._check_indent
NoteTextEdit._check_indent = lambda self, bn: (looked.append(bn), plain(self, bn))[1]
QTest.keyClick(te, Qt.Key.Key_Backspace); pump()
NoteTextEdit._check_indent = plain
check("setup: the letter is gone", te.document().lastBlock().text().endswith("item 30"), te.document().lastBlock().text())
check("one Backspace looks at each line a few times, not at all of them for each",
      0 < len(looked) < 20 * N, len(looked))
check("nothing moved", indents() == [0] + [1] * N)

# The same lines are promoted as by the rule: an item whose run of checklist lines
# above holds no smaller indent has no parent; it moves one left with its sub-items.
def expected(rows):
    rows = list(rows)
    def parent(i):
        for j in range(i - 1, -1, -1):
            if rows[j] is None: return None
            if rows[j] < rows[i]: return j
    for _ in range(7):
        orphans = [i for i, r in enumerate(rows) if r and parent(i) is None]
        if not orphans: break
        shift = set(orphans)
        for o in orphans:
            for j in range(o + 1, len(rows)):
                if rows[j] is None or rows[j] <= rows[o]: break
                shift.add(j)
        for i in shift: rows[i] -= 1
    return rows
R = random.Random(152); bad = []; moved = 0
for _ in range(150):
    rows = [None if R.random() < .12 else R.randint(0, 5) for _ in range(R.randint(1, 14))]
    fill(rows); te._promote_orphans()
    if indents() != expected(rows): bad.append((rows, indents(), expected(rows)))
    moved += expected(rows) != rows
check("150 random lists are promoted by the rule", not bad, bad[:1])
check("…and most of them had something to promote", moved > 75, moved)

# A cell's edge cuts the run: a line is no sub-item of one in the cell before.
def box(t): return f'<a href="{CHECK_HREF}">{CHECK_EMPTY}</a>&nbsp;{t}'
te.setHtml(f"<table><tr><td>{box('in')}</td><td>{box('next')}</td></tr></table>"); pump()
last = next(i for i in range(te.document().blockCount()) if te.document().findBlockByNumber(i).text().endswith("next"))
c = QTextCursor(te.document().findBlockByNumber(last)); f = c.blockFormat(); f.setIndent(1); c.setBlockFormat(f)
check("setup: an indented item, first in its cell", te._check_indent(last) == 1 and te._table_edge_above(last), (last, indents()))
te._promote_orphans()
check("…has no parent in the cell before, so it is promoted", te._check_indent(last) == 0, indents())

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
