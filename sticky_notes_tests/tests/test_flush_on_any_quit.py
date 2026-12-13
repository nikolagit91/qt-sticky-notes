"""Guard (review 2026-12 O-66): EVERY way out of the event loop writes what is
still only scheduled — not just the app's own Quit/Restart/SIGTERM.

Measured at a real GNOME logout (O-63, p1/o63/o63.log): the session manager's
XSMP "die" makes Qt call quit() itself — closeEvent, aboutToQuit, exit — and
quit_app (with its _flush_to_disk) never runs. Typing within ~1.6 s and a
settings change within 250 ms were then lost (a note moved to Trash is written
at once — checked here only as a guard).
Path: real key clicks into a note and on the Settings slider, a note moved to
Trash, then a bare app.quit() inside the running loop — what Qt does at logout.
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

from PyQt6.QtWidgets import QMessageBox, QDialog, QSlider
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE, TRASH_FILE, SETTINGS_FILE

def read(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return None

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
note = next(iter(app.notes.values()))
gone = app.create_new_note()
gone.text_edit.setPlainText("u smece")

def act():
    app.show_settings()
    dlg = [w for w in app._open_windows if isinstance(w, QDialog)][-1]
    sl = next(s for s in dlg.findChildren(QSlider) if (s.minimum(), s.maximum()) == (40, 100))
    sl.setFocus()
    QTest.keyClick(sl, Qt.Key.Key_Left)                 # 100 → 99, debounced 250 ms
    app.move_note_to_trash(gone.note_id)
    note.text_edit.setFocus()
    QTest.keyClicks(note.text_edit, "PRIJE-ODJAVE")     # real typing, save debounced
    app.quit()                                          # what Qt does on XSMP "die"

QTimer.singleShot(1500, act)
QTimer.singleShot(8000, lambda: app.exit(7))
rc = app.exec()

check("goli quit() zavrsi petlju", rc == 0)
data = read(DATA_FILE) or []
check("O-66: utipkano neposredno prije izlaza je na disku",
      any("PRIJE-ODJAVE" in d.get("content", "") for d in data))
check("O-66: bilješka bačena u smeće neposredno prije izlaza je u smeću",
      any(d.get("id") == gone.note_id for d in (read(TRASH_FILE) or []))
      and not any(d.get("id") == gone.note_id for d in data))
check("O-66: neprozirnost promijenjena neposredno prije izlaza je spremljena",
      (read(SETTINGS_FILE) or {}).get("note_opacity") == 99)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
