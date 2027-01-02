"""The Manager builds its list once per action (review 2026-12 K-277).

Restore All built the whole list again after EVERY note it brought back: 50
notes froze the app for 7 to 10 seconds. Trash, Archive and Restore on one row
built it twice. Counted in rows made, not in time.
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

from PyQt6.QtWidgets import QPushButton, QMessageBox
from sticky_notes.i18n import tr
said = []
QMessageBox.information = staticmethod(lambda parent, title, text, *a, **k: said.append(title))
for n in list(app.notes.values()):
    n.hide(); n.stop_timers(); n.deleteLater()
app.notes.clear()
for i in range(6):
    app.create_new_note(content=f"note {i}")
pump()
app.show_manager(); pump()
m = app._manager
made = []
build = m._make_note_row
m._make_note_row = lambda data, kind: (made.append(kind), build(data, kind=kind))[1]
def total():
    return len(app.notes) + len(app.archived_notes) + len(app.trash_notes)
def shown():
    return len(m._active_rows), len(m._archived_rows), len(m._trash_rows)
def real():
    return len(app.notes), len(app.archived_notes), len(app.trash_notes)
def once(name, do):
    made.clear(); do(); pump()
    check(f"{name}: the list is built once", len(made) == total(), (len(made), total()))
    check(f"{name}: and shows what there is", shown() == real(), (shown(), real()))
def press(rows, *names):
    b = next(b for b in rows[0][0].findChildren(QPushButton) if b.toolTip() in names or b.text() in names)
    QTest.mouseClick(b, Qt.MouseButton.LeftButton)

once("Move to Trash (active)", lambda: press(m._active_rows, tr("Move to Trash")))
once("Archive Note", lambda: press(m._active_rows, tr("Archive Note")))
m.tabs.setCurrentIndex(1); pump()
once("Move to Trash (archive)", lambda: press(m._archived_rows, tr("Move to Trash")))
m.tabs.setCurrentIndex(2); pump()
once("Restore (trash)", lambda: press(m._trash_rows, tr("Restore")))
m.tabs.setCurrentIndex(0); pump()
for _ in range(4):
    press(m._active_rows, tr("Move to Trash")); pump()
check("setup: five notes in Trash", len(app.trash_notes) == 5, real())
order = [d["id"] for d in app.trash_notes]
m.tabs.setCurrentIndex(2); pump()
once("Restore All (trash)", lambda: QTest.mouseClick(m._btn_restore_all, Qt.MouseButton.LeftButton))
check("Restore All brings every note back",
      not app.trash_notes and set(list(app.notes)[-5:]) == set(order), real())
check("the notes are on the desktop", all(n.isVisible() for n in app.notes.values()))
m.tabs.setCurrentIndex(0); pump()
for _ in range(3):
    press(m._active_rows, tr("Archive Note")); pump()
m.tabs.setCurrentIndex(1); pump()
once("Restore All (archive)", lambda: QTest.mouseClick(m._btn_arch_restore_all, Qt.MouseButton.LeftButton))
check("no message was shown", said == [], said)

# A restore that fails half way: the list shows what was done, and goes on working.
for _ in range(3):
    app.move_note_to_trash(next(iter(app.notes))); pump()
real_restore, calls = app.restore_from_trash, []
def breaks(data):
    calls.append(data)
    if len(calls) == 2:
        raise OSError("disk full")
    return real_restore(data)
made.clear()
try:
    m._bulk_restore(app.trash_notes, breaks)
    check("the failure is not hidden", False)
except OSError:
    pass
pump()
check("after a failure the list shows what was restored", shown() == real() and made, (shown(), real()))
once("the next action", lambda: app.move_note_to_trash(next(iter(app.notes))))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
