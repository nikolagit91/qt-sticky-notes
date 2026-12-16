"""Guard (review 2026-12 K-174): one bad reminder must not silence the others.

A reminder stored as text in notes.json ("1734567890" — hand edit, or imported
JSON from another tool) reached the scheduler raw: `str <= float` raised on every
tick and no reminder AFTER that note ever fired, without a word. Other unusable
values keep the note from opening: its record stays unchanged in the file and the
user is told (K-99) — that stays so. Now a time written as text is read as that
time, and a failure while firing one reminder leaves the rest of the tick running.
"""
import sys, os, json, time, tempfile, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from sticky_notes.config import DATA_FILE
from sticky_notes.note_model import NoteData
now = time.time()
future, past = now + 3600, now - 60
# name: (stored value, expected reminder after load)
VALUES = {
    "future as text": (str(future), future),
    "whole as text":  (str(int(future)), int(future)),     # this one opened, then broke every tick
    "int kept":       (int(future), int(future)),
    "float kept":     (future, future),
    "none":           (None, None),
}
UNUSABLE = {"words": "sutra", "empty": "", "nan text": "nan", "infinity": float("inf"), "list": [future]}
records = []
for i, (name, (val, _)) in enumerate(VALUES.items()):
    rec = NoteData(id=f"n{i}", content=name).to_dict(); rec["reminder"] = val
    records.append(rec)
for name, val in UNUSABLE.items():
    rec = NoteData(id="bad " + name, content=name).to_dict(); rec["reminder"] = val
    records.append(rec)
for nid, val in (("due-text", str(past)), ("due-last", past)):      # AFTER every bad one
    rec = NoteData(id=nid, content=nid).to_dict(); rec["reminder"] = val
    records.append(rec)
json.dump(records, open(DATA_FILE, "w"))

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
QMessageBox.exec        = lambda self, *a, **k: QMessageBox.StandardButton.Ok
import sticky_notes.reminders as rem
rem._play_alarm_sound = lambda: None
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
sent = []
app._reminders._notifier.send = lambda title, body, **k: sent.append(body) or 1

for i, (name, (_, want)) in enumerate(VALUES.items()):
    n = app.notes.get(f"n{i}")
    check(f"{name}: note opens, reminder = {'none' if want is None else 'kept'}",
          n is not None and n._reminder == want)

def on_disk():
    return {r["id"]: r for r in json.load(open(DATA_FILE, encoding="utf-8"))}
app._do_save()
disk = on_disk()
for name, val in UNUSABLE.items():
    nid = "bad " + name
    check(f"{name}: not opened, record kept unchanged (K-99)",
          nid not in app.notes and disk.get(nid, {}).get("reminder") == val and disk[nid]["content"] == name)

def tick():
    try:
        app._reminders._tick(); return None
    except Exception as e:
        return f"{type(e).__name__}: {e}"
err = tick()
check(f"tick survives bad values ({err})", err is None)
check("both due reminders fired, incl. the one stored as text", sorted(sent) == ["due-last", "due-text"])

# a failure inside one reminder must not stop the rest of the tick
sent.clear()
a, b = app.notes.get("n0"), app.notes.get("due-last")
if a is not None and b is not None:
    a.reminder_preview = lambda: (_ for _ in ()).throw(ValueError("boom"))
    a._reminder = b._reminder = past
    err = tick()
    check(f"one failing reminder does not stop the next ({err})", err is None and sent == ["due-last"])
else:
    check("notes for the isolation case loaded", False)

shutil.rmtree(_SB, ignore_errors=True)
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
