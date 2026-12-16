"""Guard (review 2026-12 O-79): Settings → Backup "Last backup: …" follows backups
made while Settings is open. It was computed once when the window was built, so an
automatic backup (interval or daily) left "No backup yet" / an old time showing —
only "Backup Now" refreshed it.
"""
import sys, os, time, datetime, tempfile, atexit, shutil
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

from PyQt6.QtWidgets import QMessageBox, QDialog, QLabel, QListWidget, QPushButton
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import QCoreApplication, QEvent
from sticky_notes.app import StickyNotesApp
from sticky_notes import app_storage as _st
from sticky_notes.app_storage import _BACKUP_TS_FMT, BACKUP_DIR

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app.create_new_note("Backup me")

def settings_dlg():
    return next(w for w in app._open_windows
                if isinstance(w, QDialog) and w.windowTitle() == "Settings" and w.isVisible())
def status(dlg):
    return [l.text() for l in dlg.findChildren(QLabel)
            if l.text().startswith(("Last backup", "No backup"))]
def pump():
    for _ in range(5):
        app.processEvents()

app.show_settings()
dlg = settings_dlg()
check("open: „No backup yet”", status(dlg) == ["No backup yet"])

app._interval_backup()                 # the "Auto backup every …" timer tick
newest = app.list_backups()[0]["when"].strftime('%d.%m.%Y %H:%M')
check("automatic backup while open → „Last backup” shows it",
      status(dlg) == [f"Last backup: {newest}"])

# a live retheme rebuilds the content (new label): it must still follow. "when"
# is the files' mtime, so age the existing generation first — otherwise the next
# one lands in the same minute and the label cannot show a difference.
old = time.time() - 2 * 86400
for nm in os.listdir(BACKUP_DIR):
    os.utime(os.path.join(BACKUP_DIR, nm), (old, old))
app._toggle_theme(); pump()
old_txt = datetime.datetime.fromtimestamp(old).strftime('%d.%m.%Y %H:%M')
check("rebuilt label reads the aged backup", status(dlg) == [f"Last backup: {old_txt}"])
tag = app._new_backup_generation()
newest = app.list_backups()[0]["when"].strftime('%d.%m.%Y %H:%M')
check("after a retheme rebuild: a new backup still updates the label",
      tag is not None and newest != old_txt and status(dlg) == [f"Last backup: {newest}"])
app._toggle_theme(); pump()

# O-87: the open "Backups" window lists the same generations — it was filled once,
# so it missed the "Backup Now" its own text asks for, kept "(latest)" on an old
# row and offered generations that had been pruned meanwhile.
def gen(age_s):
    """A generation `age_s` old (its own tag and mtime, so the order is fixed)."""
    t = time.time() - age_s
    tag = datetime.datetime.fromtimestamp(t).strftime(_BACKUP_TS_FMT)
    for pre in ("notes", "archived", "closed"):
        fp = os.path.join(BACKUP_DIR, f"{pre}-{tag}.bak")
        open(fp, "w").write("[]"); os.utime(fp, (t, t))
for nm in os.listdir(BACKUP_DIR):
    os.remove(os.path.join(BACKUP_DIR, nm))
_st.MAX_BACKUP_DAYS = 0                   # count rule only: the per-day one differs after midnight
for m in (50, 40, 30, 20, 10):           # five within the hour: the next one prunes
    gen(m * 60)
app.show_backups(); pump()
bdlg = next(w for w in app._open_windows if w.windowTitle() == "Backups" and w.isVisible())
lst = bdlg.findChild(QListWidget)
def rows(): return [lst.item(i).text() for i in range(lst.count())]
def want():
    return [g["label"] + ("    (latest)" if i == 0 else "") for i, g in enumerate(app.list_backups())]
start = rows()
check("Backups: lists what is there", start == want() and len(start) == 5)
lst.setCurrentRow(1); chosen = start[1]
next(b for b in dlg.findChildren(QPushButton) if b.text() == "Backup Now").click()
check("Backups open: „Backup Now” appears in the list, „(latest)” on it",
      rows() == want() and rows()[0] not in start)
check("Backups open: the selected backup stays selected (not the row number)",
      lst.currentItem() is not None and lst.currentItem().text() == chosen)
check("Backups open: a backup pruned meanwhile is no longer offered",
      want()[-1] != start[-1] and start[-1] not in rows())

# the placeholder row is not a backup: selected when the first one is made
for nm in os.listdir(BACKUP_DIR):
    os.remove(os.path.join(BACKUP_DIR, nm))
bdlg.close(); pump()
app.show_backups(); pump()
bdlg = next(w for w in app._open_windows if w.windowTitle() == "Backups" and w.isVisible())
lst = bdlg.findChild(QListWidget)
check("no backups: placeholder", rows() == ["No backups yet."])
lst.setCurrentRow(0); made = None
try: made = app._new_backup_generation()
except Exception as e: print(f"        iznimka: {type(e).__name__}: {e}")
check("placeholder selected + first backup: it is listed", made is not None and rows() == want() and len(rows()) == 1)
bdlg.close(); pump()

# Settings closed (and deleted): a backup must neither fail nor touch the dead label
dlg.accept(); pump()
QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
later = datetime.datetime.now() + datetime.timedelta(hours=1)
try:
    tag = app._new_backup_generation(tag=later.strftime(_BACKUP_TS_FMT))
    ok = tag is not None
except Exception as e:
    print(f"        iznimka: {type(e).__name__}: {e}")
    ok = False
check("Settings closed: backup still succeeds", ok)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
os._exit(1 if fails else 0)
