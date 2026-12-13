"""Guard (review 2026-12 K-162): "Snooze 10 min" on a reminder notification acts
on the note as it is NOW, not on the window it had when the notification fired.

Before: the notification's callback held the note WIDGET (lambda n=note). If the
note was archived and restored meanwhile (a new widget), Snooze went to the dead
one — silently lost, plus a RuntimeError traceback. Trash/Archive: the note is
put away, so Snooze does nothing (and must not raise).
Path: the very callback handed to the notifier — what the D-Bus
ActionInvoked slot calls when the button is clicked.
"""
import sys, os, time, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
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

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import QCoreApplication, QEvent
from sticky_notes.app import StickyNotesApp
import sticky_notes.reminders as rem

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
rem._play_alarm_sound = lambda: None
callbacks = []
app._reminders._notifier.send = lambda *a, **k: (callbacks.append(k.get("on_action")), 7)[1]

def settle():
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

def fire(text):
    n = app.create_new_note(); n.text_edit.setPlainText(text)
    n.set_reminder(time.time() - 5)
    app._reminders._tick()
    return n.note_id, callbacks[-1]

def snooze(cb):
    """Click Snooze; report an exception instead of dying (Qt only prints it)."""
    try:
        cb("snooze"); return None
    except Exception as e:
        return f"{type(e).__name__}: {e}"

# archived, then restored → a NEW widget; Snooze must reach it
nid, cb = fire("arhiva pa vraceno")
app.archive_note(nid); settle()
app.unarchive_note(next(d for d in app.archived_notes if d["id"] == nid)); settle()
err = snooze(cb)
live = app.notes.get(nid)
check("K-162: vracena biljeska je aktivna", live is not None)
check("K-162: Snooze bez iznimke", err is None)
if err: print("        ", err)
check("K-162: Snooze postavio podsjetnik na ZIVU biljesku (~+10 min)",
      live is not None and live._reminder is not None
      and abs(live._reminder - (time.time() + rem._SNOOZE_SECONDS)) < 5)

# in the Trash / Archive → nothing happens, no exception
for where in ("smece", "arhiva"):
    nid, cb = fire(where)
    if where == "smece": app.move_note_to_trash(nid)
    else: app.archive_note(nid)
    settle()
    err = snooze(cb)
    check(f"K-162: {where} — Snooze bez iznimke", err is None)
    if err: print("        ", err)
    rec = next(d for d in app.trash_notes + app.archived_notes if d["id"] == nid)
    check(f"K-162: {where} — maknuta biljeska ostaje bez podsjetnika", not rec.get("reminder"))

# still active → Snooze works as before
nid, cb = fire("aktivna")
check("aktivna: Snooze bez iznimke", snooze(cb) is None)
check("aktivna: podsjetnik postavljen", app.notes[nid]._reminder is not None)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
