"""K-100 follow-up: with translated rows, the F1 window must fit its longest row
in every language. The dialog has an explicit setMinimumWidth (so the layout no
longer enforces its own minimum width), and the 15 px row font comes from a
stylesheet that hidden tab pages only receive when first shown — so the window
was sized for the smaller default font and German/Russian/French rows were cut
off ("Fett / Kursiv / Unterstrichen / Durchgestri…").

Real path: show_shortcuts() per language, visit every tab like a user, and
check that no row label is narrower than its text."""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_f1fit_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtWidgets import QMessageBox, QLabel, QApplication, QTabWidget
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import set_language, LANGUAGES

app = StickyNotesApp(sys.argv[:1])
for code, _ in LANGUAGES:
    set_language(code)            # tr() is called at build time, so this is enough
    app.show_shortcuts()
    dlg = [w for w in app._open_windows if w.isVisible()][-1]
    tabs = dlg.findChild(QTabWidget)
    cut = []
    for i in range(tabs.count()):
        tabs.setCurrentIndex(i)
        for _ in range(3):
            QApplication.processEvents()
        for lbl in tabs.widget(i).findChildren(QLabel):
            if lbl.isVisible() and not lbl.wordWrap() and lbl.width() < lbl.sizeHint().width():
                cut.append(f"{lbl.text()!r} {lbl.width()}<{lbl.sizeHint().width()}")
    check(f"[{code}] every F1 row fits", not cut, "; ".join(cut[:3]))
    dlg.close(); QApplication.processEvents()

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
