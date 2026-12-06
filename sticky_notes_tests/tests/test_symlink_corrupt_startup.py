"""K-125 (review 2026-12, prolaz 4, češalj 3): oštećena datoteka iza poveznice.

Pri pokretanju se nečitljiv `notes.json` odloži kao `.corrupt-…` i bilješke se
vrate iz backupa. `os.replace(path, …)` je odlagao samu POVEZNICU, pa je prvo
sljedeće spremanje napravilo običnu datoteku → sinkronizirana kopija tiho
prestala primati izmjene (isto kao O-47). Sad se odlaže stvarna datoteka, a
poveznica ostaje i nastavlja pokazivati na nju.

Pravi ulaz: pokretanje aplikacije (`_load_notes`) s poveznicom na oštećen
`notes.json` i valjanim backupom, zatim tipkanje → timer spremanja.
"""
import sys, os, json, tempfile, atexit, shutil, gc
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
_SYNC = os.path.join(_SB, "Sync")
os.makedirs(os.path.join(_DATA, "backups")); os.makedirs(_SYNC)
open(os.path.join(_SYNC, "notes.json"), "w", encoding="utf-8").write("{oštećeno")
os.symlink(os.path.join(_SYNC, "notes.json"), os.path.join(_DATA, "notes.json"))
for pre, data in (("notes", [{"id": "b", "content": "IZ BACKUPA", "geometry": [100, 100, 300, 200]}]),
                  ("archived", []), ("closed", [])):
    json.dump(data, open(os.path.join(_DATA, "backups", f"{pre}-2026-12-01_10-00-00.bak"), "w"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
from PyQt6.QtCore import QEventLoop, QTimer
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
app._autosave_timer.stop()

def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
    gc.collect(); QApplication.processEvents()

check("bilješke vraćene iz backupa", sorted(n.text_edit.toPlainText() for n in app.notes.values()) == ["IZ BACKUPA"])
check("oštećena datoteka sačuvana kraj stvarne datoteke (u Sync)",
      any(f.startswith("notes.json.corrupt-") for f in os.listdir(_SYNC)))
note = app.notes["b"]
note.text_edit.setFocus(); note.text_edit.textCursor().insertText("NOVO ")
pump(1800)
check("nakon spremanja notes.json je i dalje poveznica", os.path.islink(os.path.join(_DATA, "notes.json")))
check("izmjena stigla u sinkroniziranu datoteku",
      "NOVO" in open(os.path.join(_SYNC, "notes.json"), encoding="utf-8").read())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
