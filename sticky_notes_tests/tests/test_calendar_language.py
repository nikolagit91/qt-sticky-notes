"""K-110: the reminder dialog's calendar (the ▾ next to the date) named months
and weekdays in the SYSTEM's language and began the week on the system's day —
measured: a German UI on a system with LC_TIME=hr_HR read "prosinac · pon uto
sri", on a plain en_US system every language read "December · Sun Mon…".
Qt takes those from its default QLocale, which the app never set.

Real path: system locale Croatian, app language German; open the note's
reminder dialog and read its calendar."""
import sys, os, tempfile, atexit, shutil, json
_SB = tempfile.mkdtemp(prefix="sn_cal_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["LC_ALL"] = "hr_HR.UTF-8"     # the SYSTEM speaks Croatian (Qt reads the name)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
with open(os.path.join(_DATA, "settings.json"), "w") as fh:
    json.dump({"language": "de"}, fh)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtCore import Qt, QLocale
from PyQt6.QtWidgets import QMessageBox, QDateEdit
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
check("precondition: the system locale is Croatian",
      QLocale.system().name() == "hr_HR", QLocale.system().name())

note = next(iter(app.notes.values()), None) or app.create_new_note()
note._open_reminder_dialog()
cal = note._reminder_dlg.findChild(QDateEdit).calendarWidget()
month = cal.locale().standaloneMonthName(12)
check("calendar month name is German", month == "Dezember", month)
day = cal.locale().dayName(1, QLocale.FormatType.ShortFormat)
check("calendar weekday name is German", day.startswith("Mo"), day)
check("German week starts on Monday", cal.firstDayOfWeek() == Qt.DayOfWeek.Monday,
      str(cal.firstDayOfWeek()))

print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAIL'}")
sys.exit(1 if fails else 0)
