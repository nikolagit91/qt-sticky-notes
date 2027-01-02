"""The chip of inline code stands on its letters (review 2026-12 T64):
  - in a note scrolled sideways (a table wider than the note), in a cell and in a plain line;
  - when its last character has a font of its own;
  - and on the note colours that need the strongest tint allowed.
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

from PyQt6.QtGui import QColor, QFontMetricsF, QTextCharFormat, QTextCursor, QTextTableFormat
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6): app.processEvents()
from sticky_notes.widgets import CODE_INLINE_PAD_X
from sticky_notes.theme import note_ink, _rel_luminance
def new(text="", w=440, h=320):
    n = app.create_new_note(); n.resize(w, h); n.show(); n.text_edit.setFocus(); pump()
    if text: n.text_edit.textCursor().insertText(text); pump()
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def chip(te, a, b):
    select(te, a, b); te.toggle_inline_code(); pump()
def caret(te, pos): return te._caret_rect(pos).x()

# ── scrolled sideways ────────────────────────────────────────────────────────
n, te = new("plain code line")
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End)
f = QTextTableFormat(); f.setWidth(1500); t = c.insertTable(1, 2, f)
t.cellAt(0, 1).firstCursorPosition().insertText("far right"); pump()
chip(te, 6, 10)
cell = t.cellAt(0, 1).firstCursorPosition().position()
chip(te, cell, cell + 3)
bar = te.horizontalScrollBar()
for v in (0, 120, bar.maximum()):
    bar.setValue(v); pump(); rects = te._inline_run_rects()
    for name, r, a, b in (("a plain line", rects[0], 6, 10), ("a cell", rects[1], cell, cell + 3)):
        check(f"scrolled {v} px, {name}: the chip stands on its letters",
              abs(r.left() - caret(te, a)) < 6 and abs(r.right() - caret(te, b)) < 6, (r, caret(te, a), caret(te, b)))
check("the note does scroll sideways", bar.maximum() > 300, bar.maximum())

# ── the last character in a font of its own ──────────────────────────────────
n, te = new("aa fW. bb"); chip(te, 3, 6)
c = QTextCursor(te.document()); c.setPosition(5); c.setPosition(6, QTextCursor.MoveMode.KeepAnchor)
f = QTextCharFormat(); f.setFontItalic(True); f.setFontWeight(900); f.setFontPointSize(48); c.mergeCharFormat(f); pump()
bearing = QFontMetricsF(c.charFormat().font()).rightBearing(".")
r = te._inline_run_rects()
check("one chip over both fonts", len(r) == 1, r)
want = caret(te, 6) - bearing + CODE_INLINE_PAD_X
check("…its padding is measured from the big last character", abs(bearing) > 2 and abs(r[0].right() - want) <= 1, (r[0].right(), want, bearing))

# ── colours at the limit of the tint ─────────────────────────────────────────
def over(c, box):
    a = c.alpha() / 255
    return QColor(*(round(x * a + y * (1 - a)) for x, y in zip((c.red(), c.green(), c.blue()), (box.red(), box.green(), box.blue()))))
def contrast(a, b):
    a, b = _rel_luminance(a), _rel_luminance(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)
strongest = 0
for rgb in ((0, 30, 45), (60, 30, 15), (60, 30, 60), (60, 45, 75), (75, 0, 150), (90, 0, 60)):
    ink = note_ink(QColor(*rgb), auto=True); on = over(ink.code_inline_bg, ink.code_bg); strongest = max(strongest, ink.code_inline_bg.alpha())
    check(f"note {rgb}: the chip is visible on the box", contrast(on, ink.code_bg) >= 1.65, contrast(on, ink.code_bg))
    check(f"note {rgb}: the code on it is readable", contrast(ink.code_fg, on) >= 4.5, contrast(ink.code_fg, on))
check("these colours do need the strongest tint", strongest >= 127, strongest)

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
