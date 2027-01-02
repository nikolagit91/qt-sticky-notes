"""T75 (review 2026-12, pass 9): a language the app doesn't have ("HR", typed by
hand or left by another version) means English everywhere. If the unknown code
were kept, the texts would be English anyway but dates and Qt's own texts would
follow the code: QLocale("HR") is Croatian."""
import sys, os, tempfile, atexit, shutil, json
_SB = tempfile.mkdtemp(prefix="sn_badlang_")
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
    json.dump({"language": "HR"}, fh)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtCore import QLocale
from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + str(detail)) if detail != "" and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import get_language, set_language, date_time_formats, tr
app = StickyNotesApp(sys.argv[:1])
check("app started with an unknown language runs in English", get_language() == "en", get_language())
check("Qt's default locale is English too", QLocale().language() == QLocale.Language.English, QLocale().name())
check("dates are written the English way", date_time_formats() == ("M/d/yyyy", "h:mm AP"), date_time_formats())
for bad in ("xx", "pt_BR", "", None, 5):
    set_language(bad)
    check(f"set_language({bad!r}) → English", get_language() == "en", get_language())
set_language("hr")
check("a known language still works", get_language() == "hr" and tr("Yes") == "Da", get_language())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
