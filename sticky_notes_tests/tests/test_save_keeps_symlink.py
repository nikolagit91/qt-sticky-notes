"""O-47 (review 2026-12, prolaz 4, češalj 2): spremanje ne smije zamijeniti
poveznicu (symlink) običnom datotekom.

Korisnik može `notes.json` (ili smeće/arhivu) držati kao poveznicu u mapi za
sinkronizaciju. `.tmp` + `os.replace` je zamijenio POVEZNICU novom datotekom →
sinkronizirana kopija tiho prestala primati izmjene (p4/c2/probe_symlink.log).
Sad se piše na stvarnu putanju (realpath), atomično kao i prije.
K-125 (češalj 3): i vraćanje backupa je zamijenilo poveznice (vlastiti zapis,
mimo `_write_json`) — sad i ono piše na stvarnu putanju.

Pravi ulazi: pokretanje s poveznicama, tipkanje → timer spremanja, smeće,
arhiva, vraćanje backupa (ono što „Restore selected” zove nakon potvrde).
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
os.makedirs(_DATA); os.makedirs(_SYNC)
G = [100, 100, 300, 200]
for name, data in (("notes.json", [{"id": "a", "content": "AKTIVNA", "geometry": G},
                                   {"id": "b", "content": "ZA ARHIVU", "geometry": G}]),
                   ("closed.json", []), ("archived.json", [])):
    json.dump(data, open(os.path.join(_SYNC, name), "w", encoding="utf-8"))
    os.symlink(os.path.join(_SYNC, name), os.path.join(_DATA, name))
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

def sync_has(name, text):
    return text in open(os.path.join(_SYNC, name), encoding="utf-8").read()

def still_links():
    return all(os.path.islink(os.path.join(_DATA, n)) for n in ("notes.json", "closed.json", "archived.json"))

note = app.notes["a"]
note.text_edit.setFocus(); note.text_edit.textCursor().insertText("NOVO ")
pump(1800)
check("tipkanje: notes.json je i dalje poveznica", os.path.islink(os.path.join(_DATA, "notes.json")))
check("tipkanje: izmjena stigla u sinkroniziranu datoteku", sync_has("notes.json", "NOVO"))

app.archive_note("b")
check("arhiva: izmjena u sinkroniziranoj archived.json", sync_has("archived.json", "ZA ARHIVU"))
app.move_note_to_trash("a")
check("smeće: izmjena u sinkroniziranoj closed.json", sync_has("closed.json", "NOVO"))
check("sve tri datoteke su i dalje poveznice", still_links())

# ── K-125: vraćanje backupa ────────────────────────────────────────────────────
tag = app._new_backup_generation(tag="2026-12-01_10-00-00")    # stanje: smeće NOVO, arhiva ZA ARHIVU
app.create_new_note("POSLIJE BACKUPA"); app._global_save_timer.stop(); app._do_save()
check("vraćanje backupa uspije", app.restore_backup(tag) is True)
check("vraćanje: sve tri datoteke su i dalje poveznice", still_links())
check("vraćanje: sinkronizirana notes.json ima vraćeno stanje (bez POSLIJE BACKUPA)",
      not sync_has("notes.json", "POSLIJE BACKUPA") and sync_has("closed.json", "NOVO"))
check("nema zaostalih .tmp", not any(f.endswith(".tmp") for f in os.listdir(_DATA) + os.listdir(_SYNC)))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
