"""Guard (review 2026-12 T20, T21): two confirmations/dialogs no test exercised.

T20 — Manager → Trash → "Delete All" deletes PERMANENTLY, so it asks first:
      "No" must leave the Trash untouched, only "Yes" empties it. Inverting the
      check (`== Yes` → `!= Yes`) survived the whole suite.
T21 — a note's Rename dialog opens again after it was closed. The dialog is
      WA_DeleteOnClose; `destroyed` clears the note's reference. Without that,
      the second open asked a deleted dialog isVisible() → RuntimeError, and
      Rename could never be opened again (mutant survived).
Real input: the Manager's own button, the dialog's own Cancel button.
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
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QPushButton
answer = [QMessageBox.StandardButton.No]
asked = []
def _exec(self, *a, **k):
    asked.append(self.text()); return answer[0]
QMessageBox.exec = _exec
from PyQt6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import TRASH_FILE
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
caught = []
sys.excepthook = lambda t, v, tb: caught.append(f"{t.__name__}: {v}")
def pump(ms=50):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

# ── T20 ──────────────────────────────────────────────────────────────────────
for i in range(2):
    n = app.create_new_note(); n.text_edit.setPlainText(f"u smecu {i}")
    app.move_note_to_trash(n.note_id)
pump()
app.show_manager(); pump()
mgr = app._manager
btn = mgr._btn_delete_all
check("gumb Delete All postoji", btn.text() == tr("Delete All"))

answer[0] = QMessageBox.StandardButton.No
btn.click(); pump()
check("T20: potvrda je zatrazena", len(asked) == 1)
check("T20: 'No' ostavi smece netaknuto", len(app.trash_notes) == 2
      and len(json.load(open(TRASH_FILE, encoding="utf-8"))) == 2)

answer[0] = QMessageBox.StandardButton.Yes
btn.click(); pump()
check("T20: 'Yes' isprazni smece", app.trash_notes == []
      and json.load(open(TRASH_FILE, encoding="utf-8")) == [])

# ── T21 ──────────────────────────────────────────────────────────────────────
note = app.create_new_note(); pump()
note._open_rename_dialog(); pump()
first = note._rename_dlg
check("T21: preimenovanje otvoreno prvi put", first is not None and first.isVisible())
cancel = next(b for b in first.findChildren(QPushButton) if b.text() == tr("Cancel"))
cancel.click(); pump()                              # WA_DeleteOnClose → destroyed
check("T21: nakon Cancel referenca ociscena", note._rename_dlg is None)
note._open_rename_dialog(); pump()
check("T21: preimenovanje se otvori i DRUGI put",
      note._rename_dlg is not None and note._rename_dlg.isVisible() and not caught)
if caught: print("        ", caught[-1])

sys.excepthook = sys.__excepthook__
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
