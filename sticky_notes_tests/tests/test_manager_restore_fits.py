"""K-103: the "Restore" button on Archive/Trash rows had a fixed 68 px width, so
the German "Wiederherstellen" and Russian "Восстановить" were cut off on both
sides ("ederherstel", "осстановит").

Real path: one archived and one trashed note, Manager rows rebuilt in every
language; each Restore button must be at least as wide as its text needs."""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_restfit_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtWidgets import QMessageBox, QApplication, QPushButton
from PyQt6.QtCore import QEvent
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import set_language, LANGUAGES, tr

app = StickyNotesApp(sys.argv[:1])
a = app.create_new_note("archived one"); app.archive_note(a.note_id)
t = app.create_new_note("trashed one");  app.move_note_to_trash(t.note_id)
app.show_manager()
m = app._manager
for code, _ in LANGUAGES:
    set_language(code)
    m.refresh()
    for _ in range(3):
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    btns = [b for b in m.findChildren(QPushButton) if b.text() == tr("Restore")]
    cut = [f"{b.width()}<{b.sizeHint().width()}" for b in btns if b.width() < b.sizeHint().width()]
    check(f"[{code}] {len(btns)} Restore button(s) fit {tr('Restore')!r}", len(btns) == 2 and not cut,
          f"found {len(btns)}; {cut}")

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
