"""Guard (review 2026-12 K-182): a note's size from a file is limited.

Nothing limited it: a note saved as 14,000 x 14,000 px (an imported file, a
damaged notes.json) took 836 MB, and did so at every start. Now a side is at
most MAX_NOTE_SIDE; any size a real monitor can hold stays as it is.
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
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

BIG = [100, 120, 14000, 13000]
json.dump([{"id": "golema", "content": "a", "geometry": BIG},
           {"id": "obicna", "content": "b", "geometry": [100, 120, 640, 480]},
           {"id": "siroka", "content": "c", "geometry": [0, 0, 5120, 1440]}],
          open(os.path.join(_DATA, "notes.json"), "w"))
from PyQt6.QtWidgets import QFileDialog, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
# Never draw the huge window on the old code: only its geometry matters here.
from sticky_notes.note import StickyNote
StickyNote.show = lambda self: None
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import MAX_NOTE_SIDE

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
size = lambda n: (n.width(), n.height())
check("the limit holds the widest real monitors", MAX_NOTE_SIDE >= 5120)
check("K-182: notes.json — both sides limited", size(app.notes["golema"]) == (MAX_NOTE_SIDE, MAX_NOTE_SIDE),
      size(app.notes["golema"]))
check("…its position stays", (app.notes["golema"].x(), app.notes["golema"].y()) == (100, 120))
check("an ordinary note is untouched", app.notes["obicna"].geometry().getRect() == (100, 120, 640, 480))
check("a note as wide as a 5K monitor is untouched", size(app.notes["siroka"]) == (5120, 1440))

path = os.path.join(_SB, "u.json")
json.dump([{"content": "x", "geometry": BIG}, {"content": "y", "geometry": [0, 0, 10**9, 10**9]}], open(path, "w"))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, ""))
before = set(app.notes)
app._import_notes(None)
new = [app.notes[i] for i in app.notes if i not in before]
check("K-182: import — limited too, and both notes arrive",
      [size(n) for n in new] == [(MAX_NOTE_SIDE, MAX_NOTE_SIDE)] * 2, [size(n) for n in new])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
