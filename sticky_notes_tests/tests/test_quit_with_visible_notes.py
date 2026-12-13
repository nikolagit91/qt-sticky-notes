"""Guard (review 2026-12 O-51 regression, found by the user on GNOME
2026-12-11): ONE Quit ends the app with several notes on screen, and no note
comes back hidden.

Qt 6's quit() first asks every visible window to close and gives up if one
refuses. The O-51 closeEvent refused every close (Alt+F4 = ✕: hide, save), so
each Quit/Restart/SIGTERM hid one note, saved it hidden and stayed running —
it took as many Quits as there were notes, and they all started hidden.
A WM close (Alt+F4) is spontaneous, quit()'s close is not (measured on real
xcb: probe_close_origin_xcb.py) — only the former is the user's ✕.
Before this test the Quit paths were only tested with ONE visible note, the
one case where Qt quits anyway — which hid the regression.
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
from PyQt6.QtCore import QTimer
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
app.create_new_note(); app.create_new_note()
notes = list(app.notes.values())

quits = []
def act():
    check("priprema: 3 biljeske vidljive", len(notes) == 3 and all(n.isVisible() for n in notes))
    notes[1].text_edit.setFocus()
    QTest.keyClicks(notes[1].text_edit, "PRIJE-QUITA")     # real typing
    quits.append(1)
    app.quit_app()                                          # ONE Quit, as from the tray

QTimer.singleShot(1500, act)
# exit() (not quit()) ends the loop without asking windows: rc 7 = Quit did not end it
QTimer.singleShot(5000, lambda: app.exit(7))
rc = app.exec()

check("jedan Quit zavrsi aplikaciju s 3 vidljive biljeske", rc == 0 and len(quits) == 1)
check("Quit nije sakrio nijednu biljesku (_hidden)", not any(n._hidden for n in notes))
data = json.load(open(DATA_FILE, encoding="utf-8"))
check("na disku nijedna biljeska nije spremljena kao skrivena",
      len(data) == 3 and not any(d.get("hidden") for d in data))
check("utipkano prije Quita je na disku", any("PRIJE-QUITA" in d.get("content", "") for d in data))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
