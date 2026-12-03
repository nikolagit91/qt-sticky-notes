import sys, os, json, time, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)


# Review 2026-11 K-99: a notes.json record the loader can't build (here a
# reminder that is text / out of range — hand edit, downgrade, a future bug)
# was skipped on load — fine — but the next save wrote notes.json WITHOUT it,
# and the same save's daily refresh overwrote the newest backup too: the note
# was gone for good, with no message. Such records are now kept unchanged and
# written back on every save, and the user is told once.

GOOD = {"id": "good-1", "content": "GOOD note", "geometry": [100, 100, 300, 200]}
BAD1 = {"id": "bad-1", "content": "BAD one", "geometry": [400, 100, 300, 200], "reminder": "sutra"}
BAD2 = {"id": "bad-2", "content": "BAD two", "geometry": [700, 100, 300, 200], "reminder": 1e30}
NOTES = os.path.join(_DATA, "notes.json")
BACKUPS = os.path.join(_DATA, "backups")
json.dump([GOOD, BAD1, BAD2], open(NOTES, "w", encoding="utf-8"))
os.makedirs(BACKUPS)
for pre, data in (("notes", [GOOD, BAD1, BAD2]), ("archived", []), ("closed", [])):
    p = os.path.join(BACKUPS, f"{pre}-2026-11-29_10-00-00.bak")
    json.dump(data, open(p, "w", encoding="utf-8"))
    os.utime(p, (time.time() - 2 * 86400,) * 2)   # older than a day -> next save refreshes it

from PyQt6.QtWidgets import QApplication, QMessageBox
shown = []
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
QMessageBox.exec        = lambda self, *a, **k: (shown.append(self.informativeText())
                                                 or QMessageBox.StandardButton.Ok)

from sticky_notes.app import StickyNotesApp
from sticky_notes import app_storage as st
app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False

def pump():
    for _ in range(5):
        QApplication.processEvents()

def disk_ids(path=NOTES):
    return sorted(d.get("id") for d in json.load(open(path, encoding="utf-8")))

def by_id(path=NOTES):
    return {d.get("id"): d for d in json.load(open(path, encoding="utf-8"))}

print("Start: dvije neučitljive bilješke")
check("učitana samo dobra bilješka", sorted(app.notes) == ["good-1"])
pump()
check("pri startu jedna poruka", len(shown) == 1)
check("poruka kaže koliko i koju datoteku",
      bool(shown) and "2" in shown[0] and "notes.json" in shown[0])

print("Spremanje ih vrati nepromijenjene")
app.notes["good-1"].text_edit.setPlainText("GOOD edited")
app._global_save_timer.stop(); app._do_save()
check("notes.json i dalje ima sve tri", disk_ids() == ["bad-1", "bad-2", "good-1"])
d = by_id()
check("loši zapisi bajt-isti kao prije (dict)", d.get("bad-1") == BAD1 and d.get("bad-2") == BAD2)
check("izmjena dobre bilješke spremljena", "GOOD edited" in d["good-1"]["content"])
newest = app.list_backups()[0]["files"]["notes"]
check("osvježeni najnoviji backup ima i loše", disk_ids(newest) == ["bad-1", "bad-2", "good-1"])

print("Vraćanje backupa s neučitljivim zapisom")
shown.clear()
only_bad = {"id": "bad-3", "content": "BAD three", "reminder": "x"}
for pre, data in (("notes", [GOOD, only_bad]), ("archived", []), ("closed", [])):
    json.dump(data, open(os.path.join(BACKUPS, f"{pre}-restoreme.bak"), "w", encoding="utf-8"))
check("restore_backup vrati True", app.restore_backup("restoreme") is True)
pump()
check("poruka prikazana odmah, ne tek pri idućem startu", len(shown) == 1)
check("red poruka prazan", app._storage_alerts == [])
app._global_save_timer.stop(); app._do_save()
check("vraćeni neučitljivi zapis sačuvan", disk_ids() == ["bad-3", "good-1"])
check("stari neučitljivi (iz zamijenjenog stanja) nisu uskrsnuli",
      "bad-1" not in disk_ids() and "bad-2" not in disk_ids())

print("Ispravna datoteka: bez poruke")
shown.clear()
for pre, data in (("notes", [GOOD]), ("archived", []), ("closed", [])):
    json.dump(data, open(os.path.join(BACKUPS, f"{pre}-clean.bak"), "w", encoding="utf-8"))
check("restore čiste generacije True", app.restore_backup("clean") is True)
pump()
check("nema poruke", shown == [])
app._global_save_timer.stop(); app._do_save()
check("na disku samo dobra", disk_ids() == ["good-1"])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
