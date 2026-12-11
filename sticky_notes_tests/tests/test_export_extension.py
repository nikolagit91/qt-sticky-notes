"""O-52 (review 2026-12, prolaz 3, mjerenje): ekstenzija pri izvozu.

Ekstenzija se dodavala samo ako ime nije imalo NIKAKVU — „biljeska.v2” → PDF
spremljen kao „biljeska.v2” (bez .pdf; datoteka se ne otvara dvoklikom). Sad se
dodaje kad ime ne završava ekstenzijom odabranog formata.

Pravi ulaz: `_export_as` (glumljeni dijalog datoteke vrati upisano ime).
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QFileDialog, QApplication
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
_typed = [None]
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (_typed[0], ""))
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
n = app.create_new_note("bilješka za izvoz"); app._global_save_timer.stop()
n.show(); QApplication.processEvents()

cases = [("pdf", "biljeska.v2", "biljeska.v2.pdf"),
         ("txt", "verzija 1.5", "verzija 1.5.txt"),
         ("odt", "bez", "bez.odt"),
         ("png", "slika.png", "slika.png"),
         ("pdf", "VELIKA.PDF", "VELIKA.PDF")]
for i, (fmt, typed, want) in enumerate(cases):
    d = os.path.join(_SB, f"izvoz{i}"); os.makedirs(d)
    _typed[0] = os.path.join(d, typed)
    n._export_as(fmt)
    check(f"{fmt}: upisano „{typed}” → spremljeno „{want}”", os.listdir(d) == [want], os.listdir(d))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
