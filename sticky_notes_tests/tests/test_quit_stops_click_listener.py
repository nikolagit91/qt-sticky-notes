"""Guard (O-118, review 2026-12): the app-wide click listener is off once the app quits.

Show All, the tray scroll and a second launch turn on an event filter for the whole app, and it
could still be on at Quit. On exit PyQt goes through every object left and deletes it; the filter
got an event from each dying window, PyQt made a new Python object for it in the middle of that
walk, and now and then the app crashed (after saving). The crash is a matter of luck, its cause is
not: no event may reach the filter during that clean-up.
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


import subprocess
CHILD = """
import sys, atexit
import PyQt6.QtCore                       # its clean-up is registered first, so it runs last
from PyQt6.QtCore import QTimer
from sticky_notes.app import StickyNotesApp
exiting, late = [], []
atexit.register(lambda: exiting.append(1))
real = StickyNotesApp.eventFilter
def listen(self, obj, event):
    if exiting: late.append(1); print("LATE", flush=True)
    return real(self, obj, event)
StickyNotesApp.eventFilter = listen
def main():
    app = StickyNotesApp(["sticky_notes"]); app.create_new_note(); how = sys.argv[1]
    def act():
        if how != "nothing": app.show_all_notes()
        if how == "dropped":              # another app was clicked: the notes went behind it
            for n in app.notes.values(): n._unfocusable = True
            app._end_tray_raise_session()
        print("ON" if app._tray_filter_on else "OFF", flush=True)
        QTimer.singleShot(100, app._quit_now if how == "signal" else app.quit_app)
    QTimer.singleShot(200, act)
    r = app.exec(); print("LEFT", len(app.notes), flush=True); return r
sys.exit(main())
"""
def run(how):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p), PYTHONMALLOC="debug")
    p = subprocess.run([sys.executable, "-c", CHILD, how], env=env, capture_output=True, text=True, timeout=60)
    return p.stdout.split("\n"), p.returncode
for how, name in (("raised", "Show All, then Quit"), ("dropped", "Show All, another app clicked, then Quit"),
                  ("signal", "Show All, then a logout (SIGTERM)"), ("nothing", "no Show All: Quit")):
    out, code = run(how)
    check(f"{name}: setup", ("ON" if how != "nothing" else "OFF") in out and any(l.startswith("LEFT") for l in out), out[:5])
    check(f"{name}: no event reaches the listener on the way out", "LATE" not in out, f"{out.count('LATE')} events")
    check(f"{name}: a clean exit", code == 0, code)

# while the app runs, the listener works as before — also when a Quit was called off
from sticky_notes.app import StickyNotesApp
heard = []; real = StickyNotesApp.eventFilter
StickyNotesApp.eventFilter = lambda self, obj, event: heard.append(1) or real(self, obj, event)
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
def pump():
    for _ in range(5): app.processEvents()
a, b = app.create_new_note(), app.create_new_note(); pump()
app._confirm_close_unsaved = lambda: False          # "Close anyway?" — No
app.show_all_notes(); app.quit_app(); pump(); heard.clear(); a.setWindowTitle("x"); pump()
check("Quit called off: the listener stays on", heard and len(app._tray_raised) >= 2, (len(heard), app._tray_raised))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
