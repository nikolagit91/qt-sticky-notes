"""Guard (review 2026-12 K-192): one damaged record in the Archive or the Trash
doesn't take the Manager away.

A field of a wrong kind (a hand edit, another tool): the Manager didn't open any
more, without a word; a record without an id came back twice; an id that is a list
and the app didn't start. Active notes were safe already (K-99, K-176).
"""
import sys, os, json, tempfile, atexit, shutil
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)


from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
GOOD = {"id": "good", "content": "<p>dobra biljeska</p>", "content_type": "html", "preview": "dobra biljeska", "title": "",
        "display_title": "dobra biljeska", "color": "#FCE4EC", "color_dark": "#2c3542", "locked": True, "pinned": False, "pin_time": 0.0,
        "favorite": True, "fav_time": 12.5, "hidden": False, "reminder": None, "font_size": 15, "font_family": "Ubuntu", "geometry": [10, 10, 320, 240],
        "from_a_newer_version": [1, 2]}
BAD = {"content": (None, 5, ["a"]), "title": (None, 5, ["a"]), "display_title": (None, 5), "preview": (None, 5),
       "id": (None, 5, ["a"], "good"), "geometry": ("abc", [1, 2], [1, 2, "a", 4], [1.5, 2.5, 300.0, 300.0], None, [True, 1, float("nan"), 5],
                    [2**40, 0, 300, 300], [0, -2**40, 300, 300], [1e12, 0, 300, 300], [0, 0, 2**40, 300]),   # past Qt's int (K-196)
       "font_family": (" ", None, 5), "font_size": (None, "13", -5, 1e9, float("nan")), "locked": ("ne", None), "pinned": ("da", None),
       "hidden": ("ne",), "favorite": (None, 1), "reminder": ("abc", [1], 1e300, float("inf")), "content_type": (None, 5), "color": (None, 7)}
recs = []
for field, values in BAD.items():
    for v in values:
        recs.append({**GOOD, "id": f"r{len(recs)}", "content": f"<p>zapis {len(recs)}</p>", "display_title": "", "preview": f"zapis {len(recs)}", field: v})
recs.append({k: v for k, v in GOOD.items() if k != "id"})
from sticky_notes import config
from sticky_notes.app import StickyNotesApp
app = None
def run(files):
    global app
    for p in (config.DATA_FILE, config.ARCHIVE_FILE, config.TRASH_FILE):
        json.dump(files.get(p, []), open(p, "w"))
    app._reload_all_from_disk()
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
def pump():
    for _ in range(3): app.processEvents()
def attempt(f):
    try: f(); pump(); return ""
    except Exception as e: return f"{type(e).__name__}: {e}"

for name, path, restore in (("Archive", config.ARCHIVE_FILE, "unarchive_note"), ("Trash", config.TRASH_FILE, "restore_from_trash")):
    bad_list = []
    for r in recs:
        what = next((f"{k}={r[k]!r}" for k in BAD if k in r and r[k] != GOOD[k] and k not in ("content", "display_title", "preview", "id")
                     or k in r and not isinstance(r[k], str) and k in ("content", "display_title", "preview", "id")), "no id / the good one's id")
        err = attempt(lambda: run({path: [r, GOOD]}))
        held = app.archived_notes if path == config.ARCHIVE_FILE else app.trash_notes
        err = err or attempt(app.show_manager)
        err = err or attempt(lambda: (app._manager._search.setText("dobra"), app._manager._search.setText("")))
        if not err and len(held) != 2: err = f"{len(held)} records"
        before = len(app.notes)
        err = err or attempt(lambda: getattr(app, restore)(held[0]))
        held = app.archived_notes if path == config.ARCHIVE_FILE else app.trash_notes
        if not err and (len(app.notes) != before + 1 or len(held) != 1): err = f"restored: {len(app.notes) - before} note(s), {len(held)} left"
        if not err:
            app._do_save(); err = attempt(lambda: json.load(open(config.DATA_FILE)))
        if err: bad_list.append((what, err))
    check(f"{name}: each of {len(recs)} damaged records is listed, found and restored", not bad_list, bad_list[:6])
    run({path: [{**GOOD, "font_size": v} for v in (None, "18", 14.0)]})
    held = app.archived_notes if path == config.ARCHIVE_FILE else app.trash_notes
    check(f"{name}: a text size is a whole number", [(type(r["font_size"]), r["font_size"]) for r in held] == [(int, 13), (int, 18), (int, 14)],
          [r["font_size"] for r in held])
    run({path: [GOOD]})
    held = app.archived_notes if path == config.ARCHIVE_FILE else app.trash_notes
    check(f"{name}: a good record is not touched, not even a field this version doesn't know", held == [GOOD], held)
    run({path: [{"id": "old", "content": "stari zapis"}]})
    held = app.archived_notes if path == config.ARCHIVE_FILE else app.trash_notes
    check(f"{name}: an old record with few fields isn't either", held == [{"id": "old", "content": "stari zapis"}], held)
    run({path: [{**GOOD, "title": 2026, "content": ["red"]}]})
    held = app.archived_notes if path == config.ARCHIVE_FILE else app.trash_notes
    check(f"{name}: what was written is kept as text", held[0]["title"] == "2026" and "red" in held[0]["content"], held[0])

print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
