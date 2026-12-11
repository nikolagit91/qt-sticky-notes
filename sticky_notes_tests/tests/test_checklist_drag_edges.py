"""T9 (review 2026-12, prolaz 3, mjerenje): povlačenje ☐ redova mišem po kućici
— RUBOVI dokumenta.

Povlačenje nosi cijelo podstablo (`move_range`: `_remove_block_range` +
`_insert_blocks_at_gap`). Postojeći test zove `move_range` izravno i samo u
SREDINI dokumenta; rubovi (na kraj, na početak, zadnji red, raspon do zadnjeg
reda) nisu čuvani — 16 mutanata u tim funkcijama prošlo je cijeli suite.

Pravi ulaz: pritisak na kućicu, pomak miša (veći od praga), puštanje iznad/ispod
ciljnog reda — QMouseEvent-i na viewport, isto što radi stvarni miš.
Provjera: redoslijed, razine podstavki, broj redova (bez praznog reda), kursor na
premještenom redu, jedan Ctrl+Z vrati sve.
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
from PyQt6.QtCore import Qt, QPointF, QEvent
from PyQt6.QtGui import QTextCursor, QMouseEvent
from PyQt6.QtTest import QTest
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY, CHECK_HREF

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
note = app.create_new_note(""); app._global_save_timer.stop()
note.resize(320, 420); note.show()
te = note.text_edit; doc = te.document(); vp = te.viewport()
te.setFocus(); QApplication.processEvents()
E = CHECK_EMPTY
L, NO = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton


def rows():
    return [(doc.findBlockByNumber(i).text().replace(" ", " ")[2:], doc.findBlockByNumber(i).blockFormat().indent())
            for i in range(doc.blockCount())]


def setup(spec):
    te.setPlainText("\n".join(t for t, _ in spec))
    for bn in range(len(spec)):
        c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position()); te.setTextCursor(c)
        te.toggle_checklist()
    for bn, (_, lvl) in enumerate(spec):
        for _ in range(lvl):
            c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position()); te.setTextCursor(c)
            QTest.keyClick(te, Qt.Key.Key_Tab)
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
    QApplication.processEvents()


def box_point(bn):
    r = te.cursorRect(QTextCursor(doc.findBlockByNumber(bn)))
    p = QPointF(r.x() + 4, r.center().y())
    assert te.anchorAt(p.toPoint()) == CHECK_HREF, "set-up: točka je na kućici"
    return p


def send(kind, p, button, buttons):
    vp.setFocus()
    ev = QMouseEvent(kind, p, vp.mapToGlobal(p), button, buttons, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(vp, ev); QApplication.processEvents()


def drag(src_bn, y):
    p = box_point(src_bn)
    send(QEvent.Type.MouseButtonPress, p, L, L)
    for step in range(1, 6):
        send(QEvent.Type.MouseMove, QPointF(p.x(), p.y() + (y - p.y()) * step / 5), NO, L)
    send(QEvent.Type.MouseButtonRelease, QPointF(p.x(), y), L, NO)


def below_last():
    r = te.cursorRect(QTextCursor(doc.lastBlock()))
    return r.bottom() + 3


def above_first():
    return te.cursorRect(QTextCursor(doc.firstBlock())).top() + 1


START = [("P", 0), ("d1", 1), ("d2", 1), ("X", 0), ("Y", 0)]
setup(START)
before = rows()
drag(0, below_last())
check("podstablo s VRHA povučeno ispod zadnjeg reda: na kraju, razine iste",
      rows() == [("X", 0), ("Y", 0), ("P", 0), ("d1", 1), ("d2", 1)], rows())
check("…kursor na premještenom redu", te.textCursor().block().text().replace(" ", " ")[2:] in ("P", "d2"),
      te.textCursor().block().text())
QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); QApplication.processEvents()
check("…jedan Ctrl+Z vrati sve", rows() == before, rows())

setup(START)
drag(4, above_first())
check("ZADNJI red povučen na vrh", rows() == [("Y", 0), ("P", 0), ("d1", 1), ("d2", 1), ("X", 0)], rows())

setup([("X", 0), ("Y", 0), ("P", 0), ("d1", 1), ("d2", 1)])
drag(2, above_first())
check("podstablo koje ZAVRŠAVA zadnjim redom povučeno na vrh",
      rows() == [("P", 0), ("d1", 1), ("d2", 1), ("X", 0), ("Y", 0)], rows())

setup([("X", 0), ("P", 0), ("d1", 1), ("Y", 0)])
drag(1, below_last())
check("podstablo iz sredine na kraj (iza reda koji nije zadnji u podstablu)",
      rows() == [("X", 0), ("Y", 0), ("P", 0), ("d1", 1)], rows())

setup([("P", 0), ("d1", 1), ("d2", 1)])
before = rows()
drag(0, below_last())
check("podstablo = cijela bilješka: puštanje bilo gdje ne mijenja ništa", rows() == before, rows())

setup([("P", 0), ("d1", 1), ("d2", 1), ("X", 0)])
drag(3, te.cursorRect(QTextCursor(doc.findBlockByNumber(2))).top() + 1)
check("red bez uvlake pušten između podstavki: on i susjedi zadrže SVOJE razine",
      rows() == [("P", 0), ("d1", 1), ("X", 0), ("d2", 1)], rows())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
