"""K-109 (regression of the O-18 fix): in English the reminder dialog read
"Current: 12/3/26 8:09 PM" above the Date field "02.12.2026" and Time "20:09" —
month/day then day.month, 12-hour then 24-hour, in one window. The line and the
fields must write a moment the same way (the app language's), with a
four-digit year (an editable two-digit year would make Qt guess the century).

Real path, app in English: a note has a reminder; open its dialog, put the
reminder's moment into the fields, and compare with the "Current:" line."""
import sys, os, tempfile, atexit, shutil, json, datetime
_SB = tempfile.mkdtemp(prefix="sn_remfmt_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
with open(os.path.join(_DATA, "settings.json"), "w") as fh:
    json.dump({"language": "en"}, fh)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtCore import QDate, QTime
from PyQt6.QtWidgets import QMessageBox, QApplication, QDateEdit, QTimeEdit, QLabel
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import tr, set_language
app = StickyNotesApp(sys.argv[:1])
n = app.create_new_note("x")
# Day 3 of a month and an afternoon hour: day/month order and 12/24 h both show.
d = datetime.date.today() + datetime.timedelta(days=40)
when = datetime.datetime(d.year, d.month, 3, 20, 9)
n.set_reminder(when.timestamp())
QApplication.processEvents()

n._open_reminder_dialog()
dlg = n._reminder_dlg
date_edit, time_edit = dlg.findChild(QDateEdit), dlg.findChild(QTimeEdit)
date_edit.setDate(QDate(when.year, when.month, when.day))
time_edit.setTime(QTime(when.hour, when.minute))
current = next(l.text() for l in dlg.findChildren(QLabel) if l.text().startswith(tr("Current: ")))
fields = date_edit.text() + " " + time_edit.text()
check(f"'Current:' line and the fields write the moment alike ({current!r} vs {fields!r})",
      current == tr("Current: ") + fields)
check(f"four-digit year in the date field ({date_edit.text()!r})", str(when.year) in date_edit.text())

# T72 (review 2026-12): alike is not enough, both could be wrong the same way.
def time_written(code):
    dlg.close(); QApplication.processEvents()
    set_language(code); n._open_reminder_dialog()
    d2 = n._reminder_dlg; e = d2.findChild(QTimeEdit)
    d2.findChild(QDateEdit).setDate(QDate(when.year, when.month, when.day)); e.setTime(QTime(20, 9))
    line = next(l.text() for l in d2.findChildren(QLabel) if l.text().startswith(tr("Current: ")))
    field = e_text(e)
    d2.close(); QApplication.processEvents()
    return field, line
def e_text(e): return e.text().replace("\u202f", " ")
check(f"English writes 8:09 PM ({time_edit.text()!r})", e_text(time_edit) == "8:09 PM" and "8:09" in current)
field, line = time_written("hr")
check(f"Croatian writes 20:09 ({field!r}, {line!r})", field == "20:09" and line.endswith("20:09"))

print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAIL'}")
sys.exit(1 if fails else 0)
