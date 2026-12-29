"""Snapping uses the screen the note is ON, and only notes the user can see
(review 2026-12 K-267, O-133, T52).

K-267: plugging a monitor back in, GNOME returns a note to it, but Qt's
self.screen() still names the first screen; 150 ms later the snap clamped the
note onto that one. Measured with two virtual monitors in a real Mutter: the
note ended at the first screen's right edge, a little higher every time.
app.screenAt(position) was right all along. The header's arrow keys used the
same stale screen.
K-269: "Snap size" rounded the smallest note (240x168) to 240x160 and the edges
were reckoned with that, while Qt kept 168: dropped at the bottom it hung 8 px
below the screen (with a coarser grid more, and to the right as well).
K-270: rounded UP, a note about as large as the screen became larger than it.
K-271: a note maximized with Alt+F10 was rounded too; GNOME answers a resize of a
maximized window by un-maximizing it, so the size it had before was lost.
K-272: a note at the top edge couldn't be stretched to the bottom one: the height
was rounded to the grid, 8 px short, and only moving closes such a gap (user report).
O-133: with "Snap to other notes" a note grabbed edges of notes on another
workspace, which nobody sees (isVisible() stays True there).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_snapscr_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QApplication
from PyQt6.QtCore import Qt, QRect, QEvent, QPointF
from PyQt6.QtGui import QKeyEvent
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes import x11
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote
app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()): e.hide()
app.notes.clear()

class Screen:
    def __init__(self, *r): self.r = QRect(*r)
    def availableGeometry(self): return QRect(self.r)
LEFT, RIGHT = Screen(0, 32, 1600, 868), Screen(1600, 32, 1280, 768)
def screen_at(p):
    return next((s for s in (LEFT, RIGHT) if s.r.contains(p)), None)
app.screenAt = screen_at

def modes(grid=False, notes=False, size=False):
    app._snap_to_grid, app._snap_to_notes, app._snap_size, app._grid_size = grid, notes, size, 20

def make(i, *geo):
    n = StickyNote(app, i, {"id": i, "geometry": list(geo)})
    app.notes[i] = n; n.show(); n.setGeometry(*geo)
    n.screen = lambda: LEFT                     # what Qt still said after the replug
    n._snap_timer.stop()
    return n
def snap(n, *geo):
    n.setGeometry(*geo); n._snap_timer.stop(); n._apply_snap(); n._snap_timer.stop()
    return n.geometry().getRect()

# ── K-267: the second screen ─────────────────────────────────────────────────
modes(grid=True)
a = make("a", 1904, 166, 440, 300)
check("a note returned to the second screen stays there", snap(a, 1904, 166, 440, 300) == (1900, 160, 440, 300), a.geometry().getRect())
check("the second screen's own left edge grabs", snap(a, 1607, 166, 440, 300)[0] == 1600, a.x())
check("…and its right edge", snap(a, 2433, 166, 440, 300)[0] == 2880 - 440, a.x())
check("half off the second screen → clamped to THAT screen", snap(a, 2620, 620, 440, 300) == (2440, 500, 440, 300), a.geometry().getRect())
check("on the first screen it still clamps to the first", snap(a, -100, 5, 440, 300)[:2] == (0, 32), a.geometry().getRect())
check("centre on no screen → Qt's own answer, no crash", snap(a, 100, 2000, 440, 300)[1] == 900 - 300, a.geometry().getRect())

# ── K-269: the smallest note stays inside the screen ─────────────────────────
for grid in (20, 50, 100):
    modes(grid=True, size=True); app._grid_size = grid
    low = a.minimumSize(); w, h = low.width(), low.height()
    x, y, w, h = snap(a, 1600 - w, 900 - h, w, h)
    check(f"smallest note in the corner, grid {grid}: flush, not over the edge", (x + w, y + h) == (1600, 900), (x + w, y + h))
    check("…never below the minimum, never rounded up for it", (w, h) == {20: (240, 168), 50: (250, 168), 100: (240, 200)}[grid], (w, h))
    check("…snapping again changes nothing", snap(a, x, y, w, h) == (x, y, w, h), a.geometry().getRect())
modes(grid=True, size=True)
check("a larger note is still rounded to the grid", snap(a, 100, 200, 447, 291)[2:] == (440, 300), a.geometry().getRect())

# ── K-270: rounding up never makes a note stick out ──────────────────────────
fine, LEFT.r = LEFT.r, QRect(66, 32, 1534, 876)          # a dock on the left; no multiple of a grid
def edges(r): return r[0] >= 66 and r[1] >= 32 and r[0] + r[2] <= 1600 and r[1] + r[3] <= 908
for grid in (20, 50, 100):
    app._grid_size = grid
    r = snap(a, 66, 32, 1534, 876)
    check(f"as large as the screen, grid {grid}: stays within it", edges(r), r)
    check("…and doesn't move again", snap(a, *r) == r, a.geometry().getRect())
    r = snap(a, 66, 400, 1530, 200)
    check("…as wide as it: the same", edges(r) and r[3] == 200, r)

# ── K-272: from one edge to the opposite one ─────────────────────────────────
LEFT.r = QRect(66, 32, 2494, 1408); modes(grid=True, size=True)      # the user's own screen
def stretched(name, l, t, r, b, want):
    got = snap(a, l, t, r - l, b - t)
    check(f"{name}", got == want, got)
    check("…and stays so", snap(a, *got) == want, a.geometry().getRect())
stretched("top edge → bottom edge: reaches it", 260, 32, 760, 1440, (260, 32, 500, 1408))
stretched("…let go 9 px before it: too", 260, 32, 760, 1431, (260, 32, 500, 1408))
stretched("…further away: rounded to the grid as before", 260, 32, 760, 1420, (260, 32, 500, 1380))
stretched("left edge → right edge", 66, 200, 2551, 500, (66, 200, 2494, 300))
stretched("corner to corner: the whole work area", 66, 32, 2560, 1440, (66, 32, 2494, 1408))
stretched("not at the top: moved to the bottom, not made taller", 260, 200, 760, 1440, (260, 200, 500, 1240))
modes(grid=True)
stretched("sizes not snapped: the height stays as the user left it", 260, 32, 760, 1435, (260, 32, 500, 1403))
LEFT.r = QRect(66, 32, 1534, 876)

modes(size=True); app._grid_size = 100                   # the size alone, the position is free
r = snap(a, 1043, 551, 557, 357)
check("only the size snaps: a note in the corner doesn't grow over the edge", r == (1043, 551, 557, 357), r)
check("…one with room still grows", snap(a, 300, 200, 557, 357) == (300, 200, 600, 400), a.geometry().getRect())
r = snap(a, 1300, 700, 557, 357)
check("…and one the user put across the edge isn't made smaller", r[2] >= 557 and r[3] >= 357, r)
LEFT.r = fine

# ── K-271: a maximized note is left alone ────────────────────────────────────
modes(grid=True, notes=True, size=True); app._grid_size = 50
a.isMaximized = lambda: True; a.normalGeometry = lambda: QRect(300, 200, 440, 300)
check("maximized: not snapped", snap(a, 0, 32, 1600, 868) == (0, 32, 1600, 868), a.geometry().getRect())
check("…and saved with the size it goes back to", a.get_data()["geometry"] == [300, 200, 440, 300], a.get_data()["geometry"])
del a.isMaximized, a.normalGeometry
check("back again: snapped and saved as it is", snap(a, 303, 204, 440, 300) == (300, 200, 450, 300)
      and a.get_data()["geometry"] == [300, 200, 450, 300], a.geometry().getRect())
modes(grid=True)

a.setGeometry(1900, 160, 440, 300)
def arrow(key):
    a.header.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)); a._snap_timer.stop()
arrow(Qt.Key.Key_Right)
check("arrow key on the second screen moves one step, not to the first", a.pos().x() == 1920, a.x())
# O-141: flush with the top edge (32, no grid line) it dropped to 40 at every step
a.setGeometry(1900, 32, 440, 300); arrow(Qt.Key.Key_Right)
check("a step sideways leaves the height alone", (a.x(), a.y()) == (1920, 32), (a.x(), a.y()))
a.setGeometry(2437, 160, 443, 300); arrow(Qt.Key.Key_Down)
check("…and a step down the other axis", (a.x(), a.y()) == (2437, 180), (a.x(), a.y()))

# the note's own pop-ups open next to it, not on the screen Qt still names
from PyQt6.QtWidgets import QDialog
opened = []
QDialog.exec = lambda self, *x: (opened.append(self.pos().x()), 0)[1]
QDialog.show = lambda self: opened.append(self.pos().x())
a.setGeometry(2000, 200, 440, 300); a._snap_timer.stop()
for name in ("_open_font_picker", "_open_text_color_picker", "_open_bullet_picker", "_open_font_size_entry"):
    opened.clear(); getattr(a, name)()
    check(f"{name[1:]} opens on the note's screen", opened and opened[-1] >= 2000, opened)
del QDialog.show

# ── T52: a locked note never moves by itself ─────────────────────────────────
a.locked = True
check("locked: not snapped", snap(a, 1907, 171, 440, 300) == (1907, 171, 440, 300), a.geometry().getRect())
a.locked = False

# ── snapping to other notes ──────────────────────────────────────────────────
desks = {}
x11.get_desktop = lambda wid: desks.get(wid)
modes(notes=True)
b = make("b", 747, 350, 300, 200); a.setGeometry(300, 200, 440, 300); a._snap_timer.stop()
check("touches the neighbour's edge (740)", snap(b, 747, 450, 300, 200)[0] == 740, b.x())
check("aligns with the neighbour's top (200)", snap(b, 1000, 207, 300, 200)[1] == 200, b.y())
check("ends flush before the neighbour", snap(b, 4, 600, 300, 200)[0] == 0 and snap(b, 14, 600, 280, 200)[0] == 20, b.x())
check("further than the threshold: left alone", snap(b, 760, 450, 300, 200)[:2] == (760, 450), b.geometry().getRect())
check("a note alone doesn't snap to itself", snap(a, 303, 207, 440, 300)[:2] == (303, 207) if not b.hide() else False, a.geometry().getRect())
b.show(); a.setGeometry(300, 200, 440, 300); a._snap_timer.stop()

wa, wb = int(a.winId()), int(b.winId())
desks.update({wa: 1, wb: 0})
check("O-133: a note on another workspace doesn't grab", snap(b, 747, 450, 300, 200)[0] == 747, b.x())
desks.update({wa: 0, wb: 0})
check("…on the same one it does", snap(b, 747, 450, 300, 200)[0] == 740, b.x())
desks.update({wa: x11.ALL_DESKTOPS, wb: 0})
check("…and one shown on all workspaces does", snap(b, 747, 450, 300, 200)[0] == 740, b.x())
desks.update({wa: 1, wb: x11.ALL_DESKTOPS})
check("…so does any, for a note that is itself on all", snap(b, 747, 450, 300, 200)[0] == 740, b.x())
desks.clear()
check("…unknown workspace (off X11): as before", snap(b, 747, 450, 300, 200)[0] == 740, b.x())

# ── the drag: only the left button ends it; the timer fires once ─────────────
class Ev:
    def __init__(self, x, y, btn=Qt.MouseButton.LeftButton): self.p, self.b = QPointF(x, y), btn
    def globalPosition(self): return self.p
    def button(self): return self.b
modes(grid=True); b.setGeometry(1000, 300, 300, 200); b._snap_timer.stop()
b.header.mousePressEvent(Ev(1050, 310)); b.header.mouseMoveEvent(Ev(1057, 310))
b.header.mouseReleaseEvent(Ev(1057, 310, Qt.MouseButton.RightButton))
check("releasing another button doesn't drop the note", b.header._dragging and b.pos().x() == 1007, b.x())
b.header.mouseReleaseEvent(Ev(1057, 310))
check("releasing the left one drops and snaps it", not b.header._dragging and b.pos().x() == 1000, b.x())
check("the snap timer is single-shot", b._snap_timer.isSingleShot())

# K-271: moving a maximized note loses its old size just like resizing it
modes(); big = (0, 32, 1600, 868); b.setGeometry(*big); b._snap_timer.stop()
b.isMaximized = lambda: True; restored = []; b.showNormal = lambda: restored.append(1)
b.header.mousePressEvent(Ev(500, 40)); b.header.mouseMoveEvent(Ev(503, 41))
check("maximized: a click with a shaky hand does nothing", restored == [] and b.geometry().getRect() == big, restored)
b.header.mouseMoveEvent(Ev(530, 60)); b.header.mouseMoveEvent(Ev(560, 90)); b.header.mouseReleaseEvent(Ev(560, 90))
check("…a drag gives it its old size back, once, and doesn't move it",
      restored == [1] and b.geometry().getRect() == big, (restored, b.geometry().getRect()))
b.header.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier)); b._snap_timer.stop()
check("…an arrow key doesn't move it either", b.geometry().getRect() == big, b.geometry().getRect())
del b.isMaximized, b.showNormal

for n in app.notes.values(): n._snap_timer.stop()
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
