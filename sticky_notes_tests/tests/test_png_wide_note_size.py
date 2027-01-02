"""The PNG of a wide, long note keeps to a sensible size (review 2026-12 O-154).

Only the image's height was limited: a note as wide as the screen with a lot of
text made an image of 170 million pixels and took 750 MB. The area is limited
too, by a lower scale. A note of ordinary width is as sharp as before.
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6):
        app.processEvents(); app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

from PyQt6.QtGui import QImageReader
from sticky_notes.export import render_note_png
n = app.create_new_note(); n.show(); te = n.text_edit; pump()
path = os.path.join(_SB, "note.png")
def image(w, lines):
    """(scale, pixels) of the image of a note w wide."""
    n.resize(w, 400); te.setPlainText("\n".join(f"line {i}" for i in range(lines))); pump()
    h = te.height() + te.verticalScrollBar().maximum()
    render_note_png(n, path)
    s = QImageReader(path).size()
    check(f"{w} wide, {lines} lines: the whole note is in the image",
          s.width() % te.width() == 0 and s.height() == h * (s.width() // te.width()), (s, te.width(), h))
    return s.width() // te.width(), s.width() * s.height(), h
scale, px, h = image(1900, 260)
check("setup: at full scale it would be too big", 1900 * h * 9 > 80_000_000 and h * 3 < 32000, h)
check("a wide, long note: at most 80 million pixels", px <= 80_000_000, px)
check("…at the largest scale that fits", scale == 2, scale)
scale, px, h = image(1900, 20)
check("a wide, short note keeps the full scale", scale == 3, (scale, h))
scale, px, h = image(440, 420)
check("a note of ordinary width keeps it up to the height limit", scale == 3 and h * 3 > 28000, (scale, h))
scale, px, h = image(440, 520)
check("…and a longer one stays under that limit", h * 3 > 32000 and scale == 2, (scale, h))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
