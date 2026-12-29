"""Arrow keys on a note's header move the note (review 2026-12, pass 2, T33 —
NoteHeader.keyPressEvent had no test at all).

Free: 1 px per press, Shift 10 px. Snap to grid on: whole cells from the
grid-aligned position, Shift 5 cells. The note stays on the screen, flush with
its edge — screen.right() is the last pixel, one short of it (O-144). A locked
note does not move, nor does a non-arrow key.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_arrows_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

fails = []
def check(name, got, want):
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}   {name}{'' if ok else f'   got {got}  want {want}'}")
    if not ok: fails.append(name)

from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app._snap_to_grid = app._snap_to_notes = app._snap_size = False

n = app.create_new_note(content="move me")
n.show(); app.processEvents()
h = n.header
scr = n.screen().availableGeometry()
SHIFT, NONE = Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.NoModifier
L, R, U, D = Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down

def at(x, y):
    n.move(x, y); app.processEvents()

def key(k, mod=NONE):
    QTest.keyClick(h, k, mod); app.processEvents()
    return (n.x(), n.y())

# ── free nudging ────────────────────────────────────────────────────────────
at(203, 147)
check("→ moves 1 px right", key(R), (204, 147))
check("← moves 1 px left", key(L), (203, 147))
check("↓ moves 1 px down", key(D), (203, 148))
check("↑ moves 1 px up", key(U), (203, 147))
check("Shift+→ moves 10 px", key(R, SHIFT), (213, 147))
check("Shift+↓ moves 10 px", key(D, SHIFT), (213, 157))
check("a non-arrow key does not move the note", key(Qt.Key.Key_A), (213, 157))

# ── screen edges ────────────────────────────────────────────────────────────
at(scr.left(), scr.top())
check("← at the left edge stays on screen", key(L), (scr.left(), scr.top()))
check("↑ at the top edge stays on screen", key(U), (scr.left(), scr.top()))
rx, by = scr.x() + scr.width() - n.width(), scr.y() + scr.height() - n.height()
at(rx - 3, by - 3)
check("Shift+→ near the right edge stops at it", key(R, SHIFT), (rx, by - 3))
check("Shift+↓ near the bottom edge stops at it", key(D, SHIFT), (rx, by))
check("→ on a note flush with the right edge doesn't move it back", key(R), (rx, by))
check("↓ on one flush with the bottom edge neither", key(D), (rx, by))

# ── snap to grid: whole cells from the aligned position ─────────────────────
app._snap_to_grid = True
app._grid_size = 20
at(203, 153)                    # the axis that moves is aligned to the NEAREST line (O-141)
check("grid: → goes to the next grid line", key(R), (220, 153))
check("grid: ↓ one cell", key(D), (220, 180))
check("grid: Shift+← five cells", key(L, SHIFT), (120, 180))
check("grid: Shift+↑ five cells", key(U, SHIFT), (120, 80))
app._grid_size = 0
at(50, 50)
check("grid size 0 is treated as 1 (no division by zero)", key(R), (51, 50))
app._snap_to_grid = False

# ── locked ──────────────────────────────────────────────────────────────────
at(300, 300)
n.toggle_lock(True); app.processEvents()
check("locked: → does not move the note", key(R), (300, 300))
check("locked: Shift+↓ does not move it", key(D, SHIFT), (300, 300))
n.toggle_lock(False); app.processEvents()
check("unlocked again: → moves it", key(R), (301, 300))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
