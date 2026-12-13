"""Guard (review 2026-12 K-169): an import never goes past ACTIVE_LIMIT, even
when notes are made while its "Import — Limit Reached" question is open.

The free room was counted BEFORE that question; the tray and the global
shortcut (D-Bus) are not blocked by it, so a note made meanwhile was not
counted and the import still added the old number: 45 + 1 + 5 = 51 active
notes against a limit of 50. Now the room is counted again after the answer.
Path: the real import (file dialog intercepted), the real question answered
with its Yes button, new notes through the IPC service the shortcut uses.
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

from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
from PyQt6.QtCore import QTimer
from PyQt6.QtTest import QTest
shown = []
QMessageBox.information = staticmethod(lambda p, t, x, *a, **k: shown.append(("info", x)))
QMessageBox.warning = staticmethod(lambda p, t, x, *a, **k: shown.append(("warning", x)))
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import ACTIVE_LIMIT

app = StickyNotesApp(sys.argv[:1])
QTest.qWait(300)
exp = os.path.join(_SB, "export.json")
json.dump([{"content": f"uvoz {i}"} for i in range(10)], open(exp, "w"))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (exp, ""))

def new_note_by_shortcut():
    # What the global shortcut does in a running app (ipc._IpcService.NewNote).
    if app._ipc._service is not None:
        app._ipc._service.NewNote()
    else:
        QTimer.singleShot(0, app.create_new_note)

def run(start, arriving):
    for n in list(app.notes.values()):
        app.move_note_to_trash(n.note_id)
    while len(app.notes) < start:
        app.create_new_note("x")
    shown.clear()
    st = {}
    def during_question():
        w = QApplication.activeModalWidget()
        st["asked"] = isinstance(w, QMessageBox)
        for _ in range(arriving):
            new_note_by_shortcut()
        QTimer.singleShot(200, lambda: QApplication.activeModalWidget().button(
            QMessageBox.StandardButton.Yes).click())
    QTimer.singleShot(300, during_question)
    app._import_notes(None)
    QTest.qWait(200)
    return st.get("asked"), len(app.notes)

asked, total = run(ACTIVE_LIMIT - 5, 1)
check("pitanje „Import — Limit Reached” je postavljeno", asked)
check(f"K-169: 1 nova za vrijeme pitanja → najviše {ACTIVE_LIMIT} aktivnih (je {total})",
      total == ACTIVE_LIMIT)
check("uvezeno onoliko koliko stane (4)", ("info", "Notes imported: 4") in shown)

asked, total = run(ACTIVE_LIMIT - 5, 5)
check(f"K-169: mjesto popunjeno za vrijeme pitanja → ništa uvezeno, {ACTIVE_LIMIT} aktivnih (je {total})",
      total == ACTIVE_LIMIT)
check("K-169: poruka da je ograničenje dosegnuto",
      any(k == "warning" and "maximum" in x for k, x in shown))

asked, total = run(ACTIVE_LIMIT - 5, 0)
check(f"bez novih bilješki uvoz kao prije: {ACTIVE_LIMIT} aktivnih (je {total})", total == ACTIVE_LIMIT)
check("uvezeno 5", ("info", "Notes imported: 5") in shown)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
