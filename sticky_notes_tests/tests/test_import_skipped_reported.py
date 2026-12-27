"""Guard (review 2026-12 K-181): an import says how many notes it could not read.

A file with three notes, two of them damaged, ended with "Notes imported: 1" and
nothing else — the reason was printed to the terminal only. Someone who deletes
the file after "Import Complete" loses the other two.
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

from PyQt6.QtWidgets import QFileDialog, QMessageBox
said = []
QMessageBox.information = staticmethod(lambda p, t, x, *a, **k: said.append(("information", t, x)))
QMessageBox.warning     = staticmethod(lambda p, t, x, *a, **k: said.append(("warning", t, x)))
QMessageBox.exec        = lambda self, *a, **k: QMessageBox.StandardButton.Yes
from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import LANGUAGES, set_language, tr

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
path = os.path.join(_SB, "u.json")
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, ""))
GOOD = {"content": "dobra", "geometry": [10, 10, 300, 200]}
BAD = [{**GOOD, "title": 5}, {**GOOD, "geometry": ["a", 1, 2, 3]}]

def run(records):
    json.dump(records, open(path, "w")); said.clear(); before = len(app.notes)
    app._import_notes(None)
    return len(app.notes) - before, list(said)

n, msg = run([GOOD, *BAD])
check("setup: one of three can be read", n == 1, n)
check("K-181: the message names both numbers", len(msg) == 1 and "Notes imported: 1" in msg[0][2]
      and "Could not be imported: 2" in msg[0][2], msg)
check("K-181: it is a warning, not a plain 'complete'", msg[0][0] == "warning", msg)
n, msg = run(BAD)
check("K-181: none could be read → Import Failed, with the number",
      n == 0 and msg[0][:2] == ("warning", "Import Failed") and "Could not be imported: 2" in msg[0][2], msg)
n, msg = run([GOOD, GOOD])
check("all fine → as before, no mention of skipped ones",
      msg == [("information", "Import Complete", "Notes imported: 2")], msg)
for code, _ in LANGUAGES:
    set_language(code)
    if code != "en":
        check(f"translated: {code}", tr("Could not be imported: {}") != "Could not be imported: {}"
              and "{}" in tr("Could not be imported: {}"))
set_language("en")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
