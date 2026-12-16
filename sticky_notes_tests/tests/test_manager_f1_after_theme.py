"""Guard (review 2026-12 K-177): F1 in the Notes Manager survives theme changes.

A live theme change rebuilds the Manager's content, and each rebuild added another
F1 shortcut on the window itself; the old ones stayed (their parent is the window,
not the content being replaced). Two equal shortcuts are ambiguous to Qt and NEITHER
fires — after the first theme change F1 was dead for as long as that window stayed
open (a reopened Manager is a new window).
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

slot_errors = []
sys.excepthook = lambda *e: (slot_errors.append(f"{e[0].__name__}: {e[1]}"), sys.__excepthook__(*e))
from PyQt6.QtGui import QShortcut
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
opened = []
app.show_shortcuts = lambda *a: opened.append(1)     # before the Manager is built: it binds this
def pump():
    for _ in range(6): app.processEvents()
app.show_manager(); pump()
def f1():
    """How many times F1 opened the list (the key goes to the window, like a real one)."""
    m = app._manager; opened.clear(); m.activateWindow(); pump()
    QTest.keyClick(m.windowHandle(), Qt.Key.Key_F1); pump()
    return len(opened)
check("F1 opens the shortcut list", f1() == 1)
app._toggle_theme(); pump(); check("after a theme change", f1() == 1)
app._toggle_theme(); pump(); check("after the second", f1() == 1)
m = app._manager; m.tabs.setCurrentIndex(2); pump(); check("on another tab", f1() == 1)
check("one F1 shortcut on the window", len(m.findChildren(QShortcut)) == 1, len(m.findChildren(QShortcut)))
m.close(); pump(); app._toggle_theme(); pump(); app.show_manager(); pump()
check("a reopened Manager", app._manager is not m and f1() == 1)
check("no exceptions", not slot_errors, slot_errors)
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
os._exit(1 if fails else 0)
