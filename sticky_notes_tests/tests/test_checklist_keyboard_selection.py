"""A KEYBOARD selection never ends inside a checklist row's "☐ " — like the
caret (test_checklist_caret_text_start.py) and like a bullet marker, which
no key can select. Review 2026-11 re-comb K-27 (2026-11-23): Shift+Left from
the text start selected the space, and typing over it gave "☐Zkruh".
Shift+Left / Ctrl+Shift+Left at the text start go to the line above (as
Left does); a selection end that lands on the box (Shift+Up/Down/Right) goes
to the text start. Mouse selections stay free: a whole row can still be
selected and copied with its box.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_kbsel_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY, CHECK_DONE

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key; M = Qt.KeyboardModifier
E = CHECK_EMPTY + " "


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def key(te, k, m=M.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents(); QApplication.processEvents()


def place(te, bn, col):
    b = te.document().findBlockByNumber(bn)
    c = QTextCursor(b); c.setPosition(b.position() + col); te.setTextCursor(c)


def rows(te):
    out = []; b = te.document().begin()
    while b.isValid():
        out.append((b.text().replace("\u00a0", " "), QTextCursor(b).blockFormat().indent())); b = b.next()
    return out


def caret(te):
    c = te.textCursor(); return (c.blockNumber(), c.positionInBlock())


def items(te, *texts):
    """'naslov', then checklist items."""
    QTest.keyClicks(te, "naslov"); key(te, K.Key_Return)
    for i, t in enumerate(texts):
        if i == 0:
            QTest.keyClicks(te, t); te.toggle_checklist()
        else:
            key(te, K.Key_Return); QTest.keyClicks(te, t)
    QApplication.processEvents()


def undo_check(label, te, h0, c0):
    key(te, K.Key_Z, M.ControlModifier)
    check(f"{label}: one Ctrl+Z restores the note", te.toHtml() == h0)
    check(f"{label}: Ctrl+Z puts the caret back", caret(te) == c0, f"{c0} → {caret(te)}")



def sel(te):
    c = te.textCursor(); return (c.anchor(), c.position())


def pos(te, bn, col):
    return te.document().findBlockByNumber(bn).position() + col


S, CS = M.ShiftModifier, M.ShiftModifier | M.ControlModifier

# ── Shift+Left at the text start → the end of the line above ────────────────
n, te = fresh(); items(te, "kruh"); place(te, 1, 2)
key(te, K.Key_Left, S)
check("Shift+Left at the text start: selection ends at the end of the line above",
      sel(te) == (pos(te, 1, 2), pos(te, 0, 6)), sel(te))
QTest.keyClicks(te, "Z")
check("…typing over it joins the lines, no stray box", rows(te) == [("naslovZkruh", 0)], rows(te))

n, te = fresh(); items(te, "kruh"); place(te, 1, 2)
key(te, K.Key_Right, S); key(te, K.Key_Left, S); key(te, K.Key_Left, S)
check("Shift+Right then Shift+Left ×2: back past the text start to the line above",
      sel(te) == (pos(te, 1, 2), pos(te, 0, 6)), sel(te))

n, te = fresh(); items(te, "kruh"); place(te, 1, 4)
key(te, K.Key_Left, CS)
check("Ctrl+Shift+Left inside the first word: to the text start", sel(te) == (pos(te, 1, 4), pos(te, 1, 2)), sel(te))
key(te, K.Key_Left, CS)
check("Ctrl+Shift+Left again: to the end of the line above", sel(te) == (pos(te, 1, 4), pos(te, 0, 6)), sel(te))

n, te = fresh(); QTest.keyClicks(te, "kruh"); te.toggle_checklist(); place(te, 0, 2)
key(te, K.Key_Left, S)
check("Shift+Left on the note's first line: nothing selected", not te.textCursor().hasSelection())
check("…and the row is intact", rows(te) == [(E + "kruh", 0)], rows(te))

# ── a selection end landing on the box goes to the text start ───────────────
n, te = fresh(); items(te, "kruh"); key(te, K.Key_Return); key(te, K.Key_Return)
QTest.keyClicks(te, "ispod"); place(te, 2, 0)
key(te, K.Key_Up, S)
a, p = sel(te); start = pos(te, 1, 2)
check("Shift+Up onto a checklist row: the selection end is not on the box", p >= start, (a, p, start))
QTest.keyClicks(te, "Z")
check("…typing over it keeps the box", rows(te)[1][0].startswith(E), rows(te))

n, te = fresh(); items(te, "kruh"); place(te, 0, 0)
key(te, K.Key_Down, S)
a, p = sel(te)
check("Shift+Down onto a checklist row: the selection end is not on the box", p == pos(te, 1, 2) or p > pos(te, 1, 2), (a, p))

n, te = fresh(); items(te, "kruh"); place(te, 0, 6)
key(te, K.Key_Right, S)
check("Shift+Right from the line above: past the line break AND the box",
      sel(te) == (pos(te, 0, 6), pos(te, 1, 2)), sel(te))

# ── unchanged ───────────────────────────────────────────────────────────────
n, te = fresh(); items(te, "kruh")
c = QTextCursor(te.document()); c.setPosition(pos(te, 1, 0)); c.setPosition(pos(te, 1, 6), QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); QApplication.processEvents()
check("a mouse-style whole-row selection keeps the box", sel(te) == (pos(te, 1, 0), pos(te, 1, 6)), sel(te))
# Pressing Shift alone moves nothing, so it doesn't clamp either: a mouse
# selection ending at a row's start grew over the box on the Shift of
# Shift+Delete / a capital letter (2026-11-25; X11 delivers the bare Shift too).
n, te = fresh(); items(te, "kruh")
c = QTextCursor(te.document()); c.setPosition(pos(te, 0, 0)); c.setPosition(pos(te, 1, 0), QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); QApplication.processEvents()
QTest.keyPress(te, K.Key_Shift, S); QTest.keyRelease(te, K.Key_Shift, S); QApplication.processEvents()
check("a bare Shift press leaves a mouse selection ending at a row's start",
      sel(te) == (pos(te, 0, 0), pos(te, 1, 0)), sel(te))
n, te = fresh(); items(te, "kruh"); place(te, 1, 2)
key(te, K.Key_Left)
check("plain Left at the text start: still the end of the line above", te.textCursor().position() == pos(te, 0, 6))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
