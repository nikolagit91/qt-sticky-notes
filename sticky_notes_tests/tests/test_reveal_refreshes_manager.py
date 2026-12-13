"""O-73 (review 2026-12, prolaz 2; twin of 2026-11 O-15): choosing a HIDDEN note
in the search palette shows it — an open Notes Manager must then stop showing
that row's "hidden" eye, whose click would hide the note again. Driven through
the real inputs: ✕ on the note, typing + Enter in the palette, clicks on the eye."""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_o73_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QApplication, QPushButton
from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import tr
app = StickyNotesApp(sys.argv[:1])   # single app instance (avoids teardown segfault)

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def settle():
    for _ in range(5):
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

SHOW, HIDE = tr("Show Note"), tr("Hide Note")
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); n.text_edit.setPlainText("jabuka crvena"); settle()
n.btn_close.click(); settle()                           # ✕ = hide the note
check("note hidden by its ✕", n._hidden and not n.isVisible())

app.show_manager(); settle()
m = app._manager
def eye():
    row = m._active_rows[0][0]
    return next(b for b in row.findChildren(QPushButton) if b.toolTip() in (SHOW, HIDE))
check("Manager eye says hidden", eye().toolTip() == SHOW)

app.show_search(); p = app._search_palette; settle()
QTest.keyClicks(p.search, "jabuka"); settle()
QTest.keyClick(p.search, Qt.Key.Key_Return); settle()   # pick it in the palette
check("search shows the note", n.isVisible() and not n._hidden)
check("Manager eye follows: says shown", eye().toolTip() == HIDE)

eye().click(); settle()                                 # the eye now HIDES, as it says
check("eye click hides it (matches its label)", n._hidden and not n.isVisible())
eye().click(); settle()
check("eye click shows it again", n.isVisible() and not n._hidden)

m.close(); settle()                                     # palette with NO Manager open
n.btn_close.click(); settle()
app.show_search(); p = app._search_palette; settle()
QTest.keyClicks(p.search, "jabuka"); settle()
QTest.keyClick(p.search, Qt.Key.Key_Return); settle()
check("without a Manager the reveal still works", n.isVisible() and not n._hidden)

print()
print(f"{len(fails)} FAIL" if fails else "ALL PASS")
os._exit(1 if fails else 0)
