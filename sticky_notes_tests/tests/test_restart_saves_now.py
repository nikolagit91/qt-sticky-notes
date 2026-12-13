"""Guard (review 2026-12 K-160): Restart (Settings → "Restart now") must write
the notes to disk BEFORE the app quits, exactly like Quit does.

Before: restart() called save_notes(), which only SCHEDULES a save one second
later, and then quit() — the event loop ended before the save ran, so text
typed in the last ~1.6 s was lost. Quit was fine (quit_app saves right away).
Real input: the text is typed with key clicks; the relaunch is intercepted.
"""
import sys, os, json, tempfile, atexit, shutil, subprocess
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

relaunched = []
_real_popen = subprocess.Popen
def _popen(args, *a, **k):
    if isinstance(args, list) and args[:2] == ["sh", "-c"]:   # the relaunch watcher
        relaunched.append(args); return None                   # never start a second app
    return _real_popen(args, *a, **k)                          # ctypes' ldconfig etc.
subprocess.Popen = _popen

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import QTimer
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE, TRASH_FILE, ARCHIVE_FILE

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
note = next(iter(app.notes.values()))
gone = app.create_new_note()
gone.text_edit.setPlainText("u smece")
kept = app.create_new_note()
kept.text_edit.setPlainText("u arhivu")
# two more that stay on screen: Restart must end the app with SEVERAL visible
# notes in ONE go, none of them hidden (O-51 regression — Qt's quit() asks every
# visible window to close; with one visible note it quits regardless)
stay = [app.create_new_note(), app.create_new_note()]

def act():
    app.move_note_to_trash(gone.note_id)
    app.archive_note(kept.note_id)
    note.text_edit.setFocus()
    QTest.keyClicks(note.text_edit, "IZMJENA")          # real typing
    QTimer.singleShot(100, lambda: app.restart(reopen_settings=True))

QTimer.singleShot(300, act)
QTimer.singleShot(15000, lambda: (print("  FAIL   petlja nije zavrsila"), os._exit(1)))
app.exec()

data = json.load(open(DATA_FILE, encoding="utf-8"))
check("K-160: utipkano 100 ms prije Restarta je na disku",
      any("IZMJENA" in d.get("content", "") for d in data))
check("K-160: relaunch je zatrazen (Restart i dalje radi)", len(relaunched) == 1)
check("O-51 regresija: Restart s 3 vidljive biljeske nije sakrio nijednu",
      len(data) == 3 and not any(d.get("hidden") for d in data)
      and not any(n._hidden for n in [note] + stay))
trash = json.load(open(TRASH_FILE, encoding="utf-8"))
arch = json.load(open(ARCHIVE_FILE, encoding="utf-8"))
check("K-160: smece i arhiva na disku", any(d["id"] == gone.note_id for d in trash)
      and any(d["id"] == kept.note_id for d in arch))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
