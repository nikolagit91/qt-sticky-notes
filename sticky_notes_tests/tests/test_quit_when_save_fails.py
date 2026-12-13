"""Guard (review 2026-12 O-67, user: „O-67 da”): Quit / Restart while the notes
can't be written asks before closing; logout / SIGTERM never asks.

K-118 warns once that the latest changes "exist only in the open notes, so do
not quit the app" — but Quit and Restart didn't look: they closed without a
word and everything since the first failure was lost. A failure that started
on the quit's own save left a warning that was never seen.
Real condition: chmod 555 on the data folder (as test_save_failure_warns), real
typing; only the answer to the question box is scripted.
"""
import sys, os, signal, subprocess, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
atexit.register(lambda: (os.chmod(_DATA, 0o755), shutil.rmtree(_SB, ignore_errors=True)))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

relaunched = []
_real_popen = subprocess.Popen
def _popen(args, *a, **k):
    if isinstance(args, list) and args[:2] == ["sh", "-c"]:   # the relaunch watcher
        relaunched.append(args); return None
    return _real_popen(args, *a, **k)
subprocess.Popen = _popen

from PyQt6.QtWidgets import QMessageBox
asked = []            # texts of the boxes that were exec()'d
answer = [QMessageBox.StandardButton.No]
def _exec(self, *a, **k):
    asked.append(self.text())
    return answer[0]
QMessageBox.exec = _exec
from PyQt6.QtCore import QTimer
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
note = next(iter(app.notes.values()))
state = {}

def failing_writes():
    os.chmod(_DATA, 0o555)                          # nothing can be written now
    note.text_edit.setFocus()
    QTest.keyClicks(note.text_edit, "NESPREMLJENO")
    app.quit_app()                                  # tray Quit → asked, answer No
    state["after_quit_no"] = len(asked)
    app.restart(reopen_settings=True)               # Settings "Restart now" → asked, No
    state["after_restart_no"] = len(asked)
    QTimer.singleShot(300, lambda: os.kill(os.getpid(), signal.SIGTERM))   # logout / kill

QTimer.singleShot(1500, failing_writes)
tick = QTimer(); tick.timeout.connect(lambda: None); tick.start(50)   # Python signal handler runs (O-40)
QTimer.singleShot(8000, lambda: app.exit(7))
rc = app.exec()

check("Quit dok spremanje ne uspijeva PITA", state.get("after_quit_no") == 1)
check("pitanje kaže da promjene nisu spremljene",
      bool(asked) and "could not be saved" in asked[0])
check("„Ne” na Quit: aplikacija ostaje (Restart je zatim još radio)", state.get("after_restart_no") == 2)
check("Restart dok spremanje ne uspijeva PITA, „Ne” = bez ponovnog pokretanja",
      state.get("after_restart_no") == 2 and relaunched == [])
check("SIGTERM (odjava/kill) ne pita i završi petlju", rc == 0 and len(asked) == 2)

# Writes still failing, the answer is Yes this time: Quit closes.
answer[0] = QMessageBox.StandardButton.Yes
QTimer.singleShot(300, app.quit_app)
QTimer.singleShot(5000, lambda: app.exit(7))
rc2 = app.exec()
check("„Da” na pitanje: Quit zatvara aplikaciju", rc2 == 0 and len(asked) == 3)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
