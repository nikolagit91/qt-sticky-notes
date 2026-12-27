"""A headless run must never write the user's GNOME shortcuts (review 2026-12 T51).

_ensure_global_hotkey() has one guard — platformName() == "offscreen" — and no
test watched it: with the guard inverted the whole suite stayed green while it
replaced the user's REAL custom-keybindings list (2026-12-27).

hotkey.* is replaced, so nothing here reaches gsettings even if the guard fails.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_hkguard_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes import hotkey
calls = []
hotkey.is_supported = lambda: True
hotkey.get_state = lambda hk: (False, "")
hotkey.command_is_current = lambda hk: True
hotkey.register = lambda hk, binding=None: (calls.append(hk.arg) or True)
hotkey.unregister = lambda hk: (calls.append("-" + hk.arg) or True)

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
check("offscreen start registers nothing", calls == [], calls)
app._ensure_global_hotkey()
check("…nor does a later sync", calls == [], calls)

app.platformName = lambda: "xcb"          # a real desktop
app._ensure_global_hotkey()
check("on a real desktop all three are registered",
      calls == ["--new-note", "--new-note-from-clipboard", "--search"], calls)

calls.clear(); hotkey.is_supported = lambda: False
app._ensure_global_hotkey()
check("without GNOME nothing is attempted", calls == [], calls)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
