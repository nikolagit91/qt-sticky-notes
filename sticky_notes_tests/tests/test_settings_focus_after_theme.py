"""Guard (review 2026-12 O-88): a theme change must not take the keyboard away in
Settings.

The change rebuilds the window's content, deleting the control the keyboard was on;
only the auto-schedule time fields got the focus back (K-92). On the theme box itself
Down went Light → Dark and the next Down nowhere — "Auto" could not be reached.

Keys are sent to the WINDOW, as a real keyboard's are (Qt hands them to the control
the window remembers), never to a control picked by the test.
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
DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QComboBox, QSlider, QSpinBox, QCheckBox, QTabBar, QPushButton
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt, QEvent, QCoreApplication
from PyQt6 import sip
from sticky_notes.app import StickyNotesApp
K = Qt.Key
slot_errors = []      # the rebuild runs from a timer: Qt only reports an exception there
sys.excepthook = lambda *e: slot_errors.append(f"{e[0].__name__}: {e[1]}")
app = StickyNotesApp(sys.argv[:1])
app._theme_scheduler._timer.stop()
app._theme_dark_start = app._theme_dark_end = "00:00"      # Auto = always light, at any hour

def pump():
    for _ in range(6): app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    app.processEvents()
app.show_settings(); pump()
dlg = next(w for w in app._open_windows if w.windowTitle() == "Settings")
def tab(name):
    t = dlg._tabs; t.setCurrentIndex([t.tabText(i) for i in range(t.count())].index(name)); pump()
def key(k): QTest.keyClick(dlg.windowHandle(), k); pump()
def combo(): return next(c for c in dlg.findChildren(QComboBox) if c.findData("auto") >= 0 and c.findData("dark") >= 0)

tab("Appearance"); old = combo(); old.setFocus(); pump()
key(K.Key_Down); check("theme box: Down → Dark", app._theme_mode == "dark", app._theme_mode)
check("Settings were really rebuilt", sip.isdeleted(old))
key(K.Key_Down); check("theme box: Down again → Auto", app._theme_mode == "auto", app._theme_mode)
key(K.Key_Up); key(K.Key_Up); check("theme box: Up, Up → Light", app._theme_mode == "light", app._theme_mode)

s = dlg.findChild(QSlider); s.setFocus(); pump(); key(K.Key_Left)
app._toggle_theme(); pump(); key(K.Key_Left)
check("opacity slider keeps the keyboard over a tray theme switch", app._note_opacity == 98, app._note_opacity)

# Not the first control of its kind: the right one, not just the same type.
tab("Note")
def spin(lo, hi): return next(x for x in dlg.findChildren(QSpinBox) if (x.minimum(), x.maximum()) == (lo, hi))
spin(168, 1000).setFocus(); pump(); w0, h0 = spin(240, 1200).value(), spin(168, 1000).value()
app._toggle_theme(); pump(); key(K.Key_Up)
check("note height keeps it (not the width beside it)",
      spin(168, 1000).value() > h0 and spin(240, 1200).value() == w0, (spin(240, 1200).value(), spin(168, 1000).value()))
box = next(c for c in dlg.findChildren(QCheckBox) if c.text() == "Enable code blocks"); box.setFocus(); pump()
app._toggle_theme(); pump(); key(K.Key_Space)
check("check box keeps it", app._code_blocks is True)
dlg._tabs.tabBar().setFocus(); pump(); i = dlg._tabs.currentIndex()
app._toggle_theme(); pump(); key(K.Key_Right)
check("tab bar keeps it", dlg._tabs.currentIndex() == i + 1, dlg._tabs.currentIndex())

check("no exception in any rebuild", not slot_errors, slot_errors)

# Nothing had the keyboard: the rebuild must still happen
for w in app._open_windows[:]: w.close()
pump(); app.show_settings(); pump()
dlg = next(w for w in app._open_windows if w.windowTitle() == "Settings" and w.isVisible())
f = dlg.focusWidget()
if f is not None: f.clearFocus()
old = combo()
check("(nothing has the keyboard)", dlg.focusWidget() is None, dlg.focusWidget())
app._toggle_theme(); pump()
check("no focused control: Settings are rebuilt all the same",
      sip.isdeleted(old) and combo().currentData() == app._theme_mode and not slot_errors, slot_errors)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
os._exit(1 if fails else 0)
