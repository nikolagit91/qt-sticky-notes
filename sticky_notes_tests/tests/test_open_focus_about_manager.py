"""Guard: About and the Manager open with the keyboard focus where a key press
does what the user expects.

Before (review 2026-11 pass 4, second comb, measured offscreen AND on xcb):
- K-81: About opened with the focus on "Buy me a coffee" — the first button in
  the tab chain, and in a QDialog the focused button is the one Enter presses.
  Enter, the usual reflex to dismiss a dialog, opened Ko-fi in the browser and
  left About open.
- K-82: the Manager opened with the focus on "+" (New Note): Space made a new
  note, and typed letters went nowhere until the search box was clicked.
"""
import sys, os, tempfile, atexit, shutil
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QApplication, QDialog, QPushButton, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtTest import QTest
opened = []
QDesktopServices.openUrl = staticmethod(lambda u: opened.append(u.toString()) or True)
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])


def settle():
    for _ in range(5):
        QApplication.processEvents()
    QTest.qWait(50)


def name(w):
    return f"{type(w).__name__} {getattr(w, 'text', lambda: '')()!r}" if w else None


print("K-81: About")
app.show_about(); settle()
dlg = [w for w in app._open_windows if isinstance(w, QDialog)
       and w.windowTitle() == "About Sticky Notes"][0]
ok = [b for b in dlg.findChildren(QPushButton) if b.text() == "OK"][0]
donate = [b for b in dlg.findChildren(QPushButton) if "coffee" in b.text().lower()][0]
check("opens with the focus on OK", app.focusWidget() is ok, name(app.focusWidget()))
check("donate stays reachable from the keyboard (Tab)",
      donate.focusPolicy() != Qt.FocusPolicy.NoFocus)
QTest.keyClick(app.focusWidget() or dlg, Qt.Key.Key_Return); settle()
check("Enter does not open the browser", opened == [], opened)
check("Enter closes About", not any(w is dlg for w in app._open_windows))

print("K-82: Manager")
app.show_manager(); settle()
mgr = app._manager
check("opens with the focus in the search box", app.focusWidget() is mgr._search,
      name(app.focusWidget()))
before = len(app.notes)
QTest.keyClick(app.focusWidget() or mgr, Qt.Key.Key_Space); settle()
check("Space does not make a new note", len(app.notes) == before, (before, len(app.notes)))
QTest.keyClicks(app.focusWidget() or mgr, "kruh"); settle()
check("typed letters go into the search", mgr._search.text().strip() == "kruh", repr(mgr._search.text()))
app._set_theme("dark"); settle()
check("after a live theme change the focus is in the (rebuilt) search box",
      app.focusWidget() is mgr._search and mgr._search.text().strip() == "kruh",
      (name(app.focusWidget()), mgr._search.text()))

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
