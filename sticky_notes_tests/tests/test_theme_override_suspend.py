import sys, os, json, time, tempfile, atexit, shutil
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
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
QMessageBox.exec        = lambda self, *a, **k: QMessageBox.StandardButton.Ok

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()


# Review 2026-11 K-91: a tray "Toggle theme" in auto mode lasts only until the
# next schedule boundary — also when the machine sleeps across BOTH boundaries
# (the schedule verdict is then the same before and after the sleep, so a
# "verdict changed between ticks" check never sees the boundary).

from datetime import datetime

sched = app._theme_scheduler
def at(d, h, m):
    sched._now = lambda: datetime(2026, 12, d, h, m)

app._theme_dark_start = "20:00"; app._theme_dark_end = "07:00"
app._set_theme_mode("auto")

print("Suspend 18:00 -> 09:00 sutradan (prijeđe 20:00 i 07:00)")
at(1, 13, 0); sched._tick()
check("13:00 auto = light", app._theme == "light")
app._toggle_theme()
check("Toggle -> dark (override)", app._theme == "dark" and app._theme_override == "dark")
at(1, 18, 0); sched._tick()
check("18:00 override još drži", app._theme == "dark")
at(2, 9, 0); sched._tick()
check("09:00 sutradan: override istekao", app._theme_override is None)
check("09:00 sutradan: tema po rasporedu (light)", app._theme == "light")

print("Suspend 24 h unutar tamnog perioda (21:00 -> 21:00)")
at(2, 21, 0); sched._tick()
check("21:00 auto = dark", app._theme == "dark")
app._toggle_theme()
check("Toggle -> light", app._theme == "light")
at(2, 23, 0); sched._tick()
check("23:00 override još drži (ista noć)", app._theme == "light")
at(3, 21, 0); sched._tick()
check("21:00 sutradan: override istekao, dark", app._theme == "dark" and app._theme_override is None)

print("Bez suspenda: override traje točno do granice")
at(3, 12, 0); sched._tick()
app._toggle_theme()                    # light -> dark do 20:00
at(3, 19, 59); sched._tick()
check("19:59 još dark (override)", app._theme == "dark")
at(3, 20, 0); sched._tick()
check("20:00 override očišćen, raspored dark", app._theme_override is None and app._theme == "dark")
at(4, 7, 0); sched._tick()
check("07:00 light po rasporedu", app._theme == "light")

print("K-97: override, pa „Dark from” pomaknut KASNIJE u Settingsu (verdikt isti)")
# The override must follow the NEW next boundary — K-91 froze the old one, so
# the theme flipped to light at 20:00 and back to dark at 22:00.
from PyQt6.QtWidgets import QApplication, QTimeEdit
from PyQt6.QtCore import QTime
def pump():
    for _ in range(5):
        QApplication.processEvents()
at(5, 13, 0); sched._tick()
check("13:00 light po rasporedu", app._theme == "light")
app._toggle_theme()
check("Toggle -> dark", app._theme == "dark")
at(5, 14, 0)
app.show_settings(); pump()
dlg = [w for w in app._open_windows if w.windowTitle() == "Settings"][0]
dlg.findChild(QTimeEdit, "theme_dark_start").setTime(QTime(22, 0)); pump()
check("početak spremljen kao 22:00", app._theme_dark_start == "22:00")
check("14:00 override i dalje dark", app._theme == "dark")
at(5, 20, 0); sched._tick()
check("20:00 (više nije granica) -> i dalje dark", app._theme == "dark")
at(5, 21, 59); sched._tick()
check("21:59 -> i dalje dark", app._theme == "dark")
at(5, 22, 0); sched._tick()
check("22:00 nova granica: override istekao, dark po rasporedu",
      app._theme_override is None and app._theme == "dark")
dlg.close(); pump()

print("next_boundary (čista logika)")
from sticky_notes.theme_schedule import next_boundary
check("prazan period (08:00=08:00) -> None",
      next_boundary(datetime(2026, 12, 1, 9, 0), "08:00", "08:00") is None)
check("13:00 -> 20:00 isti dan",
      next_boundary(datetime(2026, 12, 1, 13, 0), "20:00", "07:00") == datetime(2026, 12, 1, 20, 0))
check("21:00 -> 07:00 sutra",
      next_boundary(datetime(2026, 12, 1, 21, 0), "20:00", "07:00") == datetime(2026, 12, 2, 7, 0))
check("točno na granici 20:00:00 -> iduća je 07:00",
      next_boundary(datetime(2026, 12, 1, 20, 0), "20:00", "07:00") == datetime(2026, 12, 2, 7, 0))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
