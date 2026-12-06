"""K-123 (review 2026-12, prolaz 4, češalj 1): neuspjeli backup ne smije biti tih.

Prije: `_new_backup_generation` pri grešci samo ispiše u terminal. Izmjereno
(p4/c1/probe_c1.log C): mapa `backups/` nezapisiva → „Backup Now” ne napravi
ništa i ne kaže ništa, dnevni backup isto. A prozor vraćanja savjetuje
„pritisni Backup Now prvo” — tiho propao Backup Now pa vraćanje = trenutne
bilješke nepovratno prepisane. Pad usred generacije ostavljao je pola
generacije koja se nudila za vraćanje.
Sad: upozorenje „Backup failed” jednom dok pada (kao K-118), ponovno nakon
uspjeha; „Backup Now” javi SVAKI neuspjeh (izričita radnja); pola generacije
se ukloni.

Pravi uvjeti: `chmod 555` na mapu backupa; nečitljiva podatkovna datoteka
(`chmod 000 archived.json`) ruši kopiranje usred generacije. Pravi ulazi:
autosave (`_do_save`), gumb „Backup Now” u Postavkama.
"""
import sys, os, time, tempfile, atexit, shutil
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

from PyQt6.QtWidgets import QMessageBox, QApplication, QPushButton
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp
from sticky_notes import app_storage as st
from sticky_notes.config import ARCHIVE_FILE
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    app.move_note_to_trash(e.note_id)
note = app.create_new_note("")
app._global_save_timer.stop()
app._save_archived_notes()                   # archived.json postoji
shutil.rmtree(st.BACKUP_DIR, ignore_errors=True)
os.makedirs(st.BACKUP_DIR)

warned = []
def collect():
    """Vidljiva upozorenja (ne-modalna): zapamti naslov, zatvori (korisnik klikne OK)."""
    QApplication.processEvents()
    for w in QApplication.topLevelWidgets():
        if isinstance(w, QMessageBox) and w.isVisible():
            warned.append(w.windowTitle() + " | " + w.text()); w.close()
    QApplication.processEvents()

n = [0]
def save_changed():
    """Korisnik nešto promijeni, autosave spremi (dnevni backup se pokuša)."""
    n[0] += 1
    note.text_edit.selectAll(); note.text_edit.textCursor().insertText(f"tekst {n[0]}")
    app._global_save_timer.stop(); app._do_save()

def age_backups():
    for g in app.list_backups():
        for p in g["files"].values():
            m = os.path.getmtime(p); os.utime(p, (m - 86400 - 60,) * 2)
    time.sleep(1.1)

def backup_now():
    app.show_settings(); QApplication.processEvents()
    dlg = next(w for w in app._open_windows if w.windowTitle() == tr("Settings"))
    next(b for b in dlg.findChildren(QPushButton) if b.text() == tr("Backup Now")).click()
    dlg.close()

def is_backup_warning(s):
    return s.startswith(tr("Backup failed") + " | ")

# ── mapa backupa nezapisiva ────────────────────────────────────────────────────
os.chmod(st.BACKUP_DIR, 0o555)
save_changed(); collect()
check("dnevni backup ne uspije → korisnik upozoren „Backup failed”",
      len(warned) == 1 and is_backup_warning(warned[0]))
check("upozorenje imenuje mapu backups", bool(warned) and "backups" in warned[0])
save_changed(); app._do_save(); collect()
check("dok i dalje pada: bez novih upozorenja", len(warned) == 1)
backup_now(); collect()
check("„Backup Now” koji ne uspije javi se UVIJEK (izričita radnja)",
      len(warned) == 2 and is_backup_warning(warned[-1]))
backup_now(); collect()
check("i drugi neuspjeli „Backup Now” se javi", len(warned) == 3)

# ── opet radi → bez poruke; novi pad nakon uspjeha = novo upozorenje ──────────
os.chmod(st.BACKUP_DIR, 0o755)
save_changed(); collect()
check("kad backup opet radi: generacija postoji, bez poruke",
      len(app.list_backups()) == 1 and len(warned) == 3)
os.chmod(st.BACKUP_DIR, 0o555)
age_backups(); save_changed(); collect()
check("nakon uspjeha novi pad = novo upozorenje", len(warned) == 4)
os.chmod(st.BACKUP_DIR, 0o755)
age_backups(); save_changed(); collect()     # opet uspije (pa sljedeći pad opet javi)

# ── pad usred generacije: ne ostaje pola generacije ────────────────────────────
shutil.rmtree(st.BACKUP_DIR); os.makedirs(st.BACKUP_DIR)
os.chmod(ARCHIVE_FILE, 0o000)                # notes-….bak se zapiše, archived pukne
save_changed(); collect()
os.chmod(ARCHIVE_FILE, 0o644)
check("pad usred generacije javljen", len(warned) == 5 and is_backup_warning(warned[-1]))
check("pola generacije se ne nudi za vraćanje (nijedna datoteka nije ostala)",
      os.listdir(st.BACKUP_DIR) == [] and app.list_backups() == [])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
