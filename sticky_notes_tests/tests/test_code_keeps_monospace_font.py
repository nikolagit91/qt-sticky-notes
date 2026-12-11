"""K-132 (review 2026-12, prolaz 3, mjerenje; bio O-54, korisnik: opcija A):
promjena fonta ne dira kod — kod uvijek ostaje `Monospace`.

Font iz alatne trake pisao se i na kod (blok koda i inline kod, selekcijom ili
tipkanjem u kodu). Prva promjena teme ga je vraćala na `Monospace` → tema je
mijenjala spremljeni dokument i dodavala 1–4 prazna koraka poništavanja, a
korisnikov izbor tiho nestajao (`probe_k132.log`). Odluka A: kod je kod —
font ga ne mijenja; ostatak selekcije dobije font normalno, u jednom Ctrl+Z.

Pravi ulazi: `{ }` i inline gumb, selekcija / kursor, `_apply_font_family`
(isto što zove izbornik fonta), tipkanje (QTest), tema kroz `_set_theme_mode`.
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
from PyQt6.QtGui import QTextCursor
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CODE_FONT_FAMILY

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()


def runs(te):
    """[(tekst, je li kod, obitelji)] po fragmentu."""
    out = []
    b = te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); cf = f.charFormat()
            out.append((f.text(), te._is_code_block(b) or te._is_inline_code(cf), cf.fontFamilies()))
            it += 1
        b = b.next()
    return out


def block_code(n, te):
    n._toggle_code_block(); QTest.keyClicks(te, "kod")


def inline_code(n, te):
    QTest.keyClicks(te, "a ")
    n._toggle_inline_code(); QTest.keyClicks(te, "kod"); n._toggle_inline_code()
    QTest.keyClicks(te, " b")


def select(a, z):
    def f(te):
        c = QTextCursor(te.document()); c.setPosition(a); c.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
        te.setTextCursor(c)
    return f


def caret(p):
    def f(te):
        c = te.textCursor(); c.setPosition(p); te.setTextCursor(c)
    return f


def whole(te):
    c = QTextCursor(te.document()); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)


cases = [("blok koda, selekcija koda", block_code, select(0, 3)),
         ("blok koda, kursor u kodu + tipkanje", block_code, caret(2)),
         ("inline kod, selekcija", inline_code, select(2, 5)),
         ("inline kod, kursor u njemu + tipkanje", inline_code, caret(4)),
         ("Ctrl+A bilješke s inline kodom", inline_code, whole)]
for label, setup, place in cases:
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); te = n.text_edit; te.setFocus(); QApplication.processEvents()
    setup(n, te); QApplication.processEvents()
    before = te.toPlainText()
    place(te)
    n._apply_font_family("Serif"); QApplication.processEvents()
    if not te.textCursor().hasSelection():
        QTest.keyClicks(te, "Z")
    got = runs(te)
    code_ok = all(fams == [CODE_FONT_FAMILY] for _, is_code, fams in got if is_code)
    check(f"{label}: kod ostao {CODE_FONT_FAMILY}", code_ok, got)
    if place is whole:
        check(f"{label}: ostatak teksta dobio Serif", all(fams == ["Serif"] for _, is_code, fams in got if not is_code), got)
    html0 = te.toHtml(); u0 = te.document().availableUndoSteps()
    app._set_theme_mode("dark"); app._set_theme_mode("light"); QApplication.processEvents()
    check(f"{label}: promjena teme ne mijenja dokument", te.toHtml() == html0)
    check(f"{label}: …ni broj koraka poništavanja", te.document().availableUndoSteps() == u0,
          (u0, te.document().availableUndoSteps()))
    if place is whole:
        te.setFocus()
        QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); QApplication.processEvents()
        check(f"{label}: jedan Ctrl+Z vrati font cijele selekcije",
              all(fams != ["Serif"] for _, _, fams in runs(te)) and te.toPlainText() == before, runs(te))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
