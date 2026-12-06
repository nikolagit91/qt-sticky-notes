"""O-49 (review 2026-12, prolaz 4, češalj 3): UTF-8 s BOM-om se čita normalno.

Windows Notepad i neki uređivači spremaju UTF-8 s nevidljivim BOM-om na
početku. Uvoz takve datoteke se odbijao („Could not read export file:
Unexpected UTF-8 BOM”), a ručno uređen `notes.json` s BOM-om proglašavao se
OŠTEĆENIM (odložen, vraćen iz backupa — ručna izmjena „nestala”). Sad se čita
s `utf-8-sig`: s BOM-om i bez njega.

Pravi ulazi: pokretanje aplikacije s `notes.json` (BOM), backup takve datoteke
i njegovo vraćanje, gumb Import (glumljeni dijalog datoteke).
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
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA)
G = [100, 100, 300, 200]
open(os.path.join(_DATA, "notes.json"), "w", encoding="utf-8-sig").write(
    json.dumps([{"id": "r", "content": "RUČNO UREĐENA", "geometry": G}]))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QFileDialog
alerts, warns = [], []
QMessageBox.exec = lambda self, *a, **k: (alerts.append(self.windowTitle()), QMessageBox.StandardButton.Ok)[1]
QMessageBox.warning = staticmethod(lambda *a, **k: warns.append(str(a[2])))
QMessageBox.information = staticmethod(lambda *a, **k: None)
IMPORT = os.path.join(_SB, "iz_notepada.json")
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (IMPORT, ""))
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop(); app._global_save_timer.stop()

def texts():
    return sorted(n.text_edit.toPlainText() for n in app.notes.values())

# ── pokretanje s notes.json koji ima BOM ───────────────────────────────────────
check("notes.json s BOM-om: bilješka učitana", texts() == ["RUČNO UREĐENA"])
check("…i NIJE proglašen oštećenim (nije odložen, bez poruke o oporavku)",
      not any(".corrupt-" in f for f in os.listdir(_DATA)) and not app._notes_load_failed)

# ── backup takvog stanja se može vratiti ───────────────────────────────────────
tag = app._new_backup_generation(tag="2026-12-01_10-00-00")   # kopija nosi BOM
app.create_new_note("KASNIJE"); app._global_save_timer.stop(); app._do_save()
check("vraćanje backupa s BOM-om uspije", app.restore_backup(tag) is True
      and texts() == ["RUČNO UREĐENA"])

# ── uvoz datoteke s BOM-om ─────────────────────────────────────────────────────
open(IMPORT, "w", encoding="utf-8-sig").write(
    json.dumps([{"id": "x", "content": "IZ NOTEPADA", "geometry": G}]))
app._import_notes(None); app._global_save_timer.stop()
check("uvoz datoteke s BOM-om: uvezeno, bez „Import Failed”",
      "IZ NOTEPADA" in texts() and warns == [])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
