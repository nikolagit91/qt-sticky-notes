"""Where a new note opens (review 2026-12 T53): in the middle of the work area,
each next one 30 px further right and down, the eleventh back in the middle —
and always wholly on the screen, also a small one.

The work area doesn't start at 0,0 (dock on the left, panel on top), so a
position reckoned without its origin shows.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_newpos_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtCore import QRect
from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False

class Screen:
    def __init__(self, *r): self.r = QRect(*r)
    def availableGeometry(self): return QRect(self.r)

def places(area, count, w, h):
    """Top-left corners of `count` new notes on an empty desktop."""
    for n in app.notes.values(): n.stop_timers(); n.hide()
    app.notes.clear()
    app.primaryScreen = lambda: Screen(*area)
    # the real (offscreen) screen is another one; what is tested is the first place
    app._ensure_on_screen = lambda widget: None
    out = [app.create_new_note(width=w, height=h).geometry().getRect() for _ in range(count)]
    return out

# ── the user's own screen: 66,32 … 2560,1440 ─────────────────────────────────
got = places((66, 32, 2494, 1408), 11, 440, 300)
x, y = got[0][:2]
check("the size asked for", got[0][2:] == (440, 300), got[0])
check("the first one is in the middle: as much room left as right, above as below",
      abs((x - 66) - (2560 - x - 440)) <= 2 and abs((y - 32) - (1440 - y - 300)) <= 2, got[0])
check("each next one 30 px right and 30 px down",
      [g[:2] for g in got[:10]] == [(x + 30 * i, y + 30 * i) for i in range(10)], [g[:2] for g in got[:10]])
check("the eleventh is in the middle again", got[10] == got[0], got[10])

# ── a small screen: the cascade stops at its edge ────────────────────────────
area = (100, 50, 700, 500)                                     # right edge 800, bottom 550
got = places(area, 10, 440, 300)
check("small screen: every one wholly on it",
      all(g[0] >= 100 and g[1] >= 50 and g[0] + 440 <= 800 and g[1] + 300 <= 550 for g in got), got)
check("…the last one at its right and bottom edge", got[9][0] >= 800 - 440 - 1 and got[9][1] >= 550 - 300 - 1, got[9])

got = places(area, 1, 900, 600)
check("larger than the screen: its top-left corner (the header) stays on it", got[0][:2] == (100, 50), got)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
