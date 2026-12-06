"""K-118 (review 2026-12, prolaz 4): spremanje koje ne uspije mora reći korisniku.

Folder s podacima bez prava pisanja ili pun disk: _do_save / _save_trash_notes /
_save_archived_notes su samo ispisali „[save] error” u terminal — nijedna poruka,
a sve izmjene nakon toga nestale su pri gašenju (izmjereno, p4/probe1.log).
Sad: JEDNO upozorenje po datoteci kad pisanje prvi put padne (ne svake sekunde
dok pada), novo tek ako nakon uspjeha opet padne. Stari podaci na disku i dalje
ostaju cijeli (.tmp + os.replace).

Pravi ulaz: tipkanje u bilješku → njen _save_timer → save_notes → globalni
timer (1 s) → _do_save. Pravi uvjet: chmod 555 na folder podataka.
"""
import sys, os, json, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
atexit.register(lambda: (os.chmod(_DATA, 0o755), shutil.rmtree(_SB, ignore_errors=True)))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtCore import QEventLoop, QTimer
warned = []
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: warned.append(" ".join(str(x) for x in a[1:3])))
QMessageBox.exec = lambda self, *a, **k: (warned.append(self.text() + " " + self.informativeText())
                                          or QMessageBox.StandardButton.Ok)
from PyQt6.QtWidgets import QApplication
import gc
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE, TRASH_FILE

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False

def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
    gc.collect(); QApplication.processEvents()

def collect():
    """Upozorenje je NE-modalno: mora ostati VIDLJIVO i nakon što funkcija koja ga
    je pokazala završi (bez reference Python ga odmah uništi). Skupi vidljive,
    zapamti tekst i zatvori ih (korisnik pročita i klikne OK)."""
    for w in QApplication.topLevelWidgets():
        if isinstance(w, QMessageBox) and w.isVisible():
            warned.append(w.text() + " " + w.informativeText()); w.close()
    QApplication.processEvents()

def type_into(note, text):
    note.text_edit.setFocus()
    note.text_edit.textCursor().insertText(text)   # textChanged → _save_timer → save_notes

for e in list(app.notes.values()):
    app.move_note_to_trash(e.note_id)
note = app.create_new_note("prvo")
pump(1800); warned.clear()
check("početno stanje spremljeno", "prvo" in open(DATA_FILE, encoding="utf-8").read())

# ── pisanje ne uspije ──────────────────────────────────────────────────────────
os.chmod(_DATA, 0o555)
type_into(note, " DRUGO"); pump(1800); collect()
check("spremanje ne uspije → korisnik upozoren", len(warned) == 1)
check("upozorenje imenuje datoteku (notes.json)", bool(warned) and "notes.json" in warned[0])
check("stari podaci na disku ostali cijeli", "prvo" in open(DATA_FILE, encoding="utf-8").read()
      and "DRUGO" not in open(DATA_FILE, encoding="utf-8").read())

type_into(note, " TRECE"); pump(1800)
app._do_save(); pump(50); collect()                # i autosave (30 s) zove isto
check("dok i dalje pada: bez novih upozorenja (ne svake sekunde)", len(warned) == 1)

# smeće je druga datoteka — i ona javi, jednom
app.empty_trash(); app.empty_trash(); pump(50); collect()
check("neuspjelo pisanje smeća javljeno jednom", len(warned) == 2
      and "closed.json" in warned[-1])

# ── opet radi → izmjene stignu na disk; novi pad = novo upozorenje ─────────────
os.chmod(_DATA, 0o755)
type_into(note, " CETVRTO"); pump(1800); collect()
on_disk = open(DATA_FILE, encoding="utf-8").read()
check("kad pisanje opet radi, sve izmjene su na disku", "TRECE" in on_disk and "CETVRTO" in on_disk)
check("uspjeh ne javlja ništa", len(warned) == 2)
os.chmod(_DATA, 0o555)
type_into(note, " PETO"); pump(1800); collect()
check("nakon uspjeha novi pad = novo upozorenje", len(warned) == 3)
os.chmod(_DATA, 0o755)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
