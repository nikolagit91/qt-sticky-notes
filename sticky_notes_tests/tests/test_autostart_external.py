"""Guard (review 2026-12 K-173): the autostart entry can be switched off and on
OUTSIDE the app — Ubuntu's "Startup Applications" edits the same file, keeping it
and flipping X-GNOME-Autostart-enabled (Hidden=true is the other "off").

The app rewrote the entry on every start, so a login start the user had switched
off came back on by itself, and Settings showed "on" for an entry that was off.
The other way round it deleted an entry the user had switched on again.
An entry that exists is the truth: the preference follows it, at start too.

Each case runs in its own process and sandbox (one app per process).
"""
import sys, os, json, shutil, subprocess, tempfile

ENTRY = ("[Desktop Entry]\nType=Application\nName=Sticky Notes\nExec=/old/start.sh\n"
         "Hidden={hidden}\nX-GNOME-Autostart-enabled={enabled}\n")
CASES = {   # name: (saved preference, entry text or None, should be on after start)
    "off_by_key":      (True,  ENTRY.format(hidden="false", enabled="false"), False),
    "off_by_hidden":   (True,  ENTRY.format(hidden="true",  enabled="true"),  False),
    "off_spaced":      (True,  ENTRY.format(hidden="false", enabled="true").replace(
                                   "X-GNOME-Autostart-enabled=true", "X-GNOME-Autostart-enabled = false"), False),
    "off_both":        (False, ENTRY.format(hidden="false", enabled="false"), False),
    "on_again":        (False, ENTRY.format(hidden="false", enabled="true"),  True),
    "other_group":     (True,  ENTRY.format(hidden="false", enabled="true")
                                   + "\n[Desktop Action x]\nHidden=true\n",   True),
    "unreadable_want": (True,  ENTRY.format(hidden="false", enabled="true"),  None),
    "unreadable_off":  (False, ENTRY.format(hidden="false", enabled="true"),  None),
    "no_entry_wanted": (True,  None, True),
    "no_entry_off":    (False, None, False),
}

if len(sys.argv) == 1:                       # ── parent: run every case ──────────
    failed = []
    for case in CASES:
        print(f"── {case}")
        r = subprocess.run([sys.executable, "-u", os.path.abspath(__file__), case],
                           capture_output=True, text=True, timeout=120)
        for line in r.stdout.splitlines():
            if line.startswith(("  PASS", "  FAIL")):
                print(line)
        if r.returncode != 0:
            failed.append(case)
            if "Traceback" in r.stderr:
                print(r.stderr[-1500:])
    print(f"\n{len(failed)} FAIL ({', '.join(failed)})" if failed else "\nALL PASS")
    sys.exit(1 if failed else 0)

# ── child: one case ───────────────────────────────────────────────────────────
case = sys.argv[1]
saved, text, want_on = CASES[case]
_SB = tempfile.mkdtemp(prefix="sn_test_")
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
data = os.path.join(_SB, ".local", "share", "sticky_notes")
entry = os.path.join(_SB, ".config", "autostart", "sticky_notes.desktop")
os.makedirs(data); os.makedirs(os.path.dirname(entry))
json.dump({"autostart": saved}, open(os.path.join(data, "settings.json"), "w"))
if text is not None:
    open(entry, "w").write(text)
if case.startswith("unreadable"):
    os.chmod(entry, 0o000)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QDialog, QCheckBox
warnings = []
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: warnings.append(a))
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import SETTINGS_FILE

def entry_on():
    """Read independently of the app: would GNOME start it at login?"""
    if not os.path.exists(entry):
        return False
    head = open(entry).read().split("\n[Desktop Action")[0].replace(" ", "")
    return "Hidden=true" not in head and "X-GNOME-Autostart-enabled=false" not in head
def saved_pref():
    return json.load(open(SETTINGS_FILE, encoding="utf-8")).get("autostart")

app = StickyNotesApp(sys.argv[:1])
if want_on is None:
    # a failed read is nobody's decision: the preference must not change
    check("unreadable entry: preference kept, in memory and on disk",
          app._autostart_enabled is saved and saved_pref() is saved)
    if not saved:
        check("unreadable entry not wanted: removed", not os.path.exists(entry))
    shutil.rmtree(_SB, ignore_errors=True)
    sys.stdout.flush(); os._exit(1 if fails else 0)
check(f"after start the entry is {'on' if want_on else 'off'}", entry_on() is want_on)
check("the preference follows it, in memory and on disk",
      app._autostart_enabled is want_on and saved_pref() is want_on)
if text is not None and not want_on:
    check("an entry switched off outside is left exactly as it was", open(entry).read() == text)
if text is not None and want_on:
    check("an entry that is on is still refreshed (stale Exec healed)", "/old/start.sh" not in open(entry).read())

app.show_settings()
d = next(w for w in app._open_windows if isinstance(w, QDialog) and w.windowTitle() == "Settings")
chk = next(c for c in d.findChildren(QCheckBox) if c.text() == "Start automatically on login")
check("Settings box shows the same", chk.isChecked() is want_on)
chk.click()
check("click flips the entry, the box and the saved preference",
      entry_on() is (not want_on) and chk.isChecked() is (not want_on) and saved_pref() is (not want_on))
chk.click()
check("click back restores them",
      entry_on() is want_on and chk.isChecked() is want_on and saved_pref() is want_on)
check("no warning on the way", not warnings)

shutil.rmtree(_SB, ignore_errors=True)
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
