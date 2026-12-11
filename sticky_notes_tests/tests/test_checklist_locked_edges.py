"""T9 (review 2026-12, prolaz 3, mjerenje): RUBOVI zaključanog ☑ reda.

Zaključan ☑ red je odluka iz 2026-10/11 (tekst i format zaključani; brisanje koje
ga dosegne uzima CIJELI red; spajanje susjeda u njega odbijeno). Osnovno čuva
`test_checklist_checked_locked.py`; mjerenje mutacijama pokazalo je da RUBOVI
nisu čuvani (23/68 mutanata u `_delete_touching_locked`, `_delete_whole_line`,
`_remove_block_range`, premještanje redova na rubovima dokumenta…):
- Delete na POČETKU običnog reda ispod ☑ / Backspace na KRAJU reda iznad ☑ —
  obično brisanje znaka (nije spajanje, ne smije se odbiti);
- prazan red uz ☑ smije nestati; neprazan se ne smije spojiti;
- ☑ red kao zadnji / jedini red; selekcija koja ☑ red samo DODIRUJE na rubu
  (prijelom ostaje), selekcija točno ☑ reda, cijeli redovi do kraja dokumenta
  (bez praznog reda iza), samo prijelom ispred ☑ reda (ništa);
- izrezivanje (Ctrl+X) takve selekcije: u međuspremnik ide ono što je obrisano;
- Alt+↑/↓ na prvom/zadnjem redu ne radi ništa; red do kraja i početka
  dokumenta; kursor ide s redom; Ctrl+Z poništi jedan pomak.

Pravi ulazi: prave tipke (QTest), selekcija kursorom, gumb checkliste i kvačica.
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
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY, CHECK_DONE

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
note = app.create_new_note(""); app._global_save_timer.stop()
te = note.text_edit; doc = te.document()
note.show(); te.setFocus(); QApplication.processEvents()
E, D = CHECK_EMPTY, CHECK_DONE
K, M = Qt.Key, Qt.KeyboardModifier


def lines():
    return [doc.findBlockByNumber(i).text().replace(" ", " ") for i in range(doc.blockCount())]


def setup(spec):
    """spec: lista (tekst, vrsta, razina): vrsta '' običan, 'e' ☐, 'd' ☑."""
    te.setPlainText("\n".join(t for t, _, _ in spec))
    for bn, (t, kind, lvl) in enumerate(spec):
        if kind:
            c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position()); te.setTextCursor(c)
            te.toggle_checklist()
    for bn, (t, kind, lvl) in enumerate(spec):
        for _ in range(lvl):
            c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position()); te.setTextCursor(c)
            QTest.keyClick(te, K.Key_Tab)
    for bn, (t, kind, lvl) in enumerate(spec):
        if kind == "d":
            te.toggle_checkbox(doc.findBlockByNumber(bn).position())
    QApplication.processEvents()


def text_start(bn):
    b = doc.findBlockByNumber(bn)
    return b.position() + (te._box_len(b.text()) if te._is_check_line(b.text()) else 0)


def end(bn):
    b = doc.findBlockByNumber(bn)
    return b.position() + b.length() - 1


def caret(p):
    c = te.textCursor(); c.setPosition(p); te.setTextCursor(c)


def select(a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c)


def key(k, m=M.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents()


P = lambda t: (t, "", 0)
DONE = lambda t, l=0: (t, "d", l)
OPEN = lambda t, l=0: (t, "e", l)

# ── bez selekcije: susjedi ☑ reda ──────────────────────────────────────────────
setup([DONE("gotovo"), P("ispod")])
caret(doc.findBlockByNumber(1).position()); key(K.Key_Backspace)
check("Backspace na početku nepraznog reda ispod ☑: odbijeno (bez spajanja)", lines() == [f"{D} gotovo", "ispod"], lines())
caret(doc.findBlockByNumber(1).position()); key(K.Key_Delete)
check("Delete na POČETKU reda ispod ☑: obično brisanje znaka", lines() == [f"{D} gotovo", "spod"], lines())

setup([P("iznad"), DONE("gotovo")])
caret(end(0)); key(K.Key_Delete)
check("Delete na kraju nepraznog reda iznad ☑: odbijeno", lines() == ["iznad", f"{D} gotovo"], lines())
caret(end(0)); key(K.Key_Backspace)
check("Backspace na KRAJU reda iznad ☑: obično brisanje znaka", lines() == ["izna", f"{D} gotovo"], lines())

setup([DONE("gotovo"), P("")])
caret(doc.findBlockByNumber(1).position()); key(K.Key_Backspace)
check("Backspace u PRAZNOM redu ispod ☑: prazan red nestane, ☑ red cijel", lines() == [f"{D} gotovo"], lines())
setup([P(""), DONE("gotovo")])
caret(0); key(K.Key_Delete)
check("Delete u PRAZNOM redu iznad ☑: prazan red nestane", lines() == [f"{D} gotovo"], lines())

# ── ☑ red kao zadnji / jedini red ─────────────────────────────────────────────
setup([P("prvi"), DONE("zadnji")])
caret(text_start(1) + 2); key(K.Key_Backspace)
check("Backspace u ☑ redu koji je ZADNJI: red nestane, bez praznog reda", lines() == ["prvi"], lines())
setup([DONE("jedini")])
caret(text_start(0) + 1); key(K.Key_Delete)
check("Delete u ☑ redu koji je JEDINI: bilješka prazna", lines() == [""], lines())
setup([DONE("roditelj"), OPEN("dijete", 1), P("kraj")])   # kvačica na roditelju označi i dijete
check("set-up: roditelj i dijete ☑", lines()[:2] == [f"{D} roditelj", f"{D} dijete"], lines())
caret(text_start(0) + 1); key(K.Key_Backspace)
check("brisanje ☑ roditelja: podstavka se podigne na njegovo mjesto",
      lines() == [f"{D} dijete", "kraj"] and doc.findBlockByNumber(0).blockFormat().indent() == 0,
      (lines(), doc.findBlockByNumber(0).blockFormat().indent()))

# ── selekcija koja ☑ red samo DODIRUJE ─────────────────────────────────────────
setup([P("abcdef"), DONE("gotovo"), P("ghijkl")])
select(3, doc.findBlockByNumber(1).position()); key(K.Key_Delete)
check("selekcija do POČETKA ☑ reda: briše se samo iznad, prijelom ostaje",
      lines() == ["abc", f"{D} gotovo", "ghijkl"], lines())
setup([P("abcdef"), DONE("gotovo"), P("ghijkl")])
select(end(1), doc.findBlockByNumber(2).position() + 3); key(K.Key_Delete)
check("selekcija od KRAJA ☑ reda: briše se samo ispod, prijelom ostaje",
      lines() == ["abcdef", f"{D} gotovo", "jkl"], lines())
setup([P("abcdef"), DONE("gotovo"), P("ghijkl")])
select(end(0), doc.findBlockByNumber(1).position()); key(K.Key_Delete)
check("selekcija samo prijeloma ispred ☑ reda: ništa se ne briše", lines() == ["abcdef", f"{D} gotovo", "ghijkl"], lines())
setup([P("abcdef"), DONE("gotovo"), P("ghijkl")])
select(doc.findBlockByNumber(1).position(), end(1)); key(K.Key_Delete)
check("selekcija točno ☑ reda: red nestane, bez praznog reda", lines() == ["abcdef", "ghijkl"], lines())
setup([P("abcdef"), DONE("gotovo"), P("ghijkl")])
select(3, text_start(1) + 2); key(K.Key_Delete)
check("selekcija u SREDINU ☑ reda: ☑ red uzet cijeli", lines() == ["abc", "ghijkl"], lines())
setup([P("abcdef"), P("srednji"), DONE("zadnji")])
select(doc.findBlockByNumber(1).position(), end(2)); key(K.Key_Delete)
check("cijeli redovi do kraja dokumenta (s ☑): bez praznog reda iza", lines() == ["abcdef"], lines())
setup([DONE("prvi"), P("drugi"), P("treci")])
select(0, end(1)); key(K.Key_Delete)
check("cijeli redovi od početka dokumenta (s ☑): bez praznog reda", lines() == ["treci"], lines())

# ── izrezivanje ───────────────────────────────────────────────────────────────
setup([P("abcdef"), DONE("gotovo"), P("ghijkl")])
select(3, doc.findBlockByNumber(1).position()); key(K.Key_X, M.ControlModifier)
check("Ctrl+X do početka ☑ reda: u međuspremniku samo obrisano",
      QApplication.clipboard().text() == "def" and lines() == ["abc", f"{D} gotovo", "ghijkl"],
      (repr(QApplication.clipboard().text()), lines()))

# ── premještanje redova (Alt+↑/↓) na rubovima ─────────────────────────────────
setup([OPEN("a"), OPEN("b"), OPEN("c")])
caret(text_start(0)); key(K.Key_Up, M.AltModifier)
check("Alt+↑ na prvom redu: ništa", lines() == [f"{E} a", f"{E} b", f"{E} c"], lines())
caret(text_start(2)); key(K.Key_Down, M.AltModifier)
check("Alt+↓ na zadnjem redu: ništa", lines() == [f"{E} a", f"{E} b", f"{E} c"], lines())
caret(text_start(1) + 1); key(K.Key_Down, M.AltModifier)
check("Alt+↓ na pretposljednjem: postane zadnji", lines() == [f"{E} a", f"{E} c", f"{E} b"], lines())
check("…kursor ide s redom", te.textCursor().block().blockNumber() == 2, te.textCursor().block().blockNumber())
setup([OPEN("p"), OPEN("q"), OPEN("r"), OPEN("s")])
caret(text_start(0)); key(K.Key_Down, M.AltModifier); key(K.Key_Down, M.AltModifier); key(K.Key_Down, M.AltModifier)
check("Alt+↓ triput: prvi red ode na kraj dokumenta",
      lines() == [f"{E} q", f"{E} r", f"{E} s", f"{E} p"] and te.textCursor().block().blockNumber() == 3, lines())
key(K.Key_Up, M.AltModifier); key(K.Key_Up, M.AltModifier); key(K.Key_Up, M.AltModifier)
check("Alt+↑ triput: natrag na početak", lines() == [f"{E} p", f"{E} q", f"{E} r", f"{E} s"], lines())
key(K.Key_Z, M.ControlModifier)
check("Ctrl+Z poništi jedan pomak", lines() == [f"{E} q", f"{E} p", f"{E} r", f"{E} s"], lines())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
