"""Guard (review 2026-12 T19): moving or resizing a note writes its geometry to
disk by itself, within about a second.

moveEvent/resizeEvent start the note's save debounce (400/600 ms) — unless the
note is still being built (_initializing). Dropping that start, or inverting
the _initializing check, survived the whole suite: the new position only
reached the disk with some other edit, the 30 s autosave or Quit.
"""
import sys, os, json, tempfile, atexit, shutil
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

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import QEventLoop, QTimer
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
def geo(nid):
    return next(d for d in json.load(open(DATA_FILE, encoding="utf-8")) if d["id"] == nid)["geometry"]

note = next(iter(app.notes.values()))
pump(1500)                                     # startup saves done; nothing pending
check("nista ne ceka spremanje prije pomaka",
      not note._save_timer.isActive() and not app._global_save_timer.isActive())

g = note.geometry()
note.move(g.x() + 37, g.y() + 23)
check("pomak pokrene odgodu spremanja", note._save_timer.isActive())
pump(2000)                                     # 400 ms + 1 s global, far under 30 s autosave
x, y, w, h = geo(note.note_id)
check("T19: novi polozaj na disku", (x, y) == (g.x() + 37, g.y() + 23))

note.resize(g.width() + 41, g.height() + 17)
pump(2200)
x, y, w, h = geo(note.note_id)
check("T19: nova velicina na disku", (w, h) == (g.width() + 41, g.height() + 17))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
