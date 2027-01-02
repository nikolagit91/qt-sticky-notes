"""Restore All brings notes back in the order they were put away (review 2026-12 O-155).

Trash and Archive show the last one put away on top, and Restore All went from
the top down: notes 1 to 10, deleted one after another, came back as 10 to 1.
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
app.show_manager(); pump()
m = app._manager
import sticky_notes.config as cfg_mod
def active():
    return [n.text_edit.toPlainText().strip() for n in app.notes.values()]
def nid(text):
    return next(i for i, n in app.notes.items() if n.text_edit.toPlainText().strip() == text)
def click(b):
    QTest.mouseClick(b, Qt.MouseButton.LeftButton); pump()
names = [str(i) for i in range(1, 7)]
for t in names:
    app.create_new_note(content=t)
pump()

for where, put, tab, button in (
        ("Trash", app.move_note_to_trash, 2, m._btn_restore_all),
        ("Archive", app.archive_note, 1, m._btn_arch_restore_all)):
    for t in names:
        put(nid(t))
    pump(); m.tabs.setCurrentIndex(tab); pump()
    check(f"setup: all in {where}", active() == [], active())
    click(button)
    check(f"{where}: back in the order they were put away", active() == names, active())

# No room for all: still the last ones put away come back, in their order.
for t in names:
    app.move_note_to_trash(nid(t))
pump(); m.tabs.setCurrentIndex(2); pump()
limit, cfg_mod.ACTIVE_LIMIT = cfg_mod.ACTIVE_LIMIT, 3
click(m._btn_restore_all)
cfg_mod.ACTIVE_LIMIT = limit
check("room for three: the last three put away", active() == ["4", "5", "6"], active())
check("…with one message, the rest stay in Trash", said == [tr("Partly Restored")] and len(app.trash_notes) == 3, (said, len(app.trash_notes)))
click(m._btn_restore_all)
check("the rest come after them", active() == ["4", "5", "6", "1", "2", "3"], active())

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
