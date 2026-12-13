"""A note made WHILE a tray raise is on (global hotkey, "+", tray New Note)
joins that raise (user report 2026-12-11, option A): all notes raised by the
tray scroll, one picked by a click, then a new note by the hotkey — clicking
the new one left the old one up, clicking the old one left the new one up,
until a click on another app. The new note was not in the raise session, so
neither click dropped the other.

Also: a pinned note is never dropped (a copy of a pinned note made during a
raise is pinned right after it is created, so it joins the session too).

Window stacking itself is not observable offscreen; this guards the logic."""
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

import time
from PyQt6.QtCore import Qt, QEvent, QPointF
from PyQt6.QtGui import QMouseEvent

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from sticky_notes import x11
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

A = app.create_new_note(); B = app.create_new_note()
app._bring_to_front = lambda n: None   # WM stacking isn't observable offscreen

dropped = []
real_drop = app._drop_note
app._drop_note = lambda n: dropped.append(n)

def press(widget):
    ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier)
    app.sendEvent(widget, ev)
    app.processEvents()

def leave_app():
    real_state = app.applicationState
    app.applicationState = lambda: Qt.ApplicationState.ApplicationInactive
    app._on_app_state_changed(Qt.ApplicationState.ApplicationInactive)
    t0 = time.time()
    while time.time() - t0 < 0.6:
        app.processEvents(); time.sleep(0.02)
    app.applicationState = real_state

# ── the user's flow: raise all, pick A, then a new note by the hotkey
app.raise_visible_notes()
press(A.text_edit.viewport())
check("set-up: picking A drops B", set(dropped) == {B})
dropped.clear()
N = app.create_new_note()             # what the hotkey's IPC call runs
press(N.text_edit.viewport())
check(f"clicking the NEW note drops A (and B) ({[n is A for n in dropped]})",
      A in dropped and N not in dropped)
dropped.clear()
press(A.text_edit.viewport())
check("clicking A again drops the NEW note", N in dropped and A not in dropped)
dropped.clear()
leave_app()
check("leaving the app drops the new note with the others",
      {A, B, N} <= set(dropped))
dropped.clear()

# ── no raise on: a new note starts nothing, clicks drop nothing
M = app.create_new_note()
check("without a raise, a new note starts no session", app._tray_raised == []
      and app._tray_filter_on is False)
press(M.text_edit.viewport())
press(A.text_edit.viewport())
check("…and clicks drop nothing", dropped == [])

# ── a copy of a PINNED note made during a raise is pinned: never dropped
app._drop_note = real_drop
calls = []
real_restack, real_focusable = x11.restack_below, x11.set_focusable
x11.restack_below = lambda wid: (calls.append(wid), True)[1]
x11.set_focusable = lambda wid, on: True
P = app.create_new_note()
P._pinned = True
app._drop_note(P)
check("a pinned note is never dropped (no restack, stays focusable)",
      calls == [] and not getattr(P, "_unfocusable", False))
x11.restack_below, x11.set_focusable = real_restack, real_focusable

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
