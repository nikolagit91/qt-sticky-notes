"""The Copy button shows over code and nowhere else (review 2026-12 T61).

Not over a plain line, not in the empty space under the last code line (Qt
reports that line for it), not in a locked note; it goes when the pointer
leaves the code.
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

from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QTextCursor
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
def over(te, line=None):
    """Pointer over `line` (None: the empty space at the bottom) -> is the button there?"""
    p = (QPoint(40, te.viewport().height() - 4) if line is None
         else te.cursorRect(QTextCursor(te.document().findBlockByNumber(line))).center())
    te._update_copy_btn(p)
    return te._copy_btn is not None and te._copy_btn.isVisible()

n, te = new("plain 0\nplain 1\ncode 2\ncode 3\ncode 4"); code(te, 2, 4)
check("nothing over a plain line", not over(te, 0))
check("over code it shows", over(te, 3) and te._copy_region == (2, 4), te._copy_region)
check("back on a plain line it goes", not over(te, 1) and te._copy_region is None, te._copy_region)
over(te, 3)
check("it goes in the empty space under the code", not over(te))
over(te, 3); te.setReadOnly(True)
check("a locked note: not over code", not over(te, 3))
check("…nor over a plain line", not over(te, 0))

n, te = new("\n".join([f"plain {i}" for i in range(40)] + [f"code {i}" for i in range(5)])); code(te, 40, 44)
te.verticalScrollBar().setValue(te.verticalScrollBar().maximum()); pump()
check("a scrolled note: over code it shows", te.verticalScrollBar().value() > 0 and over(te, 42))
check("…over a plain line it does not", not over(te, 38))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
