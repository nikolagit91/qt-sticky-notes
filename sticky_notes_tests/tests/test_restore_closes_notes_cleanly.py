"""Guard (review 2026-12 O-62): restoring a backup tears the live notes down the
same way Trash/Archive do (_close_note_widget): timers stopped, Rename/Reminder
dialogs closed — not just hide() + deleteLater().

Before: _reload_all_from_disk was the one path that skipped it, so a note's
pending timers kept running on the outgoing widget until Qt deleted it, and a
Rename dialog opened from the Manager stayed open for a note that was gone.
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer
from PyQt6 import sip
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False

def pump(ms=50):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

old = next(iter(app.notes.values()))
old.text_edit.setPlainText("u backupu"); app._do_save()
app._force_backup(); pump()
tag = app.list_backups()[0]["tag"]

app.show_manager(); pump()
old._open_rename_dialog(parent=app._manager); pump()
dlg = old._rename_dlg
timers = [old._save_timer, old._snap_timer, old._hide_debounce, old._reveal_dwell]
for t in timers:
    t.start(9000)
check("prije vracanja: timeri stare biljeske rade, dijalog otvoren",
      all(t.isActive() for t in timers) and dlg.isVisible())

check("vracanje backupa uspjelo", app.restore_backup(tag))
# BEFORE Qt deletes the old widget: it must already be shut down
check("O-62: timeri stare biljeske zaustavljeni odmah",
      not any((not sip.isdeleted(t)) and t.isActive() for t in timers))
check("O-62: dijalog preimenovanja zatvoren",
      sip.isdeleted(dlg) or not dlg.isVisible())
pump()
check("vraceni sadrzaj ucitan",
      any("u backupu" in n.text_edit.toPlainText() for n in app.notes.values()))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
