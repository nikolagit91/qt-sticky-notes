"""K-134 (review 2026-12, prolaz 3): Ctrl+Z/Ctrl+Y bloka koda na praznom redu
mora osvježiti gumbe i font kojim se tipka.

Korisnik (GNOME): prvi red, `{ }` → Ctrl+Z → gumb `{ }` i oznaka boje ostanu
upaljeni, prvo upisano slovo izađe monospace, drugo opet normalno. Uzrok (izmjereno):
Ctrl+Z ne pomakne kursor → nema `cursorPositionChanged`, a samo na njega su bili
spojeni gumbi i font tipkanja; na 1. redu Qt 6.4.2 k tome ne zapisuje block char
format u povijest poništavanja, pa prazan red i dalje nudi monospace. Na Ctrl+Z se
javi `currentCharFormatChanged` — na njega se sad osvježava i jedno i drugo.

Prvi I drugi red (memorija qt-first-block-charformat-undo), Ctrl+Z i Ctrl+Y,
prave tipke.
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
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CODE_FONT_FAMILY

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier


def key(te, k, m=M.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents()


def typed_family(te, ch):
    """Upiši jedan znak i vrati obitelj fonta kojom je upisan."""
    QTest.keyClicks(te, ch); QApplication.processEvents()
    c = QTextCursor(te.document()); c.setPosition(te.textCursor().position())
    return (c.charFormat().fontFamilies() or [None])[0]


def fresh(where):
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); te = n.text_edit; te.setFocus(); QApplication.processEvents()
    if where == "2. red":
        QTest.keyClicks(te, "x"); key(te, K.Key_Return)
    n._toggle_code_block(); QApplication.processEvents()
    return n, te


for where in ("1. red", "2. red"):
    # Ctrl+Z pa tipkanje
    n, te = fresh(where)
    plain = te._note_family()
    check(f"{where}: {{ }} upaljen, boja koda na gumbu",
          n.btn_code.isChecked() and not n._text_color_default)
    key(te, K.Key_Z, M.ControlModifier)
    check(f"{where}: Ctrl+Z → red više nije kod", not te._is_code_block(te.textCursor().block()))
    check(f"{where}: Ctrl+Z → gumb {{ }} ugašen", not n.btn_code.isChecked())
    check(f"{where}: Ctrl+Z → oznaka boje opet zadana", n._text_color_default)
    check(f"{where}: Ctrl+Z → tipka se fontom bilješke",
          (te.currentCharFormat().fontFamilies() or [None])[0] == plain,
          te.currentCharFormat().fontFamilies())
    fam = typed_family(te, "a")
    check(f"{where}: prvo slovo nakon Ctrl+Z je fontom bilješke (ne monospace)", fam == plain, fam)
    check(f"{where}: gumb {{ }} ugašen i nakon slova", not n.btn_code.isChecked())

    # Ctrl+Z, Ctrl+Y pa tipkanje
    n, te = fresh(where)
    key(te, K.Key_Z, M.ControlModifier); key(te, K.Key_Y, M.ControlModifier)
    check(f"{where}: Ctrl+Y → opet kod, gumb upaljen",
          te._is_code_block(te.textCursor().block()) and n.btn_code.isChecked())
    check(f"{where}: Ctrl+Y → boja koda na gumbu", not n._text_color_default)
    fam = typed_family(te, "k")
    fg = te.textCursor().charFormat().foreground().color()
    check(f"{where}: Ctrl+Y pa slovo → monospace u boji koda",
          fam == CODE_FONT_FAMILY and fg == te.code_fg_color, (fam, fg.name()))

# Undo iz izbornika desnog klika (isti put kao tipka, druga ulazna točka)
from PyQt6.QtWidgets import QMenu
from PyQt6.QtGui import QContextMenuEvent
from PyQt6.QtCore import QPoint

def menu_undo(te):
    orig = QMenu.exec
    def run(menu, *a, **k):
        act = next(x for x in menu.actions() if x.objectName() == "edit-undo")
        act.trigger()
    QMenu.exec = run
    try:
        te.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse,
                                              QPoint(5, 5), te.mapToGlobal(QPoint(5, 5))))
    finally:
        QMenu.exec = orig
    QApplication.processEvents()

n, te = fresh("1. red")
plain = te._note_family()
menu_undo(te)
check("izbornik Undo: red više nije kod", not te._is_code_block(te.textCursor().block()))
check("izbornik Undo: gumb { } ugašen, oznaka boje zadana",
      not n.btn_code.isChecked() and n._text_color_default)
fam = typed_family(te, "a")
check("izbornik Undo: prvo slovo fontom bilješke", fam == plain, fam)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
