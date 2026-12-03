"""Tab in a checklist goes at most ONE level deeper than the checklist row
above it — none without one (review 2026-11 K-49, user 2026-11-26 "popravi").

Measured before: _change_indent knew no parent. Tab on the note's first
checklist row (a plain line above) made a sub-item of nothing — and the next
unrelated Backspace anywhere quietly moved it back (orphan promotion, joined
to that Backspace since K-24). Tab x3 on a second item: level 3 under a
parent on 0. A Tab/Shift+Tab that can't move left an empty Ctrl+Z (K-7).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_tablim_")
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
from sticky_notes.widgets import CHECK_EMPTY

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
DISC = QTextListFormat.Style.ListDisc


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def key(te, k, mod=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(te, k, mod); QApplication.processEvents()



def levels(te):
    out, b = [], te.document().begin()
    while b.isValid():
        out.append((b.text().replace("\u00a0", " "), b.blockFormat().indent()))
        b = b.next()
    return out


def items(n, te, *texts):
    n._toggle_checklist(); QTest.keyClicks(te, texts[0])
    for t in texts[1:]:
        key(te, K.Key_Return); QTest.keyClicks(te, t)
    QApplication.processEvents()


def steps(te):
    return te.document().availableUndoSteps()


print("1: Tab on a first checklist row (plain line above) does nothing")
n, te = fresh()
QTest.keyClicks(te, "x"); key(te, K.Key_Return); items(n, te, "a")
s0 = steps(te); key(te, K.Key_Tab)
check("1: a stays on level 0", levels(te)[1][1] == 0, levels(te))
check("1: no Tab character typed", levels(te)[1][0] == CHECK_EMPTY + " a", levels(te))
check("1: no empty Ctrl+Z step", steps(te) == s0, steps(te) - s0)

print("2: Tab on the note's very first row does nothing")
n, te = fresh(); items(n, te, "a")
key(te, K.Key_Tab)
check("2: level 0", levels(te)[0][1] == 0, levels(te))

print("3: Tab x3 on the second item → one level under the first")
n, te = fresh(); items(n, te, "a", "b")
for _ in range(3): key(te, K.Key_Tab)
check("3: b on level 1", [l for _, l in levels(te)] == [0, 1], levels(te))

print("4: a deeper chain still builds level by level")
n, te = fresh(); items(n, te, "a", "b")
key(te, K.Key_Tab); key(te, K.Key_Return); QTest.keyClicks(te, "c")
key(te, K.Key_Tab); key(te, K.Key_Tab)
check("4: a 0, b 1, c 2", [l for _, l in levels(te)] == [0, 1, 2], levels(te))

print("5: Shift+Tab on level 0 leaves no empty Ctrl+Z step")
n, te = fresh(); items(n, te, "a")
s0 = steps(te); key(te, K.Key_Backtab)
check("5: no step", steps(te) == s0, steps(te) - s0)

print("6: Shift+Tab still outdents")
n, te = fresh(); items(n, te, "a", "b"); key(te, K.Key_Tab); key(te, K.Key_Backtab)
check("6: b back on 0", [l for _, l in levels(te)] == [0, 0], levels(te))

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
