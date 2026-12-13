"""O-72 (review 2026-12, prolaz 2): a note's window title follows its automatic
name (the first line) while the user types — it used to be set only when the
note was built or renamed, so a new note stayed "Untitled" until a restart.
Driven through real key presses; the title follows once typing settles (the
same debounce as saving)."""
import sys, os, time, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_o72_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])   # single app instance (avoids teardown segfault)

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def settle(secs=0.9):          # longer than the typing debounce (600 ms)
    end = time.time() + secs
    while time.time() < end:
        QApplication.processEvents(); time.sleep(0.01)

for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); settle(0.2)
check("new note starts as Untitled", n.windowTitle() == "Untitled")

n.text_edit.setFocus()
QTest.keyClicks(n.text_edit, "Kupovina"); settle()
check("typed first line becomes the window title", n.windowTitle() == "Kupovina")

QTest.keyClick(n.text_edit, Qt.Key.Key_Return)
QTest.keyClicks(n.text_edit, "mlijeko"); settle()
check("a second line does not change it", n.windowTitle() == "Kupovina")

QTest.keyClick(n.text_edit, Qt.Key.Key_Home, Qt.KeyboardModifier.ControlModifier)
QTest.keyClicks(n.text_edit, "Velika "); settle()
check("editing the first line follows", n.windowTitle() == "Velika Kupovina")

n.set_title("Moje ime"); settle(0.1)
check("custom name is the title", n.windowTitle() == "Moje ime")
QTest.keyClicks(n.text_edit, "x"); settle()
check("typing keeps the custom name", n.windowTitle() == "Moje ime")
n.set_title("")
check("back to the automatic name", n.windowTitle() == "Velika xKupovina")

QTest.keyClick(n.text_edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
QTest.keyClick(n.text_edit, Qt.Key.Key_Delete); settle()
check("emptied note is Untitled again", n.windowTitle() == "Untitled")

QTest.keyClicks(n.text_edit, "a" * 70); settle()
check("long first line is capped at 60", n.windowTitle() == "a" * 59 + "…")

print()
print(f"{len(fails)} FAIL" if fails else "ALL PASS")
os._exit(1 if fails else 0)
