"""Snapping uses the screen the note is ON, and only notes the user can see
(review 2026-12 K-267, O-133, T52).

K-267: plugging a monitor back in, GNOME returns a note to it, but Qt's
self.screen() still names the first screen; 150 ms later the snap clamped the
note onto that one. Measured with two virtual monitors in a real Mutter: the
note ended at the first screen's right edge, a little higher every time.
app.screenAt(position) was right all along. The header's arrow keys used the
same stale screen.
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

a.setGeometry(1900, 160, 440, 300)
def arrow(key):
    a.header.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)); a._snap_timer.stop()
arrow(Qt.Key.Key_Right)
check("arrow key on the second screen moves one step, not to the first", a.pos().x() == 1920, a.x())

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

for n in app.notes.values(): n._snap_timer.stop()
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
