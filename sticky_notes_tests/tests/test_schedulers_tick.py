"""Guard (review 2026-12 T18): the reminder and auto-theme schedulers TICK on
their own — no test may call _tick() by hand here.

Every other scheduler test drives _tick() directly, so with the poll timer
never started (or never connected) a reminder would never fire and the auto
theme would never switch — and the whole suite stayed green (mutants survived).
- reminders: a reminder that came due while the app was closed fires on the
  startup check; a new one fires from the poll timer;
- auto theme: crossing a boundary switches the theme from the poll timer.
The poll periods (15 s / 60 s) are shortened with setInterval, which keeps a
running timer running and never starts a stopped one.
"""
import sys, os, json, time, tempfile, atexit, shutil
from datetime import datetime, timedelta
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
D = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(D, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def hhmm(dt): return dt.strftime("%H:%M")
now = datetime.now()
# On disk before start: a reminder that came due while the app was closed, and
# auto theme with "now" inside the dark period.
json.dump([{"id": "due", "content": "propusteni podsjetnik", "geometry": [100, 100, 300, 200],
            "reminder": time.time() - 60}], open(os.path.join(D, "notes.json"), "w"))
json.dump({"theme": "auto", "theme_dark_start": hhmm(now - timedelta(hours=1)),
           "theme_dark_end": hhmm(now + timedelta(hours=1))},
          open(os.path.join(D, "settings.json"), "w"))

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import QEventLoop, QTimer
import sticky_notes.reminders as rem
import sticky_notes.notify as notify
rem._play_alarm_sound = lambda: None
fired = []
notify.Notifier.send = lambda self, summary, body, *a, **k: (fired.append(body), 1)[1]
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()

# ── reminders ────────────────────────────────────────────────────────────────
check("podsjetnik jos nije okinuo odmah pri pokretanju (pricekaj prozore)", fired == [])
pump(rem._STARTUP_DELAY_MS + 1000)
check("T18: propusteni podsjetnik okine na provjeri pri pokretanju", fired == ["propusteni podsjetnik"])

check("T18: timer podsjetnika radi (15 s)",
      app._reminders._timer.isActive() and app._reminders._timer.interval() == rem._TICK_MS)
app._reminders._timer.setInterval(100)
n = app.create_new_note(); n.text_edit.setPlainText("novi podsjetnik")
n.set_reminder(time.time() + 0.3)
pump(1200)
check("T18: novi podsjetnik okine sam od sebe (timer)", "novi podsjetnik" in fired)

# ── auto theme ───────────────────────────────────────────────────────────────
check("auto tema: rodjena tamna (sad je u tamnom razdoblju)", app._theme == "dark")
ts = app._theme_scheduler
check("T18: timer auto teme radi (60 s)", ts._timer.isActive() and ts._timer.interval() == 60_000)
# move the boundary: the dark period now starts in an hour → light from now on
app._theme_dark_start = hhmm(now + timedelta(hours=1))
app._theme_dark_end = hhmm(now + timedelta(hours=2))
ts._timer.setInterval(100)
pump(800)
check("T18: auto tema sama prijede granicu (timer)", app._theme == "light")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
