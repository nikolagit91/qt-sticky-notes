"""Guard (review 2026-12 K-163): a note's Rename dialog closes when the note
goes away (Trash, Archive).

The Manager opens Rename as ITS child (so the WM doesn't pull the note
forward), so the dialog did not die with the note: it stayed open for a note
that no longer existed, and "Save" raised RuntimeError and wrote nothing.
Real path: the Manager's own rename entry point, then the note is moved.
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
from PyQt6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer
from PyQt6 import sip
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
caught = []
sys.excepthook = lambda t, v, tb: caught.append(f"{t.__name__}: {v}")

def pump(ms=50):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

def gone(w):
    return sip.isdeleted(w) or not w.isVisible()

app.show_manager(); pump()
mgr = app._manager

for how in ("smece", "arhiva"):
    n = app.create_new_note(); n.text_edit.setPlainText(f"K-163 {how}"); pump()
    n._open_rename_dialog(parent=mgr); pump()           # what the Manager row menu calls
    dlg = n._rename_dlg
    check(f"{how}: dijalog preimenovanja otvoren iz Managera", dlg is not None and dlg.isVisible())
    check(f"{how}: dijalog je dijete Managera (zato ne umire s biljeskom)", dlg.parent() is mgr)
    if how == "smece": app.move_note_to_trash(n.note_id)
    else: app.archive_note(n.note_id)
    pump()
    check(f"K-163: {how} — dijalog preimenovanja zatvoren s biljeskom", gone(dlg))
    check(f"K-163: {how} — bez iznimke", not caught)
    if caught: print("        ", caught[-1]); caught.clear()

# reminder dialog (child of the note) — closes too
n = app.create_new_note(); pump()
n._open_reminder_dialog(); pump()
rd = n._reminder_dlg
app.move_note_to_trash(n.note_id); pump()
check("podsjetnik-dijalog zatvoren s biljeskom", gone(rd))

# the Manager itself survives
check("Manager ostao otvoren", not sip.isdeleted(mgr) and mgr.isVisible())

sys.excepthook = sys.__excepthook__
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
