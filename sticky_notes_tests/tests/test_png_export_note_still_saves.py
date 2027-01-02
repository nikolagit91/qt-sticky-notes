"""A note goes on saving after it was exported to PNG (review 2026-12 T60).

The export mutes the text's signals while it moves a temporary cursor. Left
muted, whatever is typed after the export never starts a save.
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

from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6): app.processEvents()
from sticky_notes.export import render_note_png
def new(text="", w=440, h=320):
    n = app.create_new_note(); n.resize(w, h); n.show(); n.text_edit.setFocus(); pump()
    if text: n.text_edit.textCursor().insertText(text); pump()
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()

n, te = new("first\nsecond")
path = os.path.join(_SB, "note.png")
render_note_png(n, path)
check("the image is there", os.path.getsize(path) > 0)
check("the text's signals are back on", not te.signalsBlocked())
n._save_timer.stop()
QTest.keyClicks(te, "x"); pump()
check("typing after the export starts a save", n._save_timer.isActive())

# A failed export must not leave it muted either.
try:
    render_note_png(n, os.path.join(_SB, "no such folder", "note.png"))
    check("a path that cannot be written raises", False)
except IOError:
    pass
check("…also after an export that failed", not te.signalsBlocked())

te.blockSignals(True); render_note_png(n, path)
check("signals muted by someone else stay muted", te.signalsBlocked())

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
