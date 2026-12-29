"""Calling up a Manager that is already open leaves it where it is (review
2026-12 O-135, O-140).

show_manager() centred it every time. GNOME answers a move of a maximized window
by un-maximizing it at its present size, so it stayed as large as the screen and
the size it had before was lost; one on half the screen (Super+Left) jumped to
the middle and hung below the screen (both measured in a real Mutter). Qt can't
tell the second case, and there is no window manager here, so the guard is: an
open Manager is not moved at all, only one that is being opened.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_mgrmax_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtCore import Qt
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
def pump():
    for _ in range(20): app.processEvents()

app.show_manager(); pump()
m = app._manager
moves = []
_move = m.move
m.move = lambda *a: (moves.append(a), _move(*a))

s = app.primaryScreen().availableGeometry(); centre = m.pos()
check("it opens in the centre", (centre.x(), centre.y()) ==
      (s.center().x() - m.width() // 2, s.center().y() - m.height() // 2), centre)
_move(centre.x() + 50, centre.y() + 30); put = m.pos(); moves.clear()
app.show_manager(); pump()
check("an open one stays where the user put it", m.pos() == put and moves == [], (m.pos(), moves))
_move(s.right() + 500, s.bottom() + 500); moves.clear()
app.show_manager(); pump()
check("…unless no screen shows it any more", s.contains(m.pos()) and s.contains(m.geometry().center()), m.geometry().getRect())

m.showMaximized(); pump(); moves.clear(); big = m.geometry()
app.show_manager(); pump()
check("a maximized one is not moved", moves == [] and m.geometry() == big, moves)
check("…and stays maximized", m.isMaximized() and m.isVisible())

# On GNOME Qt says only "minimized" of a maximized window in the dock.
m.setWindowState(Qt.WindowState.WindowMinimized); pump(); moves.clear()
app.show_manager(); pump()
check("…also when it comes back from the dock", moves == [], moves)

m.showNormal(); pump(); m.close(); pump()
app.show_manager(); pump(); m = app._manager
check("restored and closed, it opens in the centre again", m.isVisible() and m.pos() == centre, (m.pos(), centre))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
