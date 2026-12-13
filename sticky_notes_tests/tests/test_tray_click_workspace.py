"""Fallback tray icon (QSystemTrayIcon, desktops without Ayatana): a left click
toggles — hide all when notes are shown HERE, otherwise Show All (review
2026-12, pass 2, O-70 / N4).

The bug: the click asked `any(n.isVisible())` over every note, so with the
only visible notes sitting on ANOTHER workspace a click hid them instead of
showing this workspace's notes — and the next click was needed to do what the
first should have. "Shown here" now uses the same test as Show All
(_on_current_workspace). Unreachable on GNOME (Ayatana, no click) — reachable
on a desktop that falls back to the Qt tray.

Workspaces are faked through x11.get_desktop / current_desktop, like
test_manager_pulls_here.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_trayclick_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QSystemTrayIcon
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
from sticky_notes import x11

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app._start_tray_raise_session = lambda notes: None     # no raising offscreen

here  = app.create_new_note(content="on this workspace")
there = app.create_new_note(content="on another workspace")
app.processEvents()

desk = {here: 0, there: 1}
x11.get_desktop     = lambda wid: {int(n.winId()): d for n, d in desk.items()}.get(wid)
x11.current_desktop = lambda: 0

CLICK = QSystemTrayIcon.ActivationReason.Trigger
def click():
    app._on_tray_click(CLICK); app.processEvents()

# only the other workspace's note is shown
here.set_hidden(True); app.processEvents()
check("setup: only the note on the other workspace is visible",
      there.isVisible() and not here.isVisible())
click()
check("click: this workspace's note is shown (Show All)", here.isVisible())
check("…and the other workspace's note is left alone (not hidden)", there.isVisible())

click()
check("click again with a note shown here: everything hidden (Hide All)",
      not here.isVisible() and not there.isVisible())
click()
check("click again with nothing shown: Show All shows this workspace's note", here.isVisible())

app._on_tray_click(QSystemTrayIcon.ActivationReason.Context); app.processEvents()
check("right click (context menu) changes nothing", here.isVisible())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
