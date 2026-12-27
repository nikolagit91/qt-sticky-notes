"""T4 (review 2026-12, prolaz 4): uvoz na granici kapaciteta i broj u poruci.

Preživjeli mutanti: P045 (`capacity <= 0` → `< 0`: puno = umjesto „već imaš
maksimum” pita „uvezi 0?”), P046 (`incoming > capacity` → `>=`: pita i kad sve
stane), P048/P080 (krivi broj u „Notes imported: N”).

Pravi ulaz: app._import_notes(parent) — gumb Import u Postavkama; datoteku
bira (glumljeni) QFileDialog, odgovor na pitanje glumljeni QMessageBox.exec.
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

EXPORT = os.path.join(_SB, "uvoz.json")
from PyQt6.QtWidgets import QMessageBox, QFileDialog
asked, infos, warns, answers = [], [], [], []
QMessageBox.exec = lambda self, *a, **k: (asked.append(self.text()),
                                          answers.pop(0) if answers else QMessageBox.StandardButton.No)[1]
QMessageBox.information = staticmethod(lambda *a, **k: infos.append(a[2]))
QMessageBox.warning = staticmethod(lambda *a, **k: warns.append(a[2]))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (EXPORT, ""))
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import ACTIVE_LIMIT
from sticky_notes.i18n import tr
Yes = QMessageBox.StandardButton.Yes

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False

def have(n):
    """Točno n aktivnih bilježaka."""
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    for i in range(n):
        app.create_new_note(f"postojeća {i}")
    app._global_save_timer.stop()

def export_file(k):
    json.dump([{"id": f"u{i}", "content": f"uvezena {i}", "geometry": [100, 100, 300, 200]}
               for i in range(k)], open(EXPORT, "w", encoding="utf-8"))

def run_import():
    asked.clear(); infos.clear(); warns.clear()
    app._import_notes(None)
    app._global_save_timer.stop()

def imported_msg(n):
    return tr("Notes imported: {}").format(n)

# sve stane točno (incoming == capacity): bez pitanja, sve uvezeno, broj točan
have(ACTIVE_LIMIT - 3); export_file(3); run_import()
check("točno do granice: ne pita", asked == [])
check("točno do granice: sve uvezeno", len(app.notes) == ACTIVE_LIMIT)
check("točno do granice: poruka kaže 3", infos == [imported_msg(3)])

# već puno (capacity == 0): upozorenje o maksimumu, bez pitanja, ništa uvezeno
have(ACTIVE_LIMIT); export_file(2); run_import()
check("puno: upozorenje, ne pita „uvezi 0?”", len(warns) == 1 and asked == [])
check("puno: ništa uvezeno", len(app.notes) == ACTIVE_LIMIT)

# više nego stane: pita; „Da” → uvezeno koliko stane, poruka s tim brojem
have(ACTIVE_LIMIT - 2); export_file(5); answers[:] = [Yes]; run_import()
check("previše: pita", len(asked) == 1)
check("previše + Da: uvezeno koliko stane (2)", len(app.notes) == ACTIVE_LIMIT)
check("previše + Da: poruka kaže 2", infos == [imported_msg(2)])

# mali uvoz: broj u poruci = stvarno uvezeno (pokvaren zapis se preskače)
have(0)
json.dump([{"id": "a", "content": "dobra", "geometry": [1, 1, 300, 200]},
           {"id": "b", "content": 5, "geometry": [1, 1, 300, 200]},          # neučitljiv
           {"id": "c", "content": "dobra 2", "geometry": [1, 1, 300, 200]}],
          open(EXPORT, "w", encoding="utf-8"))
run_import()
check("preskočen pokvaren zapis: uvezene 2, poruka kaže 2 i da 1 nije (K-181)",
      len(app.notes) == 2 and not infos and len(warns) == 1
      and warns[0] == imported_msg(2) + "\nCould not be imported: 1")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
