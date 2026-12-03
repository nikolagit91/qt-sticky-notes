"""O-18: the reminder time (bell tooltip, the note menu's "Reminder: … — change…"
item, the dialog's "Current:" line) was formatted with strftime("%a %b %d"),
whose day/month names follow the PROCESS locale (the system's LC_TIME), not the
app's language: German UI on a Croatian system read "Erinnerung: čet pro 03".
It must use the app language's own short numeric date/time.

Real path: app started in German (the suite runs with LC_ALL=C, so strftime
would give English "Thu Dec 03"); a note gets a reminder; each of the three
places must show the German numeric form of that moment, "dd.MM.yyyy HH:mm"
(four-digit year since K-109, so the line matches the dialog's date field)."""
import sys, os, tempfile, atexit, shutil, json, datetime
_SB = tempfile.mkdtemp(prefix="sn_remdate_")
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
    json.dump({"language": "de"}, fh)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtWidgets import QMessageBox, QApplication, QDialog, QLabel, QMenu
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

menus, labels = [], []
QMenu.exec = lambda self, *a, **k: menus.append([x.text() for x in self.actions()])
_orig_show = QDialog.show
def spy_show(self):
    labels.extend(l.text() for l in self.findChildren(QLabel))
    return _orig_show(self)
QDialog.show = spy_show
QDialog.exec = lambda self, *a, **k: (spy_show(self), 0)[1]

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import tr
app = StickyNotesApp(sys.argv[:1])
n = app.create_new_note("x")
when = (datetime.datetime.now() + datetime.timedelta(days=2)).replace(hour=14, minute=10, second=0, microsecond=0)
n.set_reminder(when.timestamp())
QApplication.processEvents()

want = when.strftime("%d.%m.%Y %H:%M")   # German numeric form, digits only

tip = n.btn_bell.toolTip()
check(f"bell tooltip {tip!r}", tip == tr("Reminder: ") + want)

n._open_note_menu()
item = next((t for t in menus[0] if t.startswith(tr("Reminder: {} — change…").split("{}")[0])), None)
check(f"menu item {item!r}", item == tr("Reminder: {} — change…").format(want))

n._open_reminder_dialog(); QApplication.processEvents()
cur = next((t for t in labels if t.startswith(tr("Current: "))), None)
check(f"dialog line {cur!r}", cur == tr("Current: ") + want)

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
