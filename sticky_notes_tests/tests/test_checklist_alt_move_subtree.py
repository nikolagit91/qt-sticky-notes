"""O-57 (review 2026-12, prolaz 3; korisnik 2026-12-07: „logično je da se i
podstavke prebacuju”, opcija A): Alt+↑/↓ na ☐ stavci nosi njezine podstavke.

Prije je Alt+↑/↓ premještao SAMO red (podstavka se podigla za razinu), a
povlačenje mišem nosilo cijelo podstablo — nedosljedno s K-54 („stavka nosi
podstavke”). Sad: stavka s podstavkama zamijeni mjesto sa SUSJEDNOM stavkom iste
razine (i njezinim podstavkama). Na prvoj/zadnjoj podstavci unutar roditelja ne
radi ništa (van iz roditelja: Shift+Tab) — ne ubacuje se u tuđe podstablo.
Stavka na vrhu (razina 0) i dalje prelazi preko običnog reda. Jedan Ctrl+Z,
kursor ide sa stavkom.

Pravi ulazi: gumb checkliste, Tab, kvačica, prave tipke Alt+↑/↓ i Ctrl+Z (QTest).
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
from sticky_notes.widgets import CHECK_DONE

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
note = app.create_new_note(""); app._global_save_timer.stop()
te = note.text_edit; doc = te.document()
note.show(); te.setFocus(); QApplication.processEvents()
K, M = Qt.Key, Qt.KeyboardModifier


def setup(spec, done=()):
    """spec: [(tekst, razina)]; razina None = običan red. done: tekstovi za ☑."""
    te.setPlainText("\n".join(t for t, _ in spec))
    for bn, (_, lvl) in enumerate(spec):
        if lvl is not None:
            c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position()); te.setTextCursor(c)
            te.toggle_checklist()
    for bn, (_, lvl) in enumerate(spec):
        for _ in range(lvl or 0):
            c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position()); te.setTextCursor(c)
            QTest.keyClick(te, K.Key_Tab)
    for bn, (t, _) in enumerate(spec):
        if t in done:
            te.toggle_checkbox(doc.findBlockByNumber(bn).position())
    QApplication.processEvents()


def rows():
    out = []
    for i in range(doc.blockCount()):
        b = doc.findBlockByNumber(i); t = b.text().replace(" ", " ")
        chk = te._is_check_line(t)
        out.append((t[2:] if chk else t, b.blockFormat().indent() if chk else None))
    return out


def on(text):
    for i in range(doc.blockCount()):
        t = doc.findBlockByNumber(i).text().replace(" ", " ")
        if t.endswith(" " + text) or t == text:
            c = te.textCursor(); c.setPosition(doc.findBlockByNumber(i).position() + len(t)); te.setTextCursor(c)
            return
    raise AssertionError(text)


def alt(k):
    QTest.keyClick(te, k, M.AltModifier); QApplication.processEvents()


def caret_row():
    t = te.textCursor().block().text().replace(" ", " ")
    return t[2:] if te._is_check_line(t) else t


START = [("p", 0), ("p1", 1), ("p2", 1), ("q", 0), ("q1", 1)]
setup(START)
on("p"); alt(K.Key_Down)
check("Alt+↓ na p: p s podstavkama ide ispod q (i njegove podstavke)",
      rows() == [("q", 0), ("q1", 1), ("p", 0), ("p1", 1), ("p2", 1)], rows())
check("…kursor na p", caret_row() == "p", caret_row())
QTest.keyClick(te, K.Key_Z, M.ControlModifier); QApplication.processEvents()
check("…jedan Ctrl+Z vrati sve", rows() == START, rows())

setup(START)
on("q"); alt(K.Key_Up)
check("Alt+↑ na q: q s podstavkom iznad p (s njegovim podstavkama)",
      rows() == [("q", 0), ("q1", 1), ("p", 0), ("p1", 1), ("p2", 1)], rows())

setup([("p", 0), ("a", 1), ("a1", 2), ("b", 1), ("c", 1)])
on("a"); alt(K.Key_Down)
check("podstavka a (s a1) zamijeni mjesto sa sestrom b",
      rows() == [("p", 0), ("b", 1), ("a", 1), ("a1", 2), ("c", 1)], rows())
before, steps = rows(), doc.availableUndoSteps()
on("b"); alt(K.Key_Up)
check("prva podstavka unutar roditelja: Alt+↑ ne radi ništa (ne izlazi iz roditelja)",
      rows() == before and doc.availableUndoSteps() == steps, rows())
on("c"); alt(K.Key_Down)
check("zadnja podstavka unutar roditelja: Alt+↓ ne radi ništa", rows() == before, rows())

setup([("p", 0), ("a", 1), ("b", 1), ("q", 0)])
before = rows()
on("b"); alt(K.Key_Down)
check("zadnja podstavka ispred sljedeće stavke na vrhu: Alt+↓ ne ulazi u q", rows() == before, rows())

setup([("p", 0), ("p1", 1), ("tekst", None), ("q", 0)])
on("p"); alt(K.Key_Down)
check("stavka na vrhu prelazi preko običnog reda, s podstavkom",
      rows() == [("tekst", None), ("p", 0), ("p1", 1), ("q", 0)], rows())
on("q"); alt(K.Key_Up)
check("Alt+↑ na q preskoči podstavku p1 i stane iznad cijelog p",
      rows() == [("tekst", None), ("q", 0), ("p", 0), ("p1", 1)], rows())

setup([("p", 0), ("p1", 1), ("q", 0)], done=("p",))
on("p"); alt(K.Key_Down)
check("☑ roditelj s ☑ podstavkom: ide zajedno, kvačice ostaju",
      rows() == [("q", 0), ("p", 0), ("p1", 1)]
      and doc.findBlockByNumber(1).text()[:1] == CHECK_DONE and doc.findBlockByNumber(2).text()[:1] == CHECK_DONE,
      [doc.findBlockByNumber(i).text() for i in range(3)])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
