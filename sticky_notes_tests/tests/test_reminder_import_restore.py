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


# Review 2026-11 K-94: notes coming back through Import or a backup Restore
# follow the same rule as Archive/Trash (user decision 2026-11-21, extended by
# the user 2026-12-01): a reminder whose time already passed is dropped, a
# future one is kept. A backup can hold a reminder that has fired since — it
# must not fire a second time. Startup is NOT this path: reminders missed
# while the app was closed still fire once (by design).

from PyQt6.QtWidgets import QFileDialog
from sticky_notes.config import DATA_FILE

app._reminders._timer.stop()
fired = []
app._reminders._fire = lambda n: fired.append(n.reminder_preview())

past   = time.time() - 30 * 24 * 3600
future = time.time() + 3 * 3600

print("Import")
path = os.path.join(_SB, "export.json")
json.dump([{"id": "a", "content": "Prošli", "reminder": past},
           {"id": "b", "content": "Budući", "reminder": future}], open(path, "w"))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, ""))
app._import_notes(None)
by_text = {n.reminder_preview(): n for n in app.notes.values()}
check("uvezen prošli podsjetnik odbačen", by_text["Prošli"]._reminder is None)
check("uvezen budući podsjetnik zadržan", by_text["Budući"]._reminder == future)
app._reminders._tick()
check("nakon uvoza ništa ne okine", fired == [])

print("Vraćanje backupa")
by_text["Prošli"].set_reminder(past)          # stanje u trenutku backupa
app._do_save()
tag = app._new_backup_generation("2026-12-01_09-00-00")
check("backup napravljen", tag is not None)
for n in list(app.notes.values()):
    n.set_reminder(None)                      # u međuvremenu okinulo / maknuto
app._do_save()
check("vraćanje uspjelo", app.restore_backup(tag))
by_text = {n.reminder_preview(): n for n in app.notes.values()}
check("vraćen prošli podsjetnik odbačen", by_text["Prošli"]._reminder is None)
check("vraćen budući podsjetnik zadržan", by_text["Budući"]._reminder == future)
app._reminders._tick()
check("nakon vraćanja ništa ne okine", fired == [])

print("Start aplikacije: propušteni podsjetnik i dalje okine (namjerno)")
fired.clear()
data = json.load(open(DATA_FILE, encoding="utf-8"))
data[0]["reminder"] = past
json.dump(data, open(DATA_FILE, "w", encoding="utf-8"))
for n in list(app.notes.values()):
    n.hide(); n.deleteLater()
app.notes.clear()
app._load_notes()
app._reminders._tick()
check("propušteni podsjetnik okine pri startu", len(fired) == 1)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
