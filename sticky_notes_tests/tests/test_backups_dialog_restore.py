"""T1 (review 2026-12, prolaz 4): vraćanje kroz prozor Backupi — pravim putem.

Mjerenje mutacijama: tok „odaberi red → Restore selected → potvrda” nije imao
nijedan test (testovi su zvali restore_backup izravno). Preživjeli su mutanti
koji: vrate backup i kad klikneš „Ne” (P030), ne prikažu popis kad backupi
postoje (P028), ignoriraju najnoviji red ili rade s „No backups yet.” kao da je
backup (P029, P035, P036, P038). Kod je bio ispravan — ovo ga čuva.

Pravi ulaz: app.show_backups() (Postavke → Backup → „Restore from Backup…”),
odabir retka u popisu, klik na „Restore selected”, odgovor u potvrdi.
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

# Iznimka u slotu (klik) PyQt samo prijavi kroz sys.excepthook — bez ovoga bi test
# „prošao” i kad klik pukne (mutanti P029/P036: IndexError na „No backups yet.”).
slot_errors = []
sys.excepthook = lambda *exc: slot_errors.append(exc)
from PyQt6.QtWidgets import QMessageBox, QApplication, QListWidget, QPushButton
answers, asked, infos = [], [], []
QMessageBox.exec = lambda self, *a, **k: (asked.append(self.text()),
                                          answers.pop(0) if answers else QMessageBox.StandardButton.No)[1]
QMessageBox.information = staticmethod(lambda *a, **k: infos.append(a[1]))
QMessageBox.warning = staticmethod(lambda *a, **k: infos.append(a[1]))
from sticky_notes.app import StickyNotesApp
from sticky_notes import app_storage as st
from sticky_notes.i18n import tr
Yes, No = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False

def texts():
    return sorted(n.text_edit.toPlainText() for n in app.notes.values())

def make_gen(tag, text, age_h):
    os.makedirs(st.BACKUP_DIR, exist_ok=True)
    for pre, data in (("notes", [{"id": "n-" + tag, "content": text, "geometry": [100, 100, 300, 200]}]),
                      ("archived", []), ("closed", [])):
        p = os.path.join(st.BACKUP_DIR, f"{pre}-{tag}.bak")
        json.dump(data, open(p, "w", encoding="utf-8"))
        os.utime(p, (time.time() - age_h * 3600,) * 2)

def open_dialog():
    for w in list(app._open_windows):
        w.close()
    QApplication.processEvents()
    app.show_backups(); QApplication.processEvents()
    dlg = next(w for w in app._open_windows if w.windowTitle() == tr("Backups"))
    lst = dlg.findChild(QListWidget)
    btn = next(b for b in dlg.findChildren(QPushButton) if b.text() == tr("Restore selected"))
    return dlg, lst, btn

def rows(lst):
    return [lst.item(i).text() for i in range(lst.count())]

def stop_saving():
    app._global_save_timer.stop(); app._autosave_timer.stop()

# ── bez backupa ────────────────────────────────────────────────────────────────
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear(); stop_saving()
shutil.rmtree(st.BACKUP_DIR, ignore_errors=True)
dlg, lst, btn = open_dialog()
check("bez backupa: popis kaže „No backups yet.”", rows(lst) == [tr("No backups yet.")])
lst.setCurrentRow(0); asked.clear()
btn.click(); QApplication.processEvents()
check("bez backupa: klik na Restore ne pita ništa i ne vraća ništa", asked == [] and app.notes == {})
check("bez backupa: klik ne baca iznimku", slot_errors == [])

# ── dvije generacije ───────────────────────────────────────────────────────────
make_gen("2026-12-01_10-00-00", "STARIJA", 48)
make_gen("2026-12-03_10-00-00", "NOVIJA", 2)
app.create_new_note("TRENUTNO"); stop_saving()
dlg, lst, btn = open_dialog()
r = rows(lst)
want = [g["label"] for g in app.list_backups()]   # oznaka = vrijeme datoteke, najnovija prva
check("popis ima obje generacije, najnovija prva i označena kao zadnja",
      len(r) == 2 and r[0].startswith(want[0]) and tr("(latest)") in r[0]
      and r[1].startswith(want[1]) and tr("(latest)") not in r[1]
      and app.list_backups()[0]["tag"] == "2026-12-03_10-00-00")

# klik bez odabranog retka
lst.setCurrentRow(-1); asked.clear()
btn.click(); QApplication.processEvents()
check("bez odabranog retka: ništa", asked == [] and texts() == ["TRENUTNO"])

# „Ne” u potvrdi
lst.setCurrentRow(1); asked.clear(); answers[:] = [No]
btn.click(); QApplication.processEvents()
check("potvrda je postavljena (pita prije prepisivanja)", len(asked) == 1)
check("„Ne” → ništa se ne vraća", texts() == ["TRENUTNO"])

# „Da” na starijoj
lst.setCurrentRow(1); asked.clear(); infos.clear(); answers[:] = [Yes]
btn.click(); QApplication.processEvents()
check("„Da” → vraćena ODABRANA (starija) generacija", texts() == ["STARIJA"])
check("javljeno „Restore complete”", infos == [tr("Restore complete")])

# najnoviji red (red 0) se također može vratiti
dlg, lst, btn = open_dialog()
when = " ".join(app.list_backups()[0]["label"].split())
lst.setCurrentRow(0); asked.clear(); infos.clear(); answers[:] = [Yes]
btn.click(); QApplication.processEvents()
check("najnoviji red (0) se vraća", texts() == ["NOVIJA"])
# O-166 (review 2026-12): pitanje je prepisivalo cijeli redak, zajedno s „    (latest)”.
check(f"pitanje navodi samo vrijeme kopije: {asked[0].splitlines()[0]!r}",
      asked[0].splitlines()[0] == f"Replace your current notes with the backup from {when}?")

# oštećena generacija → poruka o neuspjehu, ništa se ne mijenja
bad = os.path.join(st.BACKUP_DIR, "notes-2026-12-01_10-00-00.bak")
open(bad, "w").write("{oštećeno"); os.utime(bad, (time.time() - 48 * 3600,) * 2)
dlg, lst, btn = open_dialog()
lst.setCurrentRow(1); infos.clear(); answers[:] = [Yes]
btn.click(); QApplication.processEvents()
check("oštećena generacija → „Restore failed”, stanje netaknuto",
      infos == [tr("Restore failed")] and texts() == ["NOVIJA"])

check("nijedan klik nije bacio iznimku", slot_errors == [])
for w in list(app._open_windows):
    w.close()
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
