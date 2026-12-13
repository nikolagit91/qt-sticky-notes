"""Guard (review 2026-12 O-69, user: „A, kreni”): the "Saving failed" warning
is actually seen.

User report: the warning pops up while you type, takes the keyboard, and the
next Enter "clicks" OK — the box is gone before it was read. And it never comes
back while saving keeps failing (K-118 warns once), so nothing shows that the
notes are no longer reaching the disk.
Now: Enter / Space / letters do not close it — a click on OK (or Esc) does.
While saving still fails after it was closed, it comes back — but only when
≥ 5 minutes have passed AND something changed since it was closed (nothing new
at risk = no nagging). A successful save ends it.
Real condition: chmod 555 on the data folder, real typing; the clock is faked.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
atexit.register(lambda: (os.chmod(_DATA, 0o755), shutil.rmtree(_SB, ignore_errors=True)))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QShowEvent
from PyQt6.QtWidgets import QApplication, QMessageBox, QDialogButtonBox, QLabel
from PyQt6.QtTest import QTest
from PyQt6 import sip
import sticky_notes.app_storage as storage
from sticky_notes.app import StickyNotesApp

clock = [1000.0]
storage._clock = lambda: clock[0]

app = StickyNotesApp(sys.argv[:1])
note = next(iter(app.notes.values()))

def boxes():
    return [w for w in app._save_warnings if w.isVisible()]

def type_in_note(text):
    note.text_edit.setFocus()
    QTest.keyClicks(note.text_edit, text)
    QTest.qWait(1800)                       # note save timer + global save timer

def autosave():
    app._do_save()                          # what the 30 s autosave timer calls
    QTest.qWait(50)

QTest.qWait(300)
os.chmod(_DATA, 0o555)                      # nothing can be written now
type_in_note("PRVA")
check("upozorenje se pojavi kad spremanje ne uspije", len(boxes()) == 1)
box = boxes()[0] if boxes() else None

# --- 1: typing that lands in the box does not close it ---
if box is not None:
    alive = lambda: not sip.isdeleted(box) and box.isVisible()
    # On a real screen the WM's map delivers a SECOND (spontaneous) Show event,
    # and QDialogButtonBox makes OK the default again on it (measured on xcb,
    # p1/o69/probe_xcb_default.log) — offscreen has no such event. Emulate it,
    # then click the text (the user's flow: „kliknem na obavještenje pa Enter").
    QApplication.sendEvent(box.findChild(QDialogButtonBox), QShowEvent())
    lab = [l for l in box.findChildren(QLabel) if "could not be saved" in l.text()]
    if lab:
        QTest.mouseClick(lab[0], Qt.MouseButton.LeftButton)
    for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space,
                Qt.Key.Key_O, Qt.Key.Key_U, Qt.Key.Key_Y, Qt.Key.Key_A):
        if not alive():
            break
        QTest.keyClick(box.focusWidget() or box, key)
        QTest.qWait(20)
    check("Enter / Space / slova NE zatvaraju upozorenje", alive())
    if alive():
        ok = box.button(QMessageBox.StandardButton.Ok)
        QTest.mouseClick(ok, Qt.MouseButton.LeftButton)
        QTest.qWait(50)
    check("klik na OK zatvara upozorenje", not boxes())

# Esc is the keyboard way out (no mouse needed)
type_in_note("ESC")
clock[0] += 400
autosave()
if boxes():
    QTest.keyClick(boxes()[0].focusWidget() or boxes()[0], Qt.Key.Key_Escape)
    QTest.qWait(50)
    check("Esc zatvara upozorenje", not boxes())
else:
    check("Esc zatvara upozorenje (podsjetnik se nije ni pojavio)", False)

# --- 2: the reminder ---
clock[0] += 600                             # 10 min, nothing changed since closing
autosave()
check("bez promjene nakon zatvaranja: nema podsjetnika ni nakon 10 min", not boxes())

type_in_note("DRUGA")                       # a change that is not saved either
check("promjena kad je >5 min od zatvaranja: podsjetnik odmah", len(boxes()) == 1)
for w in boxes():
    w.close()
QTest.qWait(50)

type_in_note("TRECA")                       # changed, but only just closed
clock[0] += 120
autosave()
check("promjena, ali <5 min od zatvaranja: nema podsjetnika", not boxes())
clock[0] += 200                             # now 5 min 20 s since closing
autosave()
check("promjena + ≥5 min od zatvaranja: podsjetnik se vrati", len(boxes()) == 1)
check("uvijek samo jedno upozorenje odjednom", len(app._save_warnings) == 1)
clock[0] += 600
autosave()
check("dok je otvoreno, ne dolazi drugo", len(app._save_warnings) == 1)
for w in boxes():
    w.close()
QTest.qWait(50)

clock[0] += 900                             # 15 min, nothing new since this close
autosave()
check("ista nespremljena promjena ne izaziva podsjetnik dvaput", not boxes())

# --- 3: a successful save ends it; a new failure warns at once again ---
os.chmod(_DATA, 0o755)
type_in_note("x")
check("uspješno spremanje: nema upozorenja", not boxes() and not app._failed_writes)
os.chmod(_DATA, 0o555)
type_in_note("y")
check("novi kvar nakon uspjeha: upozorenje odmah (K-118)", len(boxes()) == 1)
os.chmod(_DATA, 0o755)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
