"""Manager: the per-row "Restore" button in the Archive and in the Trash tab
brings that one note back to Active — out of its list, into no other list,
on screen and on disk (review 2026-11 O-35, mutant S19).

Each row picks its restore function by tab (unarchive_note for Archive,
restore_from_trash for Trash). Measured: swapping the two passed the whole
suite, and on that build a restored note silently stayed in its old list too —
a duplicate that comes back after every restart.
"""
import sys, os, json, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_rowrest_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QPushButton, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE, TRASH_FILE, ARCHIVE_FILE
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])

def settle():
    # Rebuilt Manager rows are deleteLater()'d; without an event loop they would
    # linger with GC-cleared lambdas, so flush the deletions too.
    for _ in range(4):
        app.processEvents(); QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

def ids_on_disk(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [d.get("id") for d in json.load(f)]
    except FileNotFoundError:
        return []

a = app.create_new_note(content="from the archive")
t = app.create_new_note(content="from the trash")
settle()
aid, tid = a.note_id, t.note_id
app.archive_note(aid)
t._move_to_trash()
settle()
check("setup: one note archived, one in Trash, neither active",
      [d["id"] for d in app.archived_notes] == [aid] and [d["id"] for d in app.trash_notes] == [tid]
      and aid not in app.notes and tid not in app.notes)

app.show_manager(); settle()
m = app._manager
for tab, rows, nid, src, other, text in (
        (1, "_archived_rows", aid, "archived_notes", "trash_notes", "from the archive"),
        (2, "_trash_rows",    tid, "trash_notes", "archived_notes", "from the trash")):
    where = src.split("_")[0]
    m.tabs.setCurrentIndex(tab); settle()
    row = getattr(m, rows)[0][0]
    btn = next(b for b in row.findChildren(QPushButton) if b.text() == tr("Restore"))
    QTest.mouseClick(btn, Qt.MouseButton.LeftButton); settle()
    app._do_save()
    n = app.notes.get(nid)
    check(f"{where}: Restore → the note is active", n is not None)
    check(f"{where}: …with its text", n is not None and text in n.text_edit.toPlainText(),
          n and n.text_edit.toPlainText())
    check(f"{where}: …and shown", n is not None and n.isVisible())
    check(f"{where}: …gone from its old list", all(d["id"] != nid for d in getattr(app, src)),
          [d["id"] for d in getattr(app, src)])
    check(f"{where}: …and not put in the other list", all(d["id"] != nid for d in getattr(app, other)),
          [d["id"] for d in getattr(app, other)])
    disk = ids_on_disk(DATA_FILE) + ids_on_disk(ARCHIVE_FILE) + ids_on_disk(TRASH_FILE)
    check(f"{where}: …and on disk it exists exactly once, as active",
          disk.count(nid) == 1 and nid in ids_on_disk(DATA_FILE), disk)
    check(f"{where}: …the Manager no longer lists it there", getattr(m, rows) == [],
          len(getattr(m, rows)))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
