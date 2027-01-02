"""Reminders that come due together refresh the Manager once (review 2026-12 O-156).

After a sleep many can be due at the same moment. Each one built the Manager's
whole list again: 20 of 50 notes held the app for 2.7 seconds. Counted in
refreshes, not in time. The list still has to show what the reminders changed.
"""
import sys, os, tempfile, atexit, shutil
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6):
        app.processEvents(); app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

from PyQt6.QtWidgets import QPushButton
from sticky_notes.i18n import tr
import time
import sticky_notes.reminders as R
R._play_alarm_sound = lambda: None
sent = []
app._reminders._notifier.send = lambda title, body, **k: (sent.append(body), 1)[1]
pump()          # the first note settles before it goes
for n in list(app.notes.values()):
    n.hide(); n.stop_timers(); n.deleteLater()
app.notes.clear()
notes = [app.create_new_note(content=f"note {i}") for i in range(6)]
pump()
app.show_manager(); pump()
m = app._manager
done, real = [], m.refresh
m.refresh = lambda: (done.append(1), real())[1]
def due(*which):
    for n in which: n._reminder = time.time() - 1
def tick():
    done.clear(); sent.clear(); app._reminders._tick(); pump()
def eyes():
    """What the eye says in each row of the list."""
    return [next(b.toolTip() for b in row.findChildren(QPushButton) if b.toolTip() in (tr("Hide Note"), tr("Show Note")))
            for row, _ in m._active_rows]

tick()
check("nothing due: the list is left alone", not done, len(done))
due(notes[0]); tick()
check("one due: one refresh", (len(done), len(sent)) == (1, 1), (len(done), len(sent)))

for n in notes: n.set_hidden(True)
m.refresh(); pump()
check("setup: every eye says hidden", eyes() == [tr("Show Note")] * 6, eyes())
due(*notes); tick()
check("six due: six notifications", len(sent) == 6, sent)
check("…one refresh", len(done) == 1, len(done))
check("…every note is shown, and so says its eye",
      all(n.isVisible() for n in notes) and eyes() == [tr("Hide Note")] * 6, eyes())
check("…and none is due any more", all(n._reminder is None for n in notes))

# One that fails (K-174) must not leave the list showing the old state.
for n in notes: n.set_hidden(True)
m.refresh(); pump()
def breaks(): raise OSError("no")
notes[5].reminder_preview = breaks
due(*notes); tick()
check("the last one fails: the rest fire, one refresh", (len(sent), len(done)) == (5, 1), (len(sent), len(done)))
check("…and the list is up to date", eyes() == [tr("Hide Note")] * 6, eyes())
notes[5].set_hidden(True); m.refresh(); pump()
due(notes[5]); tick()
check("only the failing one: shown, and so says its eye", notes[5].isVisible() and eyes() == [tr("Hide Note")] * 6, eyes())

# A Manager that can't be refreshed must not take the reminders down.
m.refresh = breaks
due(*notes[:2]); sent.clear()
try: app._reminders._tick(); ok = True
except OSError: ok = False
check("the Manager fails: both reminders fired, nothing raised", ok and len(sent) == 2, (ok, sent))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
