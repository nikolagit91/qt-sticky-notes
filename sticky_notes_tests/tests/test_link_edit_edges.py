"""T11 (review 2026-12, prolaz 3, mjerenje): tipkanje i brisanje na RUBOVIMA linka.

Link je cjelina: Backspace/Delete uz njega briše cijeli link, tipkanje UNUTAR
njega ide iza njega (link se ne razreže ni produži). Mjerenje: 35 mutanata oko
linkova prošlo je suite — rubovi nisu bili čuvani:
- Backspace JEDAN znak iza linka briše taj znak, ne link;
- dva linka jedan do drugog: Backspace/Delete briše samo onaj uz kursor;
- link na samom kraju/početku bilješke;
- tipkanje i Enter usred linka.

Pravi ulazi: Ctrl+V (QTest) za linkove, prave tipke.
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

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier
A, B = "https://a.com/x", "https://b.com/y"


def fresh():
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); te = n.text_edit; te.setFocus(); QApplication.processEvents()
    return te


def paste(te, t):
    QApplication.clipboard().setText(t)
    QTest.keyClick(te, K.Key_V, M.ControlModifier); QApplication.processEvents()


def key(te, k, m=M.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents()


def caret(te, p):
    c = te.textCursor(); c.setPosition(p); te.setTextCursor(c)


def links(te):
    out = []; b = te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); cf = f.charFormat()
            if cf.isAnchor() and cf.anchorHref():
                if out and out[-1][1] == cf.anchorHref() and out[-1][2] == f.position():
                    out[-1] = (out[-1][0] + f.text(), cf.anchorHref(), f.position() + f.length())
                else:
                    out.append((f.text(), cf.anchorHref(), f.position() + f.length()))
            it += 1
        b = b.next()
    return [(t, h) for t, h, _ in out]


te = fresh(); paste(te, A); QTest.keyClicks(te, " ")
key(te, K.Key_Backspace)
check("Backspace jedan znak IZA linka: obriše taj znak, link ostane", te.toPlainText() == A and links(te) == [(A, A)],
      (te.toPlainText(), links(te)))
key(te, K.Key_Backspace)
check("Backspace odmah uz kraj linka: cijeli link nestane", te.toPlainText() == "", te.toPlainText())

te = fresh(); paste(te, A); paste(te, B)
check("set-up: dva linka jedan do drugog", links(te) == [(A, A), (B, B)], links(te))
key(te, K.Key_Backspace)
check("dva linka: Backspace na kraju briše samo drugi", links(te) == [(A, A)] and te.toPlainText() == A, links(te))
te = fresh(); paste(te, A); paste(te, B)
caret(te, 0); key(te, K.Key_Delete)
check("dva linka: Delete na početku bilješke briše samo prvi", links(te) == [(B, B)] and te.toPlainText() == B, links(te))
caret(te, len(B)); key(te, K.Key_Delete)
check("Delete na kraju bilješke iza linka: ništa", links(te) == [(B, B)], links(te))
caret(te, 0); key(te, K.Key_Backspace)
check("Backspace na početku bilješke ispred linka: ništa", links(te) == [(B, B)], links(te))

te = fresh(); QTest.keyClicks(te, "a "); paste(te, A); QTest.keyClicks(te, " b")
caret(te, 2 + 5); QTest.keyClicks(te, "Q")
check("tipkanje USRED linka: link cijel, slovo iza njega",
      links(te) == [(A, A)] and te.toPlainText() == f"a {A}Q b", (te.toPlainText(), links(te)))
caret(te, 2 + 5); key(te, K.Key_Return)
check("Enter usred linka: link cijel, novi red iza njega",
      links(te) == [(A, A)] and te.toPlainText() == f"a {A}\nQ b", (repr(te.toPlainText()), links(te)))
caret(te, 2); QTest.keyClicks(te, "Z")
check("tipkanje na POČETKU linka: ispred njega, link cijel",
      links(te) == [(A, A)] and te.toPlainText().startswith(f"a Z{A}"), (te.toPlainText(), links(te)))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
