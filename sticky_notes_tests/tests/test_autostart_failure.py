"""Guard (review 2026-12 K-172, O-81): the autostart entry is a convenience — it
must never keep the app from starting, and Settings must show its REAL state.

K-172: _ensure_autostart runs on every start, and its os.makedirs calls sat
outside any try. With ~/.config not writable (e.g. root-owned after a sudo), or a
FILE where ~/.config/autostart or ~/.local/share/applications should be, the
exception left the app's constructor: the app did not start at all, with nothing
shown when launched from the dock.

O-81: a failed write/remove of the entry only printed to the terminal; the
"Start automatically on login" box stayed checked with no entry behind it.

Each case runs in its own process and sandbox (one app per process).
"""
import sys, os, json, stat, shutil, subprocess, tempfile

CASES = ["ro_config", "file_autostart", "file_apps", "ro_autostart", "ro_remove", "off_stuck", "ok"]

if len(sys.argv) == 1:                       # ── parent: run every case ──────────
    failed = []
    for case in CASES:
        print(f"── {case}")
        r = subprocess.run([sys.executable, "-u", os.path.abspath(__file__), case],
                           capture_output=True, text=True, timeout=120)
        for line in r.stdout.splitlines():
            if line.startswith(("  PASS", "  FAIL", "        ")):
                print(line)
        if r.returncode != 0:
            failed.append(case)
            if "Traceback" in r.stderr:
                print(r.stderr[-1500:])
    print(f"\n{len(failed)} FAIL ({', '.join(failed)})" if failed else "\nALL PASS")
    sys.exit(1 if failed else 0)

# ── child: one case ───────────────────────────────────────────────────────────
case = sys.argv[1]
_SB = tempfile.mkdtemp(prefix="sn_test_")
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
os.makedirs(os.path.join(_SB, ".config"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def finish():
    for root, dirs, _files in os.walk(_SB):
        for d in dirs:
            try: os.chmod(os.path.join(root, d), 0o755)
            except OSError: pass
    os.chmod(_SB, 0o755)
    shutil.rmtree(_SB, ignore_errors=True)
    print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
    os._exit(1 if fails else 0)

cfg = os.path.join(_SB, ".config")
auto_dir = os.path.join(cfg, "autostart")
entry = os.path.join(auto_dir, "sticky_notes.desktop")
if case == "ro_config":
    os.chmod(cfg, 0o555)
elif case == "file_autostart":
    open(auto_dir, "w").write("x")
elif case == "file_apps":
    open(os.path.join(_SB, ".local", "share", "applications"), "w").write("x")
elif case == "ro_autostart":
    os.makedirs(auto_dir); os.chmod(auto_dir, 0o555)
elif case == "ro_remove":
    os.makedirs(auto_dir); open(entry, "w").write("[Desktop Entry]\n"); os.chmod(auto_dir, 0o555)
elif case == "off_stuck":
    # O-82: the setting says OFF, but the entry is there and cannot be removed —
    # GNOME still starts the app at login
    json.dump({"autostart": False},
              open(os.path.join(_SB, ".local", "share", "sticky_notes", "settings.json"), "w"))
    os.makedirs(auto_dir); open(entry, "w").write("[Desktop Entry]\n"); os.chmod(auto_dir, 0o555)

from PyQt6.QtWidgets import QMessageBox, QDialog, QCheckBox
warnings = []
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: warnings.append(a[2] if len(a) > 2 else ""))
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import SETTINGS_FILE, DATA_DIR

try:
    app = StickyNotesApp(sys.argv[:1])
    started = True
except Exception as e:
    print(f"        iznimka: {type(e).__name__}: {e}")
    started = False
check(f"{case}: app starts", started)
if not started:
    finish()

if case in ("ro_config", "file_autostart", "file_apps"):
    # the rest of _ensure_autostart still ran: the launcher wrapper is there
    check(f"{case}: start.sh still written", os.path.isfile(os.path.join(DATA_DIR, "start.sh")))
    finish()

def settings_chk():
    app.show_settings()
    d = next(w for w in app._open_windows
             if isinstance(w, QDialog) and w.windowTitle() == "Settings" and w.isVisible())
    return d, next(c for c in d.findChildren(QCheckBox)
                   if c.text() == "Start automatically on login")

def saved_autostart():
    try:
        return json.load(open(SETTINGS_FILE, encoding="utf-8")).get("autostart")
    except Exception:
        return None

if case == "ro_autostart":
    # enabled by default, but the entry could not be written at start
    d, chk = settings_chk()
    check("open: box shows the REAL state (no entry → unchecked)", not chk.isChecked())
    chk.click()                                  # try to enable
    check("enable fails: user is told", len(warnings) == 1)
    check("enable fails: box back to unchecked", not chk.isChecked())
    check("enable fails: preference matches (False, saved)",
          app._autostart_enabled is False and saved_autostart() is False)
    check("no entry written", not os.path.exists(entry))

elif case == "ro_remove":
    d, chk = settings_chk()
    check("open: entry exists → checked", chk.isChecked())
    chk.click()                                  # try to disable
    check("disable fails: user is told", len(warnings) == 1)
    check("disable fails: box stays checked", chk.isChecked())
    check("disable fails: preference matches (True)", app._autostart_enabled is True)
    check("entry still there", os.path.exists(entry))

elif case == "off_stuck":
    d, chk = settings_chk()
    check("open: setting off but entry present → box shows the REAL state (checked)", chk.isChecked())
    chk.click()                                  # try to turn it off for real
    check("disable fails: user is told", len(warnings) == 1)
    check("disable fails: box stays checked", chk.isChecked())
    check("disable fails: preference matches the entry (True)", app._autostart_enabled is True)

elif case == "ok":
    check("app launcher entry written (~/.local/share/applications)",
          os.path.isfile(os.path.join(_SB, ".local", "share", "applications", "sticky-notes.desktop")))
    d, chk = settings_chk()
    check("open: entry written at start → checked", chk.isChecked() and os.path.isfile(entry))
    chk.click()
    check("disable: entry removed, no warning",
          not chk.isChecked() and not os.path.exists(entry) and not warnings)
    chk.click()
    check("enable: entry written, no warning",
          chk.isChecked() and os.path.isfile(entry) and not warnings)
    check("saved preference True", saved_autostart() is True)

finish()
