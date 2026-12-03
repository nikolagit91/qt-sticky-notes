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


# Review 2026-11 K-92: changing the auto-theme schedule in Settings can flip the
# theme NOW; the live retheme rebuilds Settings' content, which used to delete
# the time field under the user's fingers — the next arrow press went nowhere.
# Keys here go to whatever the dialog has focused at that moment, like a real
# keyboard does.

from datetime import datetime
from PyQt6.QtWidgets import QApplication, QTimeEdit
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt
from PyQt6 import sip

sched = app._theme_scheduler
sched._now = lambda: datetime(2026, 12, 1, 21, 30)
app._theme_dark_start = "20:00"; app._theme_dark_end = "07:00"
app._set_theme_mode("auto")
sched._tick()
check("21:30, 20:00-07:00 -> dark", app._theme == "dark")

def pump():
    for _ in range(5):
        QApplication.processEvents()

app.show_settings(); pump()
dlg = [w for w in app._open_windows if w.windowTitle() == "Settings"][0]

def press(key):
    w = dlg.focusWidget()
    if w is None or sip.isdeleted(w):
        return False
    QTest.keyClick(w, key); pump()
    return True

te = dlg.findChildren(QTimeEdit)[0]          # „Dark from”
te.setFocus(); te.setCurrentSection(QTimeEdit.Section.HourSection)

print("„Dark from” 20:00 -> tri puta strelica gore (22:00 prebaci temu)")
lost = [not press(Qt.Key.Key_Up) for _ in range(3)]
check("nijedna strelica nije izgubljena", not any(lost))
check("početak je 23:00", app._theme_dark_start == "23:00")
check("tema prebačena na light (21:30 < 23:00)", app._theme == "light")
fw = dlg.focusWidget()
check("fokus je opet u polju „Dark from”",
      isinstance(fw, QTimeEdit) and not sip.isdeleted(fw) and fw.time().toString("HH:mm") == "23:00")
check("…i na odjeljku sata",
      isinstance(fw, QTimeEdit) and fw.currentSection() == QTimeEdit.Section.HourSection)

print("„until” 07:00 -> strelica gore na minutama (tema se ne mijenja)")
edits = dlg.findChildren(QTimeEdit)
edits[1].setFocus(); edits[1].setCurrentSection(QTimeEdit.Section.MinuteSection)
press(Qt.Key.Key_Up)
check("kraj 07:01, fokus u „until” na minutama",
      app._theme_dark_end == "07:01" and dlg.focusWidget() is edits[1]
      and edits[1].currentSection() == QTimeEdit.Section.MinuteSection)

# The schedule is a time of day, so it wraps like a clock: hour 23 -> 00 and back
# (Qt's default stopped dead at 23; user report 2026-12-01). Only the focused
# section wraps — 59 minutes -> 00 leaves the hour alone.
print("„Dark from” 23:00 -> gore -> dolje, pa minute 59 -> gore")
fw = dlg.findChild(QTimeEdit, "theme_dark_start")
fw.setFocus(); fw.setCurrentSection(QTimeEdit.Section.HourSection)
press(Qt.Key.Key_Up)
check("sati 23 -> 00", app._theme_dark_start == "00:00")
press(Qt.Key.Key_Down)
check("sati 00 -> 23", app._theme_dark_start == "23:00")
fw = dlg.findChild(QTimeEdit, "theme_dark_end")
fw.setFocus(); fw.setTime(fw.time().fromString("07:59", "HH:mm")); pump()
fw = dlg.findChild(QTimeEdit, "theme_dark_end")
fw.setFocus(); fw.setCurrentSection(QTimeEdit.Section.MinuteSection)
press(Qt.Key.Key_Up)
check("minute 59 -> 00, sat ostaje 07", app._theme_dark_end == "07:00")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
