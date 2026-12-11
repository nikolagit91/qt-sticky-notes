"""K-130 (review 2026-12, prolaz 3, mjerenje): `{ }` u PRAZNOJ bilješci.

Blok koda dobio je razmak iznad/ispod 0 umjesto rubnog (11 px):
`_reflow_code_spacing` preskače prazan dokument, a tipkanje ne mijenja broj
redova pa se razmak nije ni kasnije postavio. Prva promjena TEME ga je tek
„popravila” → tema je mijenjala spremljeni dokument i dodavala korak
poništavanja (prvi Ctrl+Z nakon teme „ne radi ništa”). Razred K-18: tema smije
samo drugačije crtati.

Pravi ulazi: `{ }` (gumb) u praznoj bilješci, tipkanje (QTest), promjena teme
kroz pravi put (`_set_theme_mode`), Ctrl+Z.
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
from PyQt6.QtTest import QTest
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CODE_BLOCK_PAD_Y, CODE_BLOCK_GAP

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
EDGE = CODE_BLOCK_PAD_Y + CODE_BLOCK_GAP

n = app.create_new_note(""); app._global_save_timer.stop()
n.show(); te = n.text_edit; te.setFocus(); QApplication.processEvents()
n._toggle_code_block(); QApplication.processEvents()
bf = te.document().begin().blockFormat()
check("{ } u praznoj bilješci: razmak iznad/ispod = rubni", (bf.topMargin(), bf.bottomMargin()) == (EDGE, EDGE),
      (bf.topMargin(), bf.bottomMargin()))
QTest.keyClicks(te, "a"); QApplication.processEvents()
bf = te.document().begin().blockFormat()
check("…i nakon tipkanja", (bf.topMargin(), bf.bottomMargin()) == (EDGE, EDGE), (bf.topMargin(), bf.bottomMargin()))
check("blok je i dalje kod (prazna bilješka ga nije vratila na običan red)", te._is_code_block(te.document().begin()))

html0 = te.toHtml(); u0 = te.document().availableUndoSteps()
for mode in ("dark", "light"):
    app._set_theme_mode(mode); QApplication.processEvents()
check("promjena teme (tamna → svijetla) ne mijenja dokument", te.toHtml() == html0)
check("…ni broj koraka poništavanja", te.document().availableUndoSteps() == u0,
      (u0, te.document().availableUndoSteps()))
te.setFocus()
QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); QApplication.processEvents()
check("prvi Ctrl+Z nakon teme poništi tipkanje", te.toPlainText() == "", repr(te.toPlainText()))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
