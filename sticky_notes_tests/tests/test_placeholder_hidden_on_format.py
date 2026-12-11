"""K-133 (review 2026-12, prolaz 3): blijedi „Write your note here…” u praznoj
bilješci ne smije stajati na bloku koda (ni na točkici).

Točkica ga je sakrivala, `{ }` nije: tekst je ostao preko kutije koda — na svijetloj
bilješci tamnosivo na tamnoj kutiji, kao da je nešto upisano (izmjereno slikom,
`p3/odg/placeholder.png`). Pravilo sad: tekst se vidi samo dok je prazna bilješka
običan red; vraća se kad je opet običan — i kroz Ctrl+Z/Ctrl+Y, ne samo kroz gumb.

Pravi ulazi: gumbi `{ }` i točkice, prave tipke (Ctrl+Z, Ctrl+Y, Ctrl+A, Delete).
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextListFormat
from PyQt6.QtTest import QTest
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier


def fresh():
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); n.text_edit.setFocus(); QApplication.processEvents()
    return n, n.text_edit


def shown(te):
    """Vidi li se blijedi tekst: Qt ga crta kad je dokument prazan i tekst zadan."""
    return te.document().isEmpty() and te.placeholderText() != ""


def key(te, k, m=M.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents()


n, te = fresh()
check("prazna bilješka: blijedi tekst se vidi", shown(te))
n._toggle_code_block(); QApplication.processEvents()
check("{ } u praznoj bilješci: blijedi tekst sakriven", not shown(te) and te._is_code_block(te.document().begin()))
key(te, K.Key_Z, M.ControlModifier)
check("Ctrl+Z (natrag običan red): blijedi tekst opet tu",
      shown(te) and not te._is_code_block(te.document().begin()))
key(te, K.Key_Y, M.ControlModifier)
check("Ctrl+Y (opet kod): sakriven", not shown(te) and te._is_code_block(te.document().begin()))
n._toggle_code_block(); QApplication.processEvents()
check("{ } ponovno (kod isključen): blijedi tekst opet tu", shown(te))

n, te = fresh()
n._toggle_code_block(); QTest.keyClicks(te, "kod"); QApplication.processEvents()
key(te, K.Key_A, M.ControlModifier); key(te, K.Key_Delete)
check("kod upisan pa Ctrl+A + Delete: običan prazan red, blijedi tekst tu",
      shown(te) and not te._is_code_block(te.document().begin()))

n, te = fresh()
n._fmt_bullet(QTextListFormat.Style.ListDisc); QApplication.processEvents()
check("točkica u praznoj bilješci: sakriven (kao i prije)", not shown(te))
key(te, K.Key_Z, M.ControlModifier)
check("Ctrl+Z nakon točkice: blijedi tekst opet tu",
      shown(te) and te.document().begin().textList() is None)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
