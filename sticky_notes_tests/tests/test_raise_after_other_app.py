"""Show All and the tray scroll raise the notes at the FIRST try (review 2026-12 K-274).

While the user works in another (Wayland) app, the X server time Qt knows is that of
the last event OUR windows got. activateWindow() sends it along, and GNOME refuses a
window that asks with a time older than the user's last action: it is only marked as
"demands attention" and stays behind. The second try worked, because that mark had
brought Qt a fresh time. So the app also asks the way a taskbar does, without a time.

Offscreen can't prove the stacking (measured in a real GNOME Shell); this guards who
asks, in which order, and who must NOT: a reminder may not take the keyboard away.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_raise1_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["GSETTINGS_BACKEND"] = "memory"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes import x11
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()): e.hide(); e.deleteLater()
app.notes.clear()

log, desk = [], {}
x11.activate        = lambda w: log.append(("activate", w)) or True
x11.set_focusable   = lambda w, on: log.append(("focusable", w, on)) or True
x11.move_to_desktop = lambda w, d: log.append(("move", w, d)) or True
x11.restack_below   = lambda w: True
x11.get_desktop     = lambda w: desk.get(w, 0)
x11.current_desktop = lambda: 0

a, b, hidden, pinned = (app.create_new_note() for _ in range(4))
hidden.set_hidden(True); pinned._pinned = True
wid = lambda w: int(w.winId())
def asked(f, *args):
    log.clear(); f(*args); return [e[1] for e in log if e[0] == "activate"]

check("tray scroll: every raised note asks", asked(app.raise_visible_notes) == [wid(a), wid(b)], log)
check("Show All: all of them", asked(app.show_all_notes) == [wid(a), wid(b), wid(hidden), wid(pinned)], log)
desk[wid(b)] = 1
check("a note on another workspace doesn't (it would switch the user there)",
      wid(b) not in asked(app.show_all_notes) and wid(b) not in asked(app.raise_visible_notes), log)
asked(app.show_all_notes_here); mine = [e[0] for e in log if e[1] == wid(b)]
check("Show All in the Manager: moved here first, then it asks", mine == ["move", "activate"], mine)
desk.clear()

app._drop_note(a); asked(app.reveal_note, a); mine = [e for e in log if e[1] == wid(a)]
check("a dropped note gets its focus back first", mine == [("focusable", wid(a), True), ("activate", wid(a))], mine)

app.show_manager()
check("an open Manager asks", asked(app.show_manager) == [wid(app._manager)], log)
app.show_settings(); dlg = app._open_windows[-1]
check("open Settings ask", asked(app.show_settings) == [wid(dlg)], log)

check("a reminder doesn't: it shows up, the keyboard stays where it is", asked(a._surface_for_reminder) == [], log)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
