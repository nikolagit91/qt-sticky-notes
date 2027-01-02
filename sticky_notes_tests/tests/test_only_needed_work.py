"""Work that must not be repeated, and memory given back (review 2026-12 T66).

None of this changes what a note looks like, so no other test notices when it
goes missing: the note only gets slower or larger.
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

import ctypes, gc, weakref
from PyQt6.QtGui import QPixmap, QPixmapCache, QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QFileDialog
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6): app.processEvents()
from sticky_notes import icons
def new(text="", w=440, h=320):
    n = app.create_new_note(); n.resize(w, h); n.show(); n.text_edit.setFocus(); pump()
    if text: n.text_edit.textCursor().insertText(text); pump()
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def code(te, first, last):
    """Lines first..last become a code block."""
    a, z = (te.document().findBlockByNumber(i) for i in (first, last))
    select(te, a.position(), z.position() + z.length() - 1); te.toggle_code_block(); pump()

# ── typing ───────────────────────────────────────────────────────────────────
# The spacing round code blocks is one pass over the whole note: 7 ms a letter
# became 45 in a note of 4000 lines when every letter ran it.
n, te = new("\n".join(f"line {i}" for i in range(30))); code(te, 10, 12)
c = te.textCursor(); c.clearSelection(); te.setTextCursor(c); pump()
passes, real = [], te._reflow_code_spacing
te._reflow_code_spacing = lambda *a, **k: (passes.append(1), real(*a, **k))[1]
for ch in "letters": QTest.keyClicks(te, ch); pump()
check("letters do not recompute the spacing round code", not passes, len(passes))
c = te.textCursor(); c.insertBlock(); pump()
check("…a new line does", passes)

# ── icons ────────────────────────────────────────────────────────────────────
a, b = (icons._make_lock_icon(icons._SVG_PIN, 18, "#123456") for _ in range(2))
check("the same icon is drawn once and shared", a is b)
path = icons.checkmark_png_path("#123456", 16)
with open(path, "wb") as f: f.write(b"mark")
icons.checkmark_png_path("#123456", 16)
check("the check mark file is written once", open(path, "rb").read() == b"mark")

# ── delays ───────────────────────────────────────────────────────────────────
t = app._settings_save_timer
check("the opacity slider writes settings once it rests, not on every step", t.isSingleShot() and t.interval() >= 100, t.interval())
t = n._maximize_timer          # _allow_maximize gives up after 25 ticks
check("a new window gets 10 s to be taken over by the window manager (K-273)", 25 * t.interval() >= 10000, t.interval())

# ── memory ───────────────────────────────────────────────────────────────────
class Loop: pass
o = Loop(); o.me = o; seen = weakref.ref(o)
px = QPixmap(8, 8); px.fill(); QPixmapCache.insert("sn_test", px)
calls, load = [], ctypes.cdll.LoadLibrary
class Libc:
    def malloc_trim(self, pad): calls.append(pad)
gc.disable(); del o
ctypes.cdll.LoadLibrary = lambda name: Libc()
try: app._trim_memory()
finally: ctypes.cdll.LoadLibrary = load; gc.enable()
check("_trim_memory frees objects that point at each other", seen() is None)
check("…empties Qt's picture cache", QPixmapCache.find("sn_test") is None)
check("…and hands the memory back to the system", calls == [0], calls)

trims = []
app._trim_memory = lambda: trims.append(1)
QFileDialog.getSaveFileName = QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
for name, run in (("Export Notes", lambda: app._write_export([], "x.json", None)),
                  ("Import Notes", lambda: app._import_notes(None)),
                  ("a note's Export", lambda: n._export_as("txt"))):
    trims.clear(); run()
    check(f"after the file dialog of {name} the memory goes back", len(trims) == 1, len(trims))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
