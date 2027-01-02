"""T76 (review 2026-12, pass 9): opened from a note near the screen's right or
bottom edge, the list-style picker moves left / opens above the button instead
of running off the screen. No test covered either branch."""
import sys, os, tempfile, atexit, shutil, json
_SB = tempfile.mkdtemp(prefix="sn_bpscr_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
with open(os.path.join(_DATA, "settings.json"), "w") as fh:
    json.dump({"language": "en"}, fh)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtCore import QRect
from PyQt6.QtWidgets import QMessageBox, QDialog, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + str(detail)) if detail != "" and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
n = app.create_new_note("x")
n.setGeometry(100, 100, 400, 300); n.show(); QApplication.processEvents()

opened = []
def fake_exec(self):
    opened.append(self.geometry()); return QDialog.DialogCode.Rejected
QDialog.exec = fake_exec

btn = n.btn_bullet
top, below = btn.mapToGlobal(btn.rect().topLeft()), btn.mapToGlobal(btn.rect().bottomLeft())
def pick(right, bottom):
    """The picker's place when the work area ends at right / bottom."""
    area = QRect(0, 0, right + 1, bottom + 1)
    n._work_area = lambda: area
    opened.clear(); n._open_bullet_picker()
    return opened[0]

g = pick(3000, 3000)
check("room on all sides: right under the button", (g.x(), g.y()) == (below.x(), below.y()), g)
right = below.x() + g.width() - 20
r = pick(right, 3000)
check("near the right edge: whole picker on the screen", r.x() + r.width() <= right + 1 and r.y() == below.y(), r)
bottom = below.y() + g.height() - 20
b = pick(3000, bottom)
check("near the bottom edge: opens above the button", b.y() + b.height() == top.y() and b.x() == below.x(), b)
c = pick(right, bottom)
check("in the corner: both", c.x() + c.width() <= right + 1 and c.y() + c.height() == top.y(), c)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
