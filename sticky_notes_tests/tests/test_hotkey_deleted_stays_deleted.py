"""A shortcut deleted in GNOME Settings stays deleted (review 2026-12 O-84).

Every start re-created a missing shortcut, so deleting one in GNOME Settings →
Keyboard → Custom Shortcuts — the very place the hint sends the user to — lasted
until the next login. "Never created" and "deleted by the user" looked the same;
the app now remembers which ones it has created.
An emptied one (Backspace in GNOME) kept its entry, but Settings and the F1 list
went on showing the old keys.

The GSettings store is a dictionary: nothing here reaches the user's settings.
"""
import sys, os, json, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_hkdel_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["GSETTINGS_BACKEND"] = "memory"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QCheckBox, QLabel, QDialog, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes import hotkey, shortcuts
from sticky_notes.config import SETTINGS_FILE
from sticky_notes.i18n import tr

STORE = {"list": [], "sub": {}}
BROKEN = [False]
class Settings:
    def __init__(self, path=None): self.path = path
    @staticmethod
    def new(schema):
        if BROKEN[0]: raise RuntimeError("dconf unavailable")
        return Settings()
    @staticmethod
    def new_with_path(schema, path): return Settings(path)
    @staticmethod
    def sync(): pass
    def get_strv(self, k): return list(STORE["list"])
    def set_strv(self, k, v): STORE["list"] = list(v)
    def get_string(self, k): return STORE["sub"].get((self.path, k), "")
    def set_string(self, k, v): STORE["sub"][(self.path, k)] = v
    def reset(self, k): STORE["sub"].pop((self.path, k), None)
class Gio: pass
Gio.Settings = Settings
hotkey._gio = lambda: Gio

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
app.platformName = lambda: "xcb"

ALL = (hotkey.NEW_NOTE, hotkey.NEW_NOTE_CLIP, hotkey.SEARCH)
def names(): return sorted(STORE["sub"].get((p, "name"), "?") for p in STORE["list"])
def path_of(hk): return next(p for p in STORE["list"] if STORE["sub"].get((p, "name")) == hk.name)
def gnome_delete(hk):                       # what GNOME Settings does
    p = path_of(hk); STORE["list"].remove(p)
    for k in ("name", "command", "binding"): STORE["sub"].pop((p, k), None)
def start():                                # a fresh start: defaults, then the file
    app._hotkey_enabled = app._hotkey_clip_enabled = app._hotkey_search_enabled = True
    app._hotkey_binding, app._hotkey_clip_binding = "<Super><Alt>n", "<Super><Shift>n"
    app._hotkey_search_binding = "<Super><Shift>f"
    app._hotkeys_created = set()
    app._load_backup_settings(); app._ensure_global_hotkey()
def saved(): return json.load(open(SETTINGS_FILE, encoding="utf-8"))
def everyone(): return sorted(h.name for h in ALL)

# the user's own shortcut: never touched by any of this
MINE = hotkey._CUSTOM_PATH_BASE + "custom0/"
STORE["list"] = [MINE]; STORE["sub"].update({(MINE, "name"): "Terminal", (MINE, "command"): "kgx", (MINE, "binding"): "<Super>t"})

start()
check("first start creates all three", names() == sorted(everyone() + ["Terminal"]), names())
start()
check("the next start keeps them, without doubles", names() == sorted(everyone() + ["Terminal"]), names())

gnome_delete(hotkey.SEARCH); start()
check("deleted in GNOME → not created again", hotkey.SEARCH.name not in names(), names())
check("…the setting follows", app._hotkey_search_enabled is False and saved()["hotkey_search_enabled"] is False)
check("…the other two stay", names() == sorted([hotkey.NEW_NOTE.name, hotkey.NEW_NOTE_CLIP.name, "Terminal"]), names())
start()
check("…and stays deleted on every later start", hotkey.SEARCH.name not in names(), names())

def pump():
    for _ in range(5): QApplication.processEvents()
def settings():
    for w in list(app._open_windows):
        if isinstance(w, QDialog) and w.windowTitle() == tr("Settings"): w.accept()
    pump(); app.show_settings(); pump()
    return next(w for w in app._open_windows if isinstance(w, QDialog) and w.windowTitle() == tr("Settings") and w.isVisible())
def box(dlg, text): return next(c for c in dlg.findChildren(QCheckBox) if c.text() == tr(text))
def hint(dlg, c):
    lay = c.parentWidget().layout()
    return next(lay.itemAt(i + 1).widget() for i in range(lay.count()) if lay.itemAt(i).widget() is c).text()

dlg = settings(); c = box(dlg, "Global shortcut for searching notes")
check("Settings show it switched off", not c.isChecked())
c.setChecked(True); pump()
check("switching it on in Settings brings it back", hotkey.get_state(hotkey.SEARCH) == (True, "<Super><Shift>f"), names())
start()
check("…for good", hotkey.SEARCH.name in names() and app._hotkey_search_enabled, names())

gnome_delete(hotkey.NEW_NOTE_CLIP); dlg = settings()
check("deleted while the app runs → Settings show it off right away",
      not box(dlg, "Global shortcut for new note from clipboard").isChecked())
check("…and opening Settings doesn't create it", hotkey.NEW_NOTE_CLIP.name not in names(), names())

c = box(dlg, "Global shortcut for searching notes"); c.setChecked(False); pump()
check("switched off in the app → removed from GNOME", hotkey.SEARCH.name not in names(), names())
c.setChecked(True); pump()
check("…and back on → created", hotkey.SEARCH.name in names(), names())

# ── emptied, not deleted ─────────────────────────────────────────────────────
STORE["sub"][(path_of(hotkey.SEARCH), "binding")] = ""
start()
check("emptied in GNOME stays empty", hotkey.get_state(hotkey.SEARCH) == (True, ""), hotkey.get_state(hotkey.SEARCH))
STORE["sub"][(path_of(hotkey.SEARCH), "command")] = "/old/place/start.sh --search"
start()
check("…also when its command had to be repaired",
      hotkey.get_state(hotkey.SEARCH) == (True, "") and hotkey.command_is_current(hotkey.SEARCH), hotkey.get_state(hotkey.SEARCH))
dlg = settings(); c = box(dlg, "Global shortcut for searching notes")
check("Settings don't claim the old keys still work", "Shift" not in hint(dlg, c) and c.isChecked(), hint(dlg, c))
row = lambda label: next(r["keys"] for t, rows in shortcuts.sections() for r in rows if r["label"] == label)
check("nor does the F1 list", row("Search notes") == ["—"], row("Search notes"))
check("…which shows the others as they are", row("New note") == ["Super", "Alt", "N"], row("New note"))

# ── can't be read ≠ deleted ──────────────────────────────────────────────────
before = dict(saved()); BROKEN[0] = True; start(); BROKEN[0] = False
check("GSettings unreadable at start → nothing is switched off",
      app._hotkey_enabled and app._hotkey_search_enabled and saved() == before, saved())
start()
check("…and the shortcuts work on at the next one", hotkey.NEW_NOTE.name in names(), names())

# ── renamed, not deleted (O-147) ─────────────────────────────────────────────
def cmd(hk): return [STORE["sub"].get((p, "name")) for p in STORE["list"]
                     if STORE["sub"].get((p, "command")) == hotkey.command_for(hk)]
NOTE, NOTE_BOX = hotkey.NEW_NOTE, "Global shortcut for new note"
ours = path_of(NOTE); STORE["sub"][(ours, "name")] = "My note"; start()
check("renamed in GNOME → not taken for deleted", app._hotkey_enabled and saved()["hotkey_enabled"], saved())
check("…no second one, and it keeps the user's name", cmd(NOTE) == ["My note"], cmd(NOTE))
check("…its keys are the ones shown", hotkey.get_state(NOTE) == (True, "<Super><Alt>n"), hotkey.get_state(NOTE))
STORE["sub"][(ours, "binding")] = NOTE.migrate_from; start()
check("…also when its old default keys are replaced",
      cmd(NOTE) == ["My note"] and hotkey.get_state(NOTE) == (True, NOTE.default_binding), (cmd(NOTE), hotkey.get_state(NOTE)))
dlg = settings(); c = box(dlg, NOTE_BOX)
check("Settings show it switched on", c.isChecked())
c.setChecked(False); pump()
check("switched off in the app → removed", cmd(NOTE) == [], cmd(NOTE))
c.setChecked(True); pump()

# ours, and one the user made for the same command: only ours is taken away
own = hotkey._CUSTOM_PATH_BASE + "custom77/"
STORE["list"].insert(0, own)
STORE["sub"].update({(own, "name"): "Mine too", (own, "command"): hotkey.command_for(NOTE), (own, "binding"): "<Super>F9"})
start()
check("with both, the one with our name is ours", hotkey.get_state(NOTE) == (True, "<Super><Alt>n"), hotkey.get_state(NOTE))
dlg = settings(); box(dlg, NOTE_BOX).setChecked(False); pump()
check("switched off → the user's own one stays", cmd(NOTE) == ["Mine too"], cmd(NOTE))
start(); start()
check("…also on later starts", cmd(NOTE) == ["Mine too"], cmd(NOTE))
dlg = settings()
check("…and Settings show that a shortcut works", box(dlg, NOTE_BOX).isChecked() and "F9" in hint(dlg, box(dlg, NOTE_BOX)))
# switched off by the version that took a renamed one for deleted
d = saved(); d["hotkey_enabled"] = False; d["hotkeys_created"] = []; json.dump(d, open(SETTINGS_FILE, "w")); start()
check("a renamed one the last version gave up on is not deleted by this one", cmd(NOTE) == ["Mine too"], cmd(NOTE))
STORE["list"].remove(own)
for k in ("name", "command", "binding"): STORE["sub"].pop((own, k))
start()
check("deleted in GNOME, it stays deleted", cmd(NOTE) == [] and not app._hotkey_enabled, cmd(NOTE))
dlg = settings(); box(dlg, NOTE_BOX).setChecked(True); pump()
d = saved(); d["hotkey_enabled"] = False; d["hotkeys_created"] = []; json.dump(d, open(SETTINGS_FILE, "w")); start()
check("one with OUR name left behind while switched off is still removed", cmd(NOTE) == [] and not app._hotkey_enabled, cmd(NOTE))
dlg = settings(); box(dlg, NOTE_BOX).setChecked(True); pump()

# ── an update: installed before the app remembered anything ──────────────────
d = saved(); d.pop("hotkeys_created", None); json.dump(d, open(SETTINGS_FILE, "w")); start()
gnome_delete(hotkey.NEW_NOTE); start()
check("existing installation: deleting works after its first start", hotkey.NEW_NOTE.name not in names(), names())
d = saved(); d["hotkeys_created"] = {"x": 1}; json.dump(d, open(SETTINGS_FILE, "w")); start()
check("damaged value in settings.json is ignored", isinstance(app._hotkeys_created, set), app._hotkeys_created)
check("the user's own shortcut is untouched",
      [STORE["sub"][(MINE, k)] for k in ("name", "command", "binding")] == ["Terminal", "kgx", "<Super>t"] and MINE in STORE["list"])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
