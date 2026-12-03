# Review 2026-11 K-95: an unreadable settings.json used to be dropped silently —
# defaults loaded, no message, no copy — and the first change of any setting
# overwrote the original for good (language, hotkeys, theme, fonts lost).
# Notes already had recovery + a message for the same case; settings now keep
# the damaged file as settings.json.corrupt-<ts> and say so in the same message.
#
# Each scenario needs a fresh app, so the test re-runs itself per scenario.
import sys, os, json, glob, subprocess, tempfile, shutil

SCENARIO = sys.argv[1] if len(sys.argv) > 1 else None

if SCENARIO is None:
    fails = []
    for sc in ("bad_json", "not_object", "valid"):
        r = subprocess.run([sys.executable, "-u", os.path.abspath(__file__), sc],
                           capture_output=True, text=True, timeout=120)
        print(f"── {sc}")
        for line in r.stdout.splitlines():
            if "PASS" in line or "FAIL" in line:
                print(line)
        if r.returncode != 0:
            fails.append(sc)
            if "Traceback" in r.stderr:
                print(r.stderr[-1500:])
    print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
    sys.exit(1 if fails else 0)

_SB = tempfile.mkdtemp(prefix="sn_test_")
import atexit; atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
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

from sticky_notes.config import SETTINGS_FILE
os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
good = {"theme": "dark", "language": "hr", "font_size": 16}
if SCENARIO == "bad_json":
    original = json.dumps(good, indent=2)[:-2] + ",\n}"   # zarez viška
elif SCENARIO == "not_object":
    original = json.dumps([good])
else:
    original = json.dumps(good, indent=2)
open(SETTINGS_FILE, "w", encoding="utf-8").write(original)

shown = []
from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.exec = lambda self, *a, **k: shown.append(self.informativeText()) or 0
QMessageBox.information = staticmethod(lambda *a, **k: None)

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
for _ in range(10):
    QApplication.processEvents()

kept = glob.glob(SETTINGS_FILE + ".corrupt-*")
if SCENARIO == "valid":
    check("ispravne postavke učitane (hr, 16)", app._language == "hr" and app._default_font_size == 16)
    check("nema .corrupt kopije", kept == [])
    check("nema poruke", shown == [])
else:
    check("oštećena datoteka sačuvana kao settings.json.corrupt-*", len(kept) == 1)
    check("kopija ima izvorni sadržaj",
          len(kept) == 1 and open(kept[0], encoding="utf-8").read() == original)
    check("poruka o oporavku spominje settings.json",
          len(shown) == 1 and "settings.json" in shown[0])
    app._set_theme_mode("dark")          # prva promjena postavke
    check("nakon promjene postavke kopija i dalje netaknuta",
          len(kept) == 1 and open(kept[0], encoding="utf-8").read() == original)
    check("novi settings.json je ispravan JSON objekt",
          isinstance(json.load(open(SETTINGS_FILE, encoding="utf-8")), dict))

sys.exit(1 if fails else 0)
