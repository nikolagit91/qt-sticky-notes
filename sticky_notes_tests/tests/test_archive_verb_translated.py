"""K-104: "Archive" was ONE key used both as a noun (the Manager's Archive tab)
and as a verb (the note's right-click action, the Manager row's archive-button
tooltip). Every language translated the noun, so the action read "Arhiva" /
"Archiv" / "Archiwum" ("archive" the place) instead of "Arhiviraj" /
"Archivieren" / "Zarchiwizuj". The action needs its own key.

Real path, every language: the note menu's archive action and the Manager
row's archive tooltip must not read as the Archive tab's noun."""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_archverb_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtWidgets import QMessageBox, QApplication, QMenu, QPushButton
from PyQt6.QtCore import QEvent
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

captured = []
QMenu.exec = lambda self, *a, **k: captured.append([x.text() for x in self.actions()])

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import set_language, LANGUAGES, tr

app = StickyNotesApp(sys.argv[:1])
n = app.create_new_note("x")
app.show_manager(); m = app._manager
for code, _ in LANGUAGES:
    set_language(code)
    noun = tr("Archive")                      # the Manager tab
    captured.clear(); n._open_note_menu()
    acts = captured[0]
    action = acts[acts.index(tr("Move to Trash")) - 1]
    check(f"[{code}] note menu action {action!r} is not the tab noun {noun!r}", action != noun)
    m.refresh()
    for _ in range(3):
        QApplication.processEvents(); QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    tips = {b.toolTip() for b in m.findChildren(QPushButton) if b.isVisibleTo(m)}
    check(f"[{code}] Manager archive tooltip is the action, not the noun",
          action in tips and noun not in tips, f"tips={sorted(t for t in tips if t)}")

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
