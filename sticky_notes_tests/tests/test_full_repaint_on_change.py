"""A note repaints WHOLE when it has to (review 2026-12 T65).

After a change of colour or opacity the frame and the header must follow, not
only the text; after a letter the whole text view, because code boxes and chips
are painted wider than the line Qt repaints. A test that grabs the note paints
it afresh and never sees what was left stale, so this one looks at what Qt was
asked to paint.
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

from PyQt6.QtCore import QEvent, QObject, QPoint
from PyQt6.QtGui import QRegion, QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6): app.processEvents()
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
class Painted(QObject):
    """The share of a widget (%) painted since the last look."""
    def __init__(self, w):
        super().__init__(); self.w, self.r = w, QRegion(); w.installEventFilter(self)
    def eventFilter(self, o, e):
        if e.type() == QEvent.Type.Paint: self.r = self.r.united(e.region())
        return False
    def share(self):
        pump(); r, self.r = self.r, QRegion()
        pts = [QPoint(x, y) for x in range(1, self.w.width(), 5) for y in range(1, self.w.height(), 5)]
        return round(100 * sum(r.contains(p) for p in pts) / len(pts))

n, te = new("text\ncode a\ncode b\ncode c\nmore"); code(te, 1, 3)
note, view = Painted(n), Painted(te.viewport())
def quiet(): pump(); note.share(); view.share()
def caret(line):
    b = te.document().findBlockByNumber(line); c = te.textCursor(); c.setPosition(b.position() + b.length() - 1); te.setTextCursor(c)
quiet()
check("nothing is painted while nothing changes", (note.share(), view.share()) == (0, 0))
n.color = "#2b2d31"; n._apply_color(); s = (note.share(), view.share())
check("a new colour: the whole note", s == (100, 100), s)
app._note_opacity = 60; n._apply_opacity(); s = (note.share(), view.share())
check("a new opacity: the whole note", s == (100, 100), s)
app._note_opacity = 100; n._apply_opacity()
for name, line in (("a plain line", 0), ("code", 2)):
    caret(line); quiet(); QTest.keyClicks(te, "W"); s = view.share()
    check(f"a letter typed in {name}: the whole text view", s == 100, s)

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
