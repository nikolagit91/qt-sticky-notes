"""O-19: the three Yes/No confirmations (empty Trash, import over the limit,
restore a backup) used QMessageBox's standard buttons, whose labels come from
Qt — the app loads no Qt translations, so they read "Yes"/"No" (or the
system's language) under a Croatian question. They must use the app language.

Real path, app in Croatian: each confirmation is triggered the way a user does
it; QMessageBox.exec is intercepted to read the button labels and answer No."""
import sys, os, tempfile, atexit, shutil, json
_SB = tempfile.mkdtemp(prefix="sn_yesno_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
with open(os.path.join(_DATA, "settings.json"), "w") as fh:
    json.dump({"language": "hr"}, fh)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtWidgets import QMessageBox, QApplication, QFileDialog, QPushButton, QListWidget
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

seen = []
def fake_exec(self):
    y, n = self.button(QMessageBox.StandardButton.Yes), self.button(QMessageBox.StandardButton.No)
    seen.append((y.text() if y else None, n.text() if n else None))
    return QMessageBox.StandardButton.No
QMessageBox.exec = fake_exec

from sticky_notes.app import StickyNotesApp
from sticky_notes import app_storage
from sticky_notes.i18n import tr
app = StickyNotesApp(sys.argv[:1])
want = (tr("Yes"), tr("No"))
check("Croatian Yes/No differ from English", want == ("Da", "Ne"), repr(want))

def last(label):
    got = seen[-1] if seen else None
    check(f"{label}: buttons {got}", got == want)

# 1. empty Trash
t = app.create_new_note("t"); app.move_note_to_trash(t.note_id)
app.show_manager(); app._manager._delete_all_trash()
last("Delete All (Trash)")

# 2. import over the limit (limit lowered so one free slot remains)
app_storage.ACTIVE_LIMIT = len(app.notes) + 1
path = os.path.join(_SB, "two.json")
json.dump([{"content": "a"}, {"content": "b"}], open(path, "w"))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, ""))
app._import_notes(None)
last("Import over the limit")

# 3. restore a backup
app._force_backup()
app.show_backups()
dlg = [w for w in app._open_windows if w.isVisible()][-1]
dlg.findChild(QListWidget).setCurrentRow(0)
next(b for b in dlg.findChildren(QPushButton) if b.text() == tr("Restore selected")).click()
last("Restore from Backup")

# 4. export onto a file that exists once the extension is added (T71)
from sticky_notes.note_dialogs import export_path
open(os.path.join(_SB, "taken.txt"), "w").close()
count = len(seen); export_path(None, os.path.join(_SB, "taken"), "txt")
check("Replace it? was asked", len(seen) == count + 1)
last("Export over an existing file")

# 5. quit while the notes can't be written (T71)
from sticky_notes.config import DATA_FILE
app._failed_writes.add(DATA_FILE)
count = len(seen); app._confirm_close_unsaved()
check("Close anyway? was asked", len(seen) == count + 1)
last("Close with unsaved changes")
app._failed_writes.clear()

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
