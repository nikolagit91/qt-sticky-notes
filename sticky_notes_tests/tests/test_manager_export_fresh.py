"""K-126 (review 2026-12, prolaz 4, češalj 4): izvoz jedne bilješke iz Managera
izveze TRENUTNI tekst.

Redak Managera nosi snimku `note.get_data()` od zadnjeg `refresh()`, a Manager
se ne osvježava pri tipkanju (zato ima gumb „Refresh”). Desni klik → Export
slao je tu snimku: dopisan tekst nije bio u izvezenoj datoteci (izmjereno,
p4/c4/probe_export_row.log). Sad se za aktivnu bilješku izvozi svježi sadržaj;
arhiva/smeće nemaju živi prozor, njihov zapis je točan.

Pravi ulaz: Manager otvoren, tipkanje u bilješku, desni klik na redak
(customContextMenuRequested) → „Export” u meniju (glumljen odabir), glumljeni
dijalog datoteke.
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

from PyQt6.QtWidgets import QMessageBox, QApplication, QFileDialog, QMenu
from PyQt6.QtCore import QPoint
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
OUT = os.path.join(_SB, "jedna.json")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (OUT, ""))
from sticky_notes.i18n import tr
QMenu.exec = lambda self, *a, **k: next(x for x in self.actions() if x.text() == tr("Export"))
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
app._autosave_timer.stop()
for e in list(app.notes.values()):
    app.move_note_to_trash(e.note_id)
note = app.create_new_note("PRVA VERZIJA"); app._global_save_timer.stop()
app.show_manager(); QApplication.processEvents()
mgr = app._manager

def export_row(rows):
    if os.path.exists(OUT): os.remove(OUT)
    rows[0][0].customContextMenuRequested.emit(QPoint(5, 5)); QApplication.processEvents()
    return json.load(open(OUT, encoding="utf-8"))

# ── aktivna bilješka: dopisano nakon što je Manager izgradio redak ─────────────
note.text_edit.setFocus()
c = note.text_edit.textCursor(); c.movePosition(c.MoveOperation.End); note.text_edit.setTextCursor(c)
note.text_edit.textCursor().insertText(" + DOPISANO"); QApplication.processEvents()
d = export_row(mgr._active_rows)
check("izvoz aktivne bilješke sadrži dopisani tekst",
      len(d) == 1 and "DOPISANO" in d[0]["content"] and "DOPISANO" in d[0]["preview"])
check("izvoz nosi isti id kao bilješka", d[0]["id"] == note.note_id)

# ── arhivirana bilješka: izvozi se njen zapis ──────────────────────────────────
app.archive_note(note.note_id); mgr.refresh(); QApplication.processEvents()
d = export_row(mgr._archived_rows)
check("izvoz arhivirane bilješke: njen (posljednji) sadržaj", len(d) == 1 and "DOPISANO" in d[0]["content"])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
