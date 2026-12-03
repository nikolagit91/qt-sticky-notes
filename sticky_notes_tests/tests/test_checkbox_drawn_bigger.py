"""The checklist box is DRAWN a bit bigger than its line's text, and it follows
that text's size and font, like a bullet marker follows its item (user
requests 2026-11-23). Measured: the ☐ glyph has always been the height of a
capital letter (13×12 px next to a 12 px "H", unchanged since August).
1.25× read as too big on GNOME → 1.15×.
Then (user, 2026-11-23): "the text sits in the box's lower part" — the glyph
stands ON the baseline and its top is 2 px above the capitals (measured on
xcb). It is drawn LOWER by CHECK_BOX_BASELINE_SHIFT (% of its height; option
C, −12 %: top level with the capitals); the row keeps its height.

Display (_InkHighlighter): drawn from the item's TEXT — so resizing or
re-fonting the text (without selecting the box) carries the box along; the
stored format, the HTML and the undo stack are untouched by drawing. An EMPTY
item has no text yet: a size/font picked there is written into its box (as an
empty bullet's marker is, K-14), and ☑ on an empty line takes the size/font
already picked for typing.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_boxbig_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + detail if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtGui import QTextCursor, QFontMetricsF, QFont
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY

SCALE = 1.15
SERIF = "DejaVu Serif"
app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()


def theme(name):
    app._theme = name
    app._apply_theme_live(name)
    QApplication.processEvents()


def fresh():
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def box_width(te, bn=0):
    line = te.document().findBlockByNumber(bn).layout().lineAt(0)
    x0, x1 = line.cursorToX(0), line.cursorToX(1)
    x0 = x0[0] if isinstance(x0, tuple) else x0
    x1 = x1[0] if isinstance(x1, tuple) else x1
    return x1 - x0


def ratio(te, pt, family=None, bn=0):
    """Drawn box width ÷ the box's width at `pt` (in the text's family)."""
    b = te.document().findBlockByNumber(bn)
    at = b.position() + (2 if b.length() > 3 else 0)        # the text, else the box
    c = QTextCursor(b); c.setPosition(at); c.setPosition(at + 1, QTextCursor.MoveMode.KeepAnchor)
    f = QFont(c.charFormat().font())
    if family: f.setFamilies([family])
    f.setPointSizeF(pt)
    return box_width(te, bn) / QFontMetricsF(f).horizontalAdvance(CHECK_EMPTY)


def drawn_family(te, bn=0):
    for r in te.document().findBlockByNumber(bn).layout().formats():
        if r.start == 0:
            return r.format.fontFamilies()
    return None


def select_text(te, bn=0):
    """The item's text only — NOT the box (what a user drags over)."""
    b = te.document().findBlockByNumber(bn)
    c = QTextCursor(b); c.setPosition(b.position() + 2)
    c.setPosition(b.position() + b.length() - 1, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)


def near(r):
    return abs(r - SCALE) < 0.07


DEF = None
theme("light")
n, te = fresh()
DEF = te.document().defaultFont().pointSizeF()
QTest.keyClicks(te, "stavka"); te.toggle_checklist(); QApplication.processEvents()
r = ratio(te, DEF)
check(f"light note: the box is drawn {SCALE}× its text size", near(r), f"ratio {r:.2f}")
te.document().clearUndoRedoStacks()
html = te.toHtml()
theme("dark")
r = ratio(te, DEF)
check(f"dark note: the box is still drawn {SCALE}×", near(r), f"ratio {r:.2f}")
fr = [f for f in te.document().begin().layout().formats() if f.start == 0]
check("dark note: the box is drawn in the dark ink as well",
      bool(fr) and fr[0].format.foreground().style().value != 0)
theme("light")
check("display only: the document is unchanged (no undo step, same HTML)",
      te.toHtml() == html and not te.document().isUndoAvailable())

# resizing ONLY the text carries the box along
select_text(te); n._apply_font_size(24); QApplication.processEvents()
r = ratio(te, 24)
check("text resized to 24 (box not selected): the box follows", near(r), f"ratio {r:.2f}")
select_text(te); n._apply_font_family(SERIF); QApplication.processEvents()
check("text re-fonted (box not selected): the box is drawn in that font",
      drawn_family(te) == [SERIF], str(drawn_family(te)))
n.hide()

# empty item: ☑ first, then pick a size / a font → the box follows at once
n, te = fresh()
te.toggle_checklist(); n._apply_font_size(20); QApplication.processEvents()
r = ratio(te, 20)
check("empty item, size 20 picked: the box follows at once", near(r), f"ratio {r:.2f}")
QTest.keyClicks(te, "abc"); QApplication.processEvents()
r = ratio(te, 20)
check("...and the text typed then is 20 with the box still matching", near(r), f"ratio {r:.2f}")
n.hide()

n, te = fresh()
te.toggle_checklist(); n._apply_font_family(SERIF); QApplication.processEvents()
check("empty item, font picked: the box is drawn in that font", drawn_family(te) == [SERIF],
      str(drawn_family(te)))
n.hide()

# size picked FIRST on an empty line, then ☑
n, te = fresh()
n._apply_font_size(20); te.toggle_checklist(); QApplication.processEvents()
r = ratio(te, 20)
check("size 20 picked, then ☑: the box is 20-sized", near(r), f"ratio {r:.2f}")
QTest.keyClicks(te, "abc")
c = QTextCursor(te.document()); c.setPosition(3); c.setPosition(4, QTextCursor.MoveMode.KeepAnchor)
check("...and the typed text is 20", round(c.charFormat().fontPointSize()) == 20)
n.hide()

# the box is drawn LOWER (option C), the row is no taller for it
n, te = fresh()
QTest.keyClicks(te, "stavka"); te.toggle_checklist(); QApplication.processEvents()
fr = [f for f in te.document().begin().layout().formats() if f.start == 0]
off = fr[0].format.baselineOffset() if fr else None
check("the box is drawn lower: baseline offset -12 %", off == -12, str(off))
c = QTextCursor(te.document()); c.setPosition(0); c.setPosition(1, QTextCursor.MoveMode.KeepAnchor)
check("…display only: the stored box has no offset", c.charFormat().baselineOffset() == 0)
lay = te.document().documentLayout()
h_low = lay.blockBoundingRect(te.document().begin()).height()
from sticky_notes import widgets as W
keep = getattr(W, "CHECK_BOX_BASELINE_SHIFT", 0)
W.CHECK_BOX_BASELINE_SHIFT = 0; te._ink_hl.rehighlight()
QApplication.processEvents()
h_flat = lay.blockBoundingRect(te.document().begin()).height()
W.CHECK_BOX_BASELINE_SHIFT = keep
check("…and the row is no taller than without the shift", h_low <= h_flat + 0.5, f"{h_low} vs {h_flat}")
n.hide()

# never in a MONOSPACE font (review 2026-11 K-34, user report 2026-11-24 "small
# boxes in this note"): in a fixed-pitch font the ☐ is squeezed into the narrow
# cell — 10×11 px against 16×15 px (DejaVu Sans Mono vs DejaVu Sans, 13pt×1.15,
# measured). Monospace text keeps a normal box, drawn in the note's own font.
def normal_box(pt):
    f = QFont(te.document().defaultFont()); f.setPointSizeF(pt * SCALE)
    return QFontMetricsF(f).horizontalAdvance(CHECK_EMPTY)

def not_small(te, pt, label, bn=0):
    w, want = box_width(te, bn), normal_box(pt)
    check(label, w >= 0.9 * want, f"{w:.1f} px vs {want:.1f} px, drawn in {drawn_family(te, bn)}")

n, te = fresh()
QTest.keyClicks(te, "stavka"); te.toggle_checklist()
select_text(te); n._apply_font_family("Monospace"); QApplication.processEvents()
not_small(te, DEF, "text re-fonted to Monospace: the box stays normal-sized")
n.hide()

# a note whose text AND boxes are stored in Monospace (the user's note)
n, te = fresh()
te.setHtml('<p><a href="x-sticky-check"><span style="font-family:Monospace">☐</span></a>'
           '<span style="font-family:Monospace"> stavka</span></p>')
QApplication.processEvents()
not_small(te, DEF, "box and text stored in Monospace: the box is normal-sized")
n.hide()

# new note: inline code on, then ☑ — empty item, then typing
n, te = fresh()
te.toggle_inline_code(); te.toggle_checklist(); QApplication.processEvents()
not_small(te, DEF, "inline code on, then ☑: the empty item's box is normal-sized")
QTest.keyClicks(te, "abc"); QApplication.processEvents()
not_small(te, DEF, "…and stays so once typing starts")
n.hide()

# a plain line is not touched
n2, te2 = fresh()
QTest.keyClicks(te2, "obican red"); QApplication.processEvents()
check("a plain line gets no display format", te2.document().begin().layout().formats() == [])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
