"""Guard (review 2026-12 K-161): a "Background opacity" change made with the
keyboard is saved even when Settings is closed right after it.

Before: arrow keys on the slider go through a 250 ms debounce timer parented
to the Settings dialog. Closing Settings within those 250 ms destroyed the
timer with the dialog (WA_DeleteOnClose) — the notes were already see-through,
but nothing was written, so the next start came back at the old value. Quit
did not save settings either. (A mouse drag saves on release — unaffected.)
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

from PyQt6.QtWidgets import QMessageBox, QDialog, QSlider
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import Qt, QEventLoop, QTimer, QCoreApplication, QEvent
from PyQt6.QtTest import QTest
from PyQt6 import sip
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import SETTINGS_FILE

app = StickyNotesApp(sys.argv[:1])

def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

def disk():
    try:
        return json.load(open(SETTINGS_FILE, encoding="utf-8")).get("note_opacity")
    except (OSError, ValueError):
        return None

def open_slider():
    app.show_settings(); pump(50)
    dlg = [w for w in app._open_windows if isinstance(w, QDialog)][-1]
    sl = next(s for s in dlg.findChildren(QSlider) if (s.minimum(), s.maximum()) == (40, 100))
    sl.setFocus()
    return dlg, sl

# 1) arrow key, Settings closed at once
dlg, sl = open_slider()
QTest.keyClick(sl, Qt.Key.Key_Left)                   # real input: 100 → 99
check("strelica promijeni neprozirnost odmah", app._note_opacity == 99)
dlg.close()                                           # well inside the 250 ms debounce
# In the app the close comes from the main loop, so WA_DeleteOnClose destroys
# the dialog right away; here (outside any loop) flush that deletion by hand.
QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
check("dijalog Postavki stvarno unisten", sip.isdeleted(dlg))
pump(600)
check("K-161: Settings zatvoren odmah nakon strelice → 99 spremljeno", disk() == 99)

# 2) still debounced (no immediate write) — a held arrow key must not write per step
dlg, sl = open_slider()
QTest.keyClick(sl, Qt.Key.Key_Left)                   # 98
check("debounce: odmah nakon strelice jos nije zapisano", disk() == 99)
pump(600)
check("debounce: nakon stanke zapisano 98", disk() == 98)

# 3) arrow key, then Quit before the debounce fires
QTest.keyClick(sl, Qt.Key.Key_Left)                   # 97
app.quit_app()
check("K-161: Quit odmah nakon strelice → 97 spremljeno", disk() == 97)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
