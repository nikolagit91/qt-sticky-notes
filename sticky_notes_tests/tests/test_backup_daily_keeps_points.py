"""K-119 / K-120 (review 2026-12, prolaz 4): nijedna točka vraćanja se ne prepisuje.

Prije: dnevni backup je PREPISIVAO najnoviju generaciju čim je bila starija od
dana. Posljedice (izmjereno, p4/probe_keep.log, probe_backup.log):
- K-119: „pritisni Backup Now prvo” iz prozora vraćanja — dan kasnije prvo
  spremanje prepisalo je baš tu generaciju vraćenim stanjem; uz zadane postavke
  postojala je samo JEDNA generacija (slučajno brisanje primijećeno sutradan =
  nepovratno).
- K-120: Backup Now/interval prvo osvježi zastarjelu najnoviju generaciju pa tek
  onda doda novu → dvije iste, prethodna točka vraćanja izgubljena.
Sad (korisnik 2026-12-05, „sve po preporuci”): dnevni backup jednom dnevno DODA
novu generaciju (čuva se 5 najnovijih), nikad ne prepisuje postojeću; Backup Now
ne pokreće dnevni.

Pravi ulazi: tipkanje → save_notes → _do_save (dnevni backup); gumb „Backup Now”
u Postavkama zove _force_backup. „Dani” = pomak mtime-a generacija.
"""
import sys, os, json, time, tempfile, atexit, shutil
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

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp
from sticky_notes import app_storage as st

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    app.move_note_to_trash(e.note_id)
note = app.create_new_note("")

def write(text):
    """Korisnik piše; spremanje kao pravo (bez čekanja 1 s timera)."""
    note.text_edit.setPlainText(text)
    QApplication.processEvents()
    app._global_save_timer.stop(); app._do_save()

def gen_texts():
    """Sadržaj svake generacije, najnovija prva."""
    out = []
    for g in app.list_backups():
        d = json.load(open(g["files"]["notes"], encoding="utf-8"))
        out.append(next((w for w in WORDS if any(w in x["content"] for x in d)), "?"))
    return out

def day_passes():
    """Sve postojeće generacije ostare za dan (najnovija postaje >24 h)."""
    for g in app.list_backups():
        for p in g["files"].values():
            m = os.path.getmtime(p); os.utime(p, (m - 86400 - 60,) * 2)
    time.sleep(1.1)          # nova generacija = nova oznaka (sekunde)

WORDS = ["PONEDJELJAK", "UTORAK", "SRIJEDA", "CETVRTAK", "PETAK", "SUBOTA",
         "MOJE-TRENUTNO", "STARO", "NOVO", "SUTRA"]

shutil.rmtree(st.BACKUP_DIR, ignore_errors=True)
# ── dnevni backup: svaki dan NOVA generacija, povijest unatrag ──────────────────
write("PONEDJELJAK")
check("prvo spremanje: jedna generacija", gen_texts() == ["PONEDJELJAK"])
write("PONEDJELJAK kasnije")
check("isti dan: bez nove generacije", len(app.list_backups()) == 1)
for day in ("UTORAK", "SRIJEDA", "CETVRTAK", "PETAK"):
    day_passes(); write(day)
check("svaki dan nova generacija, stari dani sačuvani (povijest 5 dana)",
      gen_texts() == ["PETAK", "CETVRTAK", "SRIJEDA", "UTORAK", "PONEDJELJAK"])
day_passes(); write("SUBOTA")
check("šesti dan: čuva se 5 najnovijih, najstarija ispada",
      gen_texts() == ["SUBOTA", "PETAK", "CETVRTAK", "SRIJEDA", "UTORAK"])

# ── K-119: Backup Now prije vraćanja čuva stanje i dan kasnije ─────────────────
shutil.rmtree(st.BACKUP_DIR, ignore_errors=True)
write("STARO"); old_tag = app.list_backups()[0]["tag"]
day_passes(); time.sleep(0)
write("MOJE-TRENUTNO")                       # (dnevni: nova generacija)
time.sleep(1.1); app._force_backup()         # korisnik: „Backup Now”
keep_tag = app.list_backups()[0]["tag"]
check("Backup Now: najnovija generacija = trenutno stanje", gen_texts()[0] == "MOJE-TRENUTNO")
check("vraćanje stare generacije", app.restore_backup(old_tag) is True)
note = next(iter(app.notes.values()))
day_passes(); write("SUTRA")
keep = [g for g in app.list_backups() if g["tag"] == keep_tag]
check("dan kasnije: generacija iz Backup Now i dalje ima MOJE-TRENUTNO",
      bool(keep) and "MOJE-TRENUTNO" in open(keep[0]["files"]["notes"], encoding="utf-8").read())

# ── K-120: Backup Now ne uništi prethodnu (zastarjelu) točku vraćanja ──────────
shutil.rmtree(st.BACKUP_DIR, ignore_errors=True)
write("STARO")
day_passes(); day_passes()                   # zadnja generacija stara 2 dana
note.text_edit.setPlainText("NOVO"); QApplication.processEvents()
app._global_save_timer.stop()
app._force_backup()                          # „Backup Now” (spremi + nova generacija)
check("Backup Now: stara točka vraćanja i dalje STARO, nova NOVO",
      gen_texts() == ["NOVO", "STARO"])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
