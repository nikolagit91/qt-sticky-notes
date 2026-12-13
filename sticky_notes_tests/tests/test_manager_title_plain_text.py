"""K-170 (review 2026-12, prolaz 2): the Notes Manager shows a note's name as
PLAIN text. Its ElidingLabel was a QLabel in AutoText, so a name that merely
looks like HTML was drawn as HTML: "<div class=...>" / "<!DOCTYPE html>" gave an
EMPTY row, "<b>x</b>" drew bold x, and even plain "a < b i c > d" became "a d".
Notes are typed with real keys; each Manager row is compared pixel-for-pixel
with the same text drawn by a plain-text label."""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k170_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QApplication, QLabel
from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
from sticky_notes.manager import ElidingLabel
app = StickyNotesApp(sys.argv[:1])   # single app instance (avoids teardown segfault)

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def settle():
    for _ in range(5):
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
NAMES = ['<div class="kartica">', "<!DOCTYPE html>", "<b>Kupovina</b> danas", "a < b i c > d", "Obicna"]
for t in NAMES:
    n = app.create_new_note(); n.text_edit.setFocus(); QTest.keyClicks(n.text_edit, t)
settle()
app.show_manager(); settle()
m = app._manager
m.resize(760, 640); settle()

def plain_twin(lbl):
    ref = QLabel()
    ref.setTextFormat(Qt.TextFormat.PlainText)
    ref.setStyleSheet(lbl.styleSheet()); ref.setFont(lbl.font())
    ref.setText(lbl.text()); ref.resize(lbl.size())
    return ref

def ink_pixels(img):
    """Pixels that differ from the label's own background (top-left corner)."""
    bg = img.pixel(0, 0); n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            if img.pixel(x, y) != bg:
                n += 1
    return n

rows = {lbl._full: lbl for lbl in (r.findChild(ElidingLabel) for r, _ in m._active_rows)}
for name in NAMES:
    lbl = rows.get(name)
    check(f"row exists for {name!r}", lbl is not None)
    if lbl is None:
        continue
    got = lbl.grab().toImage()
    want = plain_twin(lbl).grab().toImage()
    check(f"{name!r}: something is drawn", ink_pixels(got) > 0)
    check(f"{name!r}: drawn exactly as plain text", got == want)

print()
print(f"{len(fails)} FAIL" if fails else "ALL PASS")
os._exit(1 if fails else 0)
