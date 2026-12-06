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
from sticky_notes import app_storage as st
app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()


# Review 2026-11 K-98: restoring a generation with a damaged member used to
# overwrite the live files with it, let the load cascade pick ANOTHER generation,
# and still report success — the recovery message was queued but only ever shown
# at startup. Restore now checks every member first and touches nothing if one
# is unreadable. And a .bak is now written via .tmp + os.replace, so a crash in
# the middle of the daily in-place refresh can no longer damage it.

def texts():
    return sorted(n.text_edit.toPlainText() for n in app.notes.values())

def only(txt):
    for n in list(app.notes.values()):
        n.hide(); n.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); n.text_edit.setPlainText(txt)
    app._global_save_timer.stop(); app._do_save()

def live_bytes():
    out = {}
    for _p, path in st._BACKUP_MEMBERS:
        out[path] = open(path, "rb").read() if os.path.exists(path) else None
    return out

def bak(prefix, tag):
    return os.path.join(st.BACKUP_DIR, f"{prefix}-{tag}.bak")

shutil.rmtree(st.BACKUP_DIR, ignore_errors=True)
only("OLDER"); app._new_backup_generation(tag="older")
os.utime(bak("notes", "older"), (time.time() - 2000,) * 2)
only("CHOSEN"); app._new_backup_generation(tag="chosen")
only("CURRENT work")

print("Izabrana generacija ima oštećen notes-*.bak")
raw = open(bak("notes", "chosen"), encoding="utf-8").read()
open(bak("notes", "chosen"), "w", encoding="utf-8").write(raw[: len(raw) // 2])
before = live_bytes()
app._storage_alerts = []
ok = app.restore_backup("chosen")
check("restore_backup vrati False (UI: „That backup could not be restored.”)", ok is False)
check("žive datoteke netaknute (bajt po bajt)", live_bytes() == before)
check("bilješke i dalje trenutne", texts() == ["CURRENT work"])
check("nema .corrupt kopije živih datoteka",
      not any(".corrupt-" in f for f in os.listdir(os.path.dirname(st.DATA_FILE))))
check("nema neprikazane poruke u redu", app._storage_alerts == [])

print("Oštećen samo archived-*.bak (bilješke ispravne)")
open(bak("notes", "chosen"), "w", encoding="utf-8").write(raw)          # notes ok again
open(bak("archived", "chosen"), "w", encoding="utf-8").write("{ broken")
before = live_bytes()
check("restore_backup vrati False", app.restore_backup("chosen") is False)
check("žive datoteke netaknute", live_bytes() == before)

print("Ispravna generacija se i dalje vraća")
open(bak("archived", "chosen"), "w", encoding="utf-8").write("[]")
check("restore_backup vrati True", app.restore_backup("chosen") is True)
check("bilješke su iz izabrane generacije", texts() == ["CHOSEN"])

print("Pad usred pisanja PREKO postojeće generacije (ista oznaka — dvije u istoj sekundi;\n"
      "  do K-119 i dnevno osvježavanje najnovije)")
newest = app.list_backups()[0]
good = open(newest["files"]["notes"], encoding="utf-8").read()
only("NEW STATE")
real_copy2 = shutil.copy2
def crashing_copy2(src, dst, *a, **k):
    data = open(src, "rb").read()
    with open(dst, "wb") as f:
        f.write(data[: len(data) // 2])                # half written…
    raise OSError("simulated power cut")               # …then the crash
st.shutil.copy2 = crashing_copy2
try:
    app._new_backup_generation(tag=newest["tag"])
finally:
    st.shutil.copy2 = real_copy2
after = open(newest["files"]["notes"], encoding="utf-8").read()
check("najnoviji .bak i dalje ispravan JSON", app._try_read_list(newest["files"]["notes"]) is not None)
check("…i ima staro (cijelo) stanje", after == good)

print("Uspješno pisanje i dalje radi")
app._new_backup_generation(tag=newest["tag"])
check("najnoviji .bak sad ima novo stanje",
      "NEW STATE" in open(newest["files"]["notes"], encoding="utf-8").read())
check("nema zaostalih .tmp u backups/",
      not any(f.endswith(".tmp") for f in os.listdir(st.BACKUP_DIR)))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
