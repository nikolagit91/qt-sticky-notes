"""Reading a GNOME shortcut and showing its keys (review 2026-12 T54):
hotkey._gio / is_supported / get_state / accel_to_label. The other tests replace
these, so nothing ran them for real.

Gio.Settings.new() on a schema that isn't installed ends the PROCESS (g_error), so
"not GNOME" has to be found out before. The Gio below is a stand-in that refuses the
same way, and like the real one finds a schema of the wider system only when asked to
look recursively.
"""
import sys, os, types, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_hkstate_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ["GSETTINGS_BACKEND"] = "memory"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}")
    if not cond: fails.append(name)

KEYS = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM = KEYS + ".custom-keybinding"
INSTALLED, SOURCE = {KEYS, CUSTOM}, [True]
STORE = {"list": [], "sub": {}}
aborted = []

class Settings:
    def __init__(self, schema, path=None):
        if schema not in INSTALLED: aborted.append(schema)      # the real one: end of the process
        self.path = path
    @staticmethod
    def new(schema): return Settings(schema)
    @staticmethod
    def new_with_path(schema, path): return Settings(schema, path)
    def get_strv(self, k): return list(STORE["list"])
    def get_string(self, k): return STORE["sub"].get((self.path, k), "")
class Source:
    @staticmethod
    def get_default(): return Source() if SOURCE[0] else None
    def lookup(self, schema, recursive): return object() if recursive and schema in INSTALLED else None
gio = types.ModuleType("gi.repository.Gio"); gio.Settings, gio.SettingsSchemaSource = Settings, Source
repo = types.ModuleType("gi.repository"); repo.Gio = gio
gi = types.ModuleType("gi"); gi.repository = repo
sys.modules.update({"gi": gi, "gi.repository": repo, "gi.repository.Gio": gio})

from sticky_notes import hotkey as H

# ── is this GNOME at all ─────────────────────────────────────────────────────
check("both schemas installed → supported", H.is_supported() is True)
for name, missing in (("media-keys", KEYS), ("custom-keybinding", CUSTOM)):
    INSTALLED.discard(missing)
    check(f"without the {name} schema → not supported", H.is_supported() is False)
    check("…state: not registered", H.get_state(H.SEARCH) == (False, ""), H.get_state(H.SEARCH))
    check("…and Gio.Settings is never touched (it would end the process)", aborted == [], aborted)
    INSTALLED.add(missing)
SOURCE[0] = False
check("no schemas on the system at all → not supported", H.is_supported() is False)
SOURCE[0] = True
sys.modules["gi.repository"] = None
check("without PyGObject → not supported, no crash", H.is_supported() is False and H.get_state(H.SEARCH) == (False, ""))
sys.modules["gi.repository"] = repo

# ── what is registered ───────────────────────────────────────────────────────
def entry(i, name, binding):
    p = f"/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom{i}/"
    STORE["list"].append(p); STORE["sub"].update({(p, "name"): name, (p, "binding"): binding})
check("nothing registered → (False, '')", H.get_state(H.SEARCH) == (False, ""), H.get_state(H.SEARCH))
entry(0, "Terminal", "<Super>t")
check("only somebody else's → (False, '')", H.get_state(H.SEARCH) == (False, ""), H.get_state(H.SEARCH))
entry(1, H.SEARCH.name, "<Control><Alt>j"); entry(2, H.NEW_NOTE.name, "")
check("ours → the keys the user has set", H.get_state(H.SEARCH) == (True, "<Control><Alt>j"), H.get_state(H.SEARCH))
check("emptied in GNOME → registered, no keys", H.get_state(H.NEW_NOTE) == (True, ""), H.get_state(H.NEW_NOTE))
check("the third one is not there", H.get_state(H.NEW_NOTE_CLIP) == (False, ""), H.get_state(H.NEW_NOTE_CLIP))

# ── how the keys are shown ───────────────────────────────────────────────────
for accel, want in {
    "<Super><Alt>n": "Super+Alt+N", "<Super><Shift>f": "Super+Shift+F",
    "<Primary>j": "Ctrl+J", "<Control>j": "Ctrl+J", "<Ctrl>j": "Ctrl+J", "<Meta>j": "Meta+J",
    "n": "N",                                  # one key alone
    "<Super>1": "Super+1",
    "<Super>F5": "Super+F5",
    "<Super>space": "Super+space",             # a key's NAME stays as it is
    "<Alt>Tab": "Alt+Tab",
    "": "(none)",
}.items():
    got = H.accel_to_label(accel)
    check(f"{accel!r} is shown as {want!r}", got == want, got)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
