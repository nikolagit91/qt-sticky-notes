"""T14 (review 2026-12, prolaz 3, mjerenje): Tab na točkicama — granica od 6 razina.

Tab uvlači stavku (s podstavkama) za jednu razinu, najviše do 6. Mjerenje: 9 od 48
mutanata u `_handle_bullet_tab` prošlo je suite — granica 6 (i ona za podstablo)
nije bila čuvana. Tab koji ne može proći ne smije ništa upisati (bez praznog
Ctrl+Z, K-7). Shift+Tab na stavci s podstavkom nosi podstavku.

Pravi ulazi: gumb točkice (`_fmt_bullet`), prave tipke Tab / Shift+Tab (QTest).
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
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier


def fresh(names):
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); te = n.text_edit; te.setFocus(); QApplication.processEvents()
    te.setPlainText("\n".join(names))
    c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
    n._fmt_bullet(QTextListFormat.Style.ListDisc); QApplication.processEvents()
    return n, te


def levels(te):
    d = te.document()
    return [d.findBlockByNumber(i).textList().format().indent() if d.findBlockByNumber(i).textList() else 0
            for i in range(d.blockCount())]


def tab(te, bn, times=1, shift=False):
    for _ in range(times):
        c = te.textCursor(); c.setPosition(te.document().findBlockByNumber(bn).position() + 1); te.setTextCursor(c)
        QTest.keyClick(te, K.Key_Backtab if shift else K.Key_Tab, M.ShiftModifier if shift else M.NoModifier)
        QApplication.processEvents()


# stepenice 1..6, pa sedma stavka
n, te = fresh([f"r{i}" for i in range(7)])
for i in range(1, 7):
    tab(te, i, times=min(i, 5))
check("set-up: razine 1–6", levels(te) == [1, 2, 3, 4, 5, 6, 6], levels(te))
steps = te.document().availableUndoSteps()
tab(te, 6)
check("Tab na stavci na 6. razini: ostane na 6", levels(te)[6] == 6, levels(te))
check("…i ne upiše ništa (bez praznog Ctrl+Z)", te.document().availableUndoSteps() == steps,
      (steps, te.document().availableUndoSteps()))

# stavka na 5 s podstavkom na 6: Tab bi podstavku gurnuo na 7 → cijeli odbijen
n, te = fresh([f"r{i}" for i in range(6)])
for i in range(1, 5):
    tab(te, i, times=i)
tab(te, 5, times=4); tab(te, 5)      # r4 na 5? r5 kao dijete
lv = levels(te)
if lv[4] == 5 and lv[5] == 6:
    steps = te.document().availableUndoSteps()
    tab(te, 4)
    check("Tab na stavci (5) s podstavkom (6): odbijen jer bi podstavka bila 7", levels(te) == lv, levels(te))
    check("…bez praznog Ctrl+Z", te.document().availableUndoSteps() == steps)
else:
    check("set-up: stavka na 5 s podstavkom na 6", False, lv)

# Tab na stavci na 5 BEZ podstavke prolazi do 6
n, te = fresh([f"r{i}" for i in range(6)])
for i in range(1, 6):
    tab(te, i, times=min(i, 4))
lv = levels(te)
tab(te, 5)
check("Tab na stavci 5 → 6 prolazi", levels(te)[5] == lv[5] + 1 == 6, (lv, levels(te)))

# Tab nosi SVE podstavke (ne samo prvu)
n, te = fresh(["a", "b", "c", "d", "e"])
tab(te, 2); tab(te, 3)
check("set-up: a 1, b 1, c 2, d 2, e 1", levels(te) == [1, 1, 2, 2, 1], levels(te))
tab(te, 1)
check("Tab na b nosi obje podstavke: b 2, c 3, d 3, e ostane 1", levels(te) == [1, 2, 3, 3, 1], levels(te))

# Shift+Tab nosi podstavku; na vrhu ne radi ništa
n, te = fresh(["a", "b", "c"])
tab(te, 1); tab(te, 2, times=2)
check("set-up: a 1, b 2, c 3", levels(te) == [1, 2, 3], levels(te))
tab(te, 1, shift=True)
check("Shift+Tab na b (s podstavkom c): b 1, c 2", levels(te) == [1, 1, 2], levels(te))
steps = te.document().availableUndoSteps()
tab(te, 0, shift=True)
check("Shift+Tab na stavci na vrhu: ništa, bez Ctrl+Z", levels(te) == [1, 1, 2]
      and te.document().availableUndoSteps() == steps, levels(te))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
