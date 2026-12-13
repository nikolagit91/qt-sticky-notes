"""Guard (review 2026-12 K-164): a theme change while Settings' font picker is
open must not break the picker or lose the chosen font.

A live theme change rebuilds the Settings content in place (the old widgets
are deleted). The font picker runs its own modal loop and its "Select" wrote
to the OLD font button: after a tray "Toggle theme" (the tray is not blocked by
Qt's modality) or an Auto boundary, Select raised RuntimeError, the picker
stayed open and the choice never reached Settings.
Path: real clicks — the font button, the tray's theme toggle (_toggle_theme),
a row in the list, Select, then "Apply to New Notes".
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

errors = []
_hook = sys.excepthook
sys.excepthook = lambda t, v, tb: (errors.append(f"{t.__name__}: {v}"), _hook(t, v, tb))

from PyQt6.QtWidgets import QApplication, QDialog, QPushButton, QListWidget, QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import QTimer
from PyQt6 import sip
from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
st = {}

def settings():
    return [w for w in app._open_windows if isinstance(w, QDialog)][-1]

def font_btn(dlg):
    return next(b for b in dlg.findChildren(QPushButton)
                if b.text() in (app._default_font_family, st.get("want")))

def step1():
    app.show_settings()
    st["theme0"] = app._theme
    st["btn0"] = font_btn(settings())
    QTimer.singleShot(300, step2)
    st["btn0"].click()                               # opens the modal picker

def step2():
    picker = QApplication.activeModalWidget()
    st["picker"] = picker
    app._toggle_theme()                              # tray "Toggle theme"
    QTimer.singleShot(400, step3)

def step3():
    picker = st["picker"]
    check("tema se promijenila", app._theme != st["theme0"])
    lst = picker.findChild(QListWidget)
    lst.setCurrentRow(3)
    st["want"] = lst.currentItem().text()
    next(b for b in picker.findChildren(QPushButton) if b.text() == tr("Select")).click()
    QTimer.singleShot(800, step4)

def step4():
    check("K-164: „Select” radi — izbor fonta se zatvorio",
          sip.isdeleted(st["picker"]) or not st["picker"].isVisible())
    check("K-164: bez greške (izbrisani gumb)", errors == [])
    dlg = settings()
    check("Postavke su ipak obnovljene za novu temu (nakon zatvaranja izbora)",
          sip.isdeleted(st["btn0"]))
    names = [b.text() for b in dlg.findChildren(QPushButton)]
    check("K-164: obnovljene Postavke pokazuju izabrani font", st["want"] in names)
    applies = [b for b in dlg.findChildren(QPushButton) if b.text() == tr("Apply to New Notes")]
    applies[0].click()                               # the font section's Apply (first)
    check("K-164: „Apply to New Notes” spremi izabrani font",
          app._default_font_family == st["want"])
    print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
    sys.stdout.flush()
    os._exit(1 if fails else 0)

QTimer.singleShot(1000, step1)
QTimer.singleShot(15000, lambda: (print("  FAIL   isteklo vrijeme (izbor fonta ostao otvoren?)"), os._exit(1)))
app.exec()
