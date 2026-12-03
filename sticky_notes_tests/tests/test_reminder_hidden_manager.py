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

from PyQt6.QtWidgets import QApplication, QMessageBox, QPushButton
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
QMessageBox.exec        = lambda self, *a, **k: QMessageBox.StandardButton.Ok

from sticky_notes.app import StickyNotesApp
import sticky_notes.reminders as rem
app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
rem._play_alarm_sound = lambda: None
app._reminders._notifier.send = lambda *a, **k: None

from PyQt6.QtCore import QEvent
def pump():
    # Manager.refresh() deleteLater()s the old rows; outside app.exec() that
    # only happens when DeferredDelete events are flushed explicitly.
    for _ in range(5):
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

# Review 2026-11 O-15: a reminder firing on a HIDDEN note shows it, but the open
# Manager kept the "hidden" eye — and a click on that eye (which acts on the
# real window state) hid the note again.

note = app.create_new_note(); note.text_edit.setPlainText("zubar")
note.set_hidden(True); pump()
app.show_manager(); pump()

def eye():
    btns = [b for b in app._manager.findChildren(QPushButton)
            if b.toolTip() in ("Hide Note", "Show Note") and b.isVisibleTo(app._manager)]
    return btns[0] if len(btns) == 1 else None

check("prije: Manager pokazuje skrivenu", eye() is not None and eye().toolTip() == "Show Note")
note._reminder = time.time() - 1
app._reminders._tick(); pump()
check("podsjetnik pokazao bilješku", note.isVisible() and note._hidden is False)
check("Manager sad kaže vidljiva (Hide Note)", eye() is not None and eye().toolTip() == "Hide Note")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
