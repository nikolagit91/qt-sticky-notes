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

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
QMessageBox.exec        = lambda self, *a, **k: QMessageBox.StandardButton.Ok

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()


# Review 2026-11 K-93 (ex O-7): the reminder dialog is modeless and used to
# capture "now" once, when it opened. Left open for a while, "In 30 min" then
# set a reminder in the PAST (fired within 15 s), and the date/time limits let
# a past moment through "Set".

import datetime as _dt
from PyQt6.QtWidgets import QApplication, QPushButton, QDateEdit, QTimeEdit
from PyQt6.QtCore import QDate
import sticky_notes.note_dialogs as nd

CLOCK = [None]
class _FakeDT(_dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return CLOCK[0] if CLOCK[0] is not None else _dt.datetime.now()
class _FakeMod:
    datetime = _FakeDT
    timedelta = _dt.timedelta
nd.datetime = _FakeMod

note = app.create_new_note("Kupiti kartu")

def open_dlg():
    note._open_reminder_dialog()
    return note._reminder_dlg

def btn(dlg, text):
    return [b for b in dlg.findChildren(QPushButton) if b.text() == text][0]

print("Brzi gumb kliknut 45 min nakon otvaranja")
CLOCK[0] = _dt.datetime(2026, 12, 1, 10, 0)
dlg = open_dlg()
CLOCK[0] = _dt.datetime(2026, 12, 1, 10, 45)
btn(dlg, "In 30 min").click()
got = _dt.datetime.fromtimestamp(note._reminder) if note._reminder else None
check("„In 30 min” = 11:15 (od klika), ne 10:30 (od otvaranja)",
      got is not None and got.replace(second=0, microsecond=0) == _dt.datetime(2026, 12, 1, 11, 15))
note.set_reminder(None)
CLOCK[0] = None
QApplication.processEvents()

print("„Set” s datumom koji je postao jučer (dijalog otvoren preko ponoći)")
dlg = open_dlg()
de = dlg.findChildren(QDateEdit)[0]
yesterday = QDate.currentDate().addDays(-1)
# Polja kakva su ostala od otvaranja „jučer” (nitko ih nije dirao — zato bez
# signala; prošla je samo ponoć).
de.blockSignals(True)
de.setMinimumDate(yesterday)
de.setDate(yesterday)
de.blockSignals(False)
btn(dlg, "Set").click()
check("podsjetnik u prošlosti NIJE postavljen", note._reminder is None)
check("dijalog ostaje otvoren", dlg.isVisible())
check("datum osvježen na danas", de.date() == QDate.currentDate())
dlg.close(); QApplication.processEvents()

print("„Set” odmah na zadanoj minuti (sada) i dalje radi")
dlg = open_dlg()
btn(dlg, "Set").click()
check("podsjetnik „sada” postavljen", note._reminder is not None)
check("dijalog zatvoren", not dlg.isVisible())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
