"""K-122 (review 2026-12, prolaz 4, češalj 1): uključen „Auto backup every …”
ne smije izbrisati povijest backupa.

Prije: interval i dnevni backup dijelili su ISTI krug od 5 generacija; svaki
otkucaj intervala dodao je generaciju i izbacio najstariju — i kad se ništa nije
promijenilo. Izmjereno (p4/c1/probe_c1.log A): 5 otkucaja bez promjene → svih 5
dana povijesti nestalo; uz „15 minutes” povijest je trajala 75 min, pa tekst
obrisan ujutro i primijećen poslijepodne više nije bilo moguće vratiti.
Sad (korisnik 2026-12-06, „sve po preporuci”):
- A: čuva se 5 najnovijih generacija I zadnja generacija svakog od 5 najnovijih
  dana → „jučer” se uvijek može vratiti;
- B: automatski backup (interval, dnevni) se preskače kad se ništa nije
  promijenilo; „Backup Now” je izričit i uvijek napravi novu.

Pravi ulazi: timer intervala (`_backup_timer`, skraćen na 1,1 s) uz pravo
tipkanje, gumb „Backup Now” u Postavkama, autosave (`_do_save`). „Dani” = mtime
generacija unatrag.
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

from PyQt6.QtWidgets import QMessageBox, QApplication, QPushButton
from PyQt6.QtCore import QEventLoop
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp
from sticky_notes import app_storage as st
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    app.move_note_to_trash(e.note_id)
note = app.create_new_note("")
app._global_save_timer.stop()
shutil.rmtree(st.BACKUP_DIR, ignore_errors=True)

def make_gen(tag, text, age_h):
    os.makedirs(st.BACKUP_DIR, exist_ok=True)
    for pre, data in (("notes", [{"id": "n-" + tag, "content": text, "geometry": [100, 100, 300, 200]}]),
                      ("archived", []), ("closed", [])):
        p = os.path.join(st.BACKUP_DIR, f"{pre}-{tag}.bak")
        json.dump(data, open(p, "w", encoding="utf-8"))
        os.utime(p, (time.time() - age_h * 3600,) * 2)

WORDS = [f"PROSLI-{i}" for i in range(1, 6)] + [f"DANAS-{i}" for i in range(1, 9)]

def contents():
    """Riječ iz svake generacije, najnovija prva."""
    out = []
    for g in app.list_backups():
        d = open(g["files"]["notes"], encoding="utf-8").read()
        out.append(next((w for w in WORDS if w in d), "?"))
    return out

def tags():
    return [g["tag"] for g in app.list_backups()]

def type_text(text):
    note.text_edit.selectAll()
    note.text_edit.textCursor().insertText(text)   # pravo tipkanje → spremanje

def tick():
    """Pričekaj jedan pravi otkucaj intervala (backup je gotov kad loop izađe)."""
    loop = QEventLoop()
    app._backup_timer.timeout.connect(loop.quit)
    loop.exec()
    app._backup_timer.timeout.disconnect(loop.quit)
    app._global_save_timer.stop()

# Povijest: 5 dana, svaki dan drugačije stanje (PROSLI-5 = jučer).
for i in range(1, 6):
    make_gen(f"2026-11-2{i}_10-00-00", f"PROSLI-{i}", (6 - i) * 24)

# ── A: interval uključen, korisnik aktivno piše ────────────────────────────────
app._set_backup_interval(15, save=False)
app._backup_timer.setInterval(1100)
for i in range(1, 7):
    type_text(f"DANAS-{i}")
    tick()
c = contents()
check("svi današnji otkucaji su spremljeni (5 najnovijih = danas)",
      len(c) >= 5 and all(w.startswith("DANAS-") for w in c[:5]))
check("jučer i prethodni dani i dalje se mogu vratiti (PROSLI-2…5)",
      all(f"PROSLI-{i}" in c for i in (2, 3, 4, 5)))
check("čuva se 5 najnovijih dana — šesti (PROSLI-1) ispada", "PROSLI-1" not in c)

# ── B: interval uključen, ništa se ne mijenja ──────────────────────────────────
before = tags()
for _ in range(3):
    tick()
check("bez promjene: interval ne dodaje generaciju", tags() == before)

# ── „Backup Now” je izričit: nova generacija i bez promjene ────────────────────
app._set_backup_interval(0, save=False)
time.sleep(1.1)                              # nova oznaka (sekunde)
app.show_settings(); QApplication.processEvents()
dlg = next(w for w in app._open_windows if w.windowTitle() == tr("Settings"))
btn = next(b for b in dlg.findChildren(QPushButton) if b.text() == tr("Backup Now"))
btn.click(); QApplication.processEvents()
check("„Backup Now” bez promjene ipak napravi novu generaciju", tags()[0] not in before)
dlg.close(); QApplication.processEvents()

# ── B: dnevni backup bez promjene se preskače, s promjenom radi ────────────────
for g in app.list_backups():
    for p in g["files"].values():
        m = os.path.getmtime(p); os.utime(p, (m - 86400 - 60,) * 2)
time.sleep(1.1)
before = tags()
app._do_save()                               # autosave (30 s) — ništa se nije promijenilo
check("dnevni backup bez promjene: nema nove generacije", tags() == before)
type_text("DANAS-8"); app._global_save_timer.stop()
app._do_save()
check("dnevni backup s promjenom: nova generacija", contents()[0] == "DANAS-8")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
