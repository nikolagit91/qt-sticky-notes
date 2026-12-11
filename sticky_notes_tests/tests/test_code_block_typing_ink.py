"""K-128 (review 2026-12, prolaz 3, mjerenje): kod upisan nakon kretnje kursora
po PRAZNOM redu bloka koda bio je tamno na tamnoj kutiji.

`{ }` na praznom redu postavi format za tipkanje sa svijetlom bojom koda. Ali
bilo koja kretnja kursora (strelica, End, Home…) na praznom redu vrati format
za tipkanje na format praznog bloka — BEZ boje koda → upisani kod je tamni tekst
na tamnoj kutiji (gotovo nevidljiv). Klik mišem nije kvario. Promjena teme ga je
tek „popravljala” (i time mijenjala dokument). Nađeno proširenim testerom.

Pravi ulazi: `{ }` (gumb), prave tipke (QTest), tipkanje. Provjera: svaki znak
u bloku koda nosi boju koda (istu kao kad se tipka odmah nakon `{ }`); tekst
izvan bloka je ne nosi.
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

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier


def colours(te, in_code):
    """Boje (ili None) svih znakova u blokovima koda (in_code) ili izvan njih."""
    out = []
    b = te.document().begin()
    while b.isValid():
        if te._is_code_block(b) == in_code:
            it = b.begin()
            while not it.atEnd():
                f = it.fragment(); fg = f.charFormat().foreground()
                out.append(fg.color().name() if fg.style() != Qt.BrushStyle.NoBrush else None)
                it += 1
        b = b.next()
    return out


def fresh(text=""):
    n = app.create_new_note(text); app._global_save_timer.stop()
    n.resize(320, 300); n.show(); QApplication.processEvents()
    te = n.text_edit; te.setFocus(); QApplication.processEvents()
    return n, te


# referenca: { } pa odmah tipkanje
n, te = fresh(); n._toggle_code_block(); QApplication.processEvents()
QTest.keyClicks(te, "print(x)")
ref = colours(te, True)
check("referenca: kod ima boju koda", ref and all(c == ref[0] for c in ref) and ref[0] is not None, ref)
CODE = ref[0]

moves = {
    "Dolje": [(K.Key_Down, M.NoModifier)],
    "Gore": [(K.Key_Up, M.NoModifier)],
    "End": [(K.Key_End, M.NoModifier)],
    "Home": [(K.Key_Home, M.NoModifier)],
    "Desno": [(K.Key_Right, M.NoModifier)],
    "Lijevo": [(K.Key_Left, M.NoModifier)],
    "Shift+End": [(K.Key_End, M.ShiftModifier)],
}
for name, keys in moves.items():
    n, te = fresh(); n._toggle_code_block(); QApplication.processEvents()
    for k, m in keys:
        QTest.keyClick(te, k, m)
    QTest.keyClicks(te, "print(x)")
    got = colours(te, True)
    check(f"prazna bilješka → {{ }} → {name} → tipkanje: kod u boji koda", got and all(c == CODE for c in got), got)

# prazan red usred bloka (Enter u bloku) pa kretnja
n, te = fresh(); n._toggle_code_block(); QApplication.processEvents()
QTest.keyClicks(te, "a = 1"); QTest.keyClick(te, K.Key_Return)
QTest.keyClick(te, K.Key_Up); QTest.keyClick(te, K.Key_Down)
QTest.keyClicks(te, "b = 2")
got = colours(te, True)
check("prazan novi red u bloku → Gore/Dolje → tipkanje: kod u boji koda", got and all(c == CODE for c in got), got)

# tekst IZVAN bloka ne smije dobiti boju koda (svijetlo na papiru)
n, te = fresh("iznad"); QApplication.processEvents()
c = te.textCursor(); c.movePosition(c.MoveOperation.End); te.setTextCursor(c)
QTest.keyClick(te, K.Key_Return)
n._toggle_code_block(); QApplication.processEvents()
QTest.keyClicks(te, "kod")
QTest.keyClick(te, K.Key_Return, M.ControlModifier)        # izlaz iz bloka
QTest.keyClick(te, K.Key_Up); QTest.keyClick(te, K.Key_Down)
QTest.keyClicks(te, "ispod")
outside = colours(te, False)
check("tekst izvan bloka nema boju koda", CODE not in outside, outside)
check("…a kod u bloku ima", all(c == CODE for c in colours(te, True)), colours(te, True))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
