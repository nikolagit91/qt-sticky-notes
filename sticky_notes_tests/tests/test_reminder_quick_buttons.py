"""T73 (review 2026-12, pass 9): no test would have noticed "In 8 hours" setting
nine. Each quick button in the reminder dialog must set the time its label
says, measured from the click, and the six stand in two columns, shortest first.

Real path: open the dialog, click the button, read the note's reminder."""
import sys, os, tempfile, atexit, shutil, json
_SB = tempfile.mkdtemp(prefix="sn_remquick_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
with open(os.path.join(_DATA, "settings.json"), "w") as fh:
    json.dump({"language": "en"}, fh)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import time
from PyQt6.QtWidgets import QMessageBox, QApplication, QPushButton
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + str(detail)) if detail != "" and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
n = app.create_new_note("x")
n.show()

def buttons():
    n._open_reminder_dialog(); QApplication.processEvents()
    return [b for b in n._reminder_dlg.findChildren(QPushButton) if b.text().startswith("In ")]

def seconds(label):                       # "In 30 min", "In 1 hour", "In 8 hours"
    _, count, unit = label.split()
    return int(count) * (60 if unit == "min" else 3600)

boxes = {b.text(): b.geometry() for b in buttons()}
labels = list(boxes)
check("the six quick options", sorted(map(seconds, labels)) == [600, 1800, 3600, 10800, 28800, 86400], labels)
reading = sorted(labels, key=lambda t: (boxes[t].y(), boxes[t].x()))
check("read row by row they go from shortest to longest", reading == sorted(labels, key=seconds), reading)
cells = [(boxes[t].x(), boxes[t].y()) for t in labels]
check("three rows of two, each in its own cell",
      len(set(cells)) == 6 and len({x for x, _ in cells}) == 2 and len({y for _, y in cells}) == 3, cells)
n._reminder_dlg.close(); QApplication.processEvents()

for label in labels:
    b = next(b for b in buttons() if b.text() == label)
    before = time.time(); b.click(); after = time.time()
    got = n._reminder
    check(f"{label!r} sets exactly that", got is not None and before - 1 <= got - seconds(label) <= after + 1,
          None if got is None else round(got - before))
    QApplication.processEvents()

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
