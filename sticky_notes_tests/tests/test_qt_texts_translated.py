"""K-108: Qt's own texts — the right-click menu in a note and in every input
field (Undo/Cut/Copy/Paste/…), a message box's OK, the colour and font pickers —
stayed English in every language: the app never loaded Qt's translations, though
they ship for all ten app languages (package qt6-translations-l10n, which Qt's
core library recommends).

Real path, app in Croatian: the note editor's own context menu and a plain line
edit's must not carry the English labels. If the Qt translation file isn't
installed on this machine the check is skipped (the app then stays English, as
before)."""
import sys, os, tempfile, atexit, shutil, json
_SB = tempfile.mkdtemp(prefix="sn_qttr_")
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

from PyQt6.QtCore import QLibraryInfo
from PyQt6.QtWidgets import QMessageBox, QLineEdit
QMessageBox.information = staticmethod(lambda *a, **k: None)

_QM = os.path.join(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath), "qtbase_hr.qm")
if not os.path.exists(_QM):
    print(f"  SKIP   Qt translations not installed ({_QM})")
    sys.exit(0)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])

ENGLISH = {"Undo", "Redo", "Cut", "Copy", "Paste", "Delete", "Select All"}

def labels(menu):
    return [a.text().split("\t")[0].replace("&", "") for a in menu.actions() if a.text()]

note = next(iter(app.notes.values()), None) or app.create_new_note()
shown = labels(note.text_edit.createStandardContextMenu())
check("note editor right-click menu is not English", not (ENGLISH & set(shown)), str(shown))

field = QLineEdit()   # kept alive: the menu is its child
shown = labels(field.createStandardContextMenu())
check("input field right-click menu is not English", not (ENGLISH & set(shown)), str(shown))

box = QMessageBox(); box.setStandardButtons(QMessageBox.StandardButton.Ok)
ok = box.button(QMessageBox.StandardButton.Ok).text().replace("&", "")
check("message box OK is in the app language", ok != "OK", ok)

print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAIL'}")
sys.exit(1 if fails else 0)
