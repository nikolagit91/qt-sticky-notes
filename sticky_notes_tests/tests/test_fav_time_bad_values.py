"""Guard (review 2026-12 K-176): a favourite time that is not a number must not
keep the Notes Manager from opening.

fav_time / pin_time are only an ORDER (most recently favourited first). Stored as
text or null (hand edit, another tool, an imported file) the note loaded fine, but
the Manager sorts by -fav_time → TypeError: "Notes Manager" in the tray did nothing,
with no message, on every start (the value was saved back as it was). Same class as
the reminder time (K-174), one field further.
"""
import sys, os, json, time, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

def rec(i, **k):
    return {"id": i, "content": f"note {i}", "geometry": [50, 50, 300, 200], "color": "#fff59d",
            "favorite": True, "pinned": False, "pin_time": 0.0, "reminder": None, **k}
NOTES = [
    rec("text-number", fav_time="1500"),          # a number written as text: still usable
    rec("word", fav_time="yesterday"),
    rec("null", fav_time=None),
    rec("list", fav_time=[1]),
    rec("nan", fav_time=float("nan")),
    rec("new", fav_time=2000.5),
    rec("old", fav_time=1000),
    rec("plain", favorite=False, fav_time=0.0),
]
legacy = rec("legacy", pinned=True, pin_time="soon"); legacy.pop("favorite")   # pin → favourite migration
NOTES.append(legacy)
json.dump(NOTES, open(os.path.join(DATA, "notes.json"), "w"))

from PyQt6.QtWidgets import QMessageBox, QFileDialog
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
import sticky_notes.app as A
app = A.StickyNotesApp(sys.argv[:1])

def open_manager():
    try:
        app.show_manager(); app.processEvents()
    except Exception as e:
        return f"{type(e).__name__}: {e}"
    return None if app._manager.isVisible() else "not visible"
def order():
    """Note ids as the Manager lists them (its own sort, read back from the rows)."""
    texts = [t for _row, t in app._manager._active_rows]
    return [next(n["id"] for n in NOTES if f"note {n['id']}" in t) for t in texts]

check("all notes load", set(app.notes) == {n["id"] for n in NOTES}, sorted(app.notes))
err = open_manager()
check("the Manager opens", err is None, err)
got = order() if err is None else []
check("good times keep their order, newest first", got[:3] == ["new", "text-number", "old"], got)
check("unusable times go last among favourites, before the rest",
      set(got[3:-1]) == {"word", "null", "list", "nan", "legacy"} and got[-1:] == ["plain"], got)

app._do_save()
disk = {r["id"]: r["fav_time"] for r in json.load(open(os.path.join(DATA, "notes.json")))}
check("usable numbers are saved exactly as they were",
      disk["new"] == 2000.5 and disk["old"] == 1000 and isinstance(disk["old"], int), disk)
check("unusable ones are saved repaired", all(disk[i] == 0.0 for i in ("word", "null", "list", "nan", "legacy")), disk)

# An imported file takes the same way in (Settings → Import), with the Manager open
p = os.path.join(_SB, "import.json")
json.dump([rec("x", content="from outside", fav_time=None)], open(p, "w"))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (p, ""))
before = len(app.notes)
try: app._import_notes(None); err = None
except Exception as e: err = f"{type(e).__name__}: {e}"
check("importing such a note works with the Manager open",
      err is None and len(app.notes) == before + 1 and open_manager() is None, err)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
os._exit(1 if fails else 0)
