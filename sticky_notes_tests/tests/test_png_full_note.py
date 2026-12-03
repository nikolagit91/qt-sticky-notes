"""Guard: PNG export is the WHOLE note, clean, and leaves the live note alone.

Before (review 2026-11 pass 3, K-70, measured 2026-11-29): render_note_png drew
the text edit as it sat on screen — a long note scrolled to the bottom gave an
image of only the visible part (30 lines → the last 4), and a selection and the
caret were baked into the image. User decision 2026-11-29: „A, cijela bilješka”.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_pngfull_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QTextCursor, QColor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes import export

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
M = Qt.KeyboardModifier
S = export.PNG_SCALE


def settle():
    for _ in range(3):
        QApplication.processEvents()


def fresh(w, h):
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.resize(w, h); n.show(); settle(); te.setFocus(); settle()
    return n, te


def fill(n, te):
    """30 short lines, a code block and an inline-code chip — everything the
    editor paints itself (boxes, chips) must land in the right place too."""
    for i in range(30):
        QTest.keyClicks(te, f"red {i}"); QTest.keyClick(te, K.Key_Return)
    n._toggle_code_block(); settle(); QTest.keyClicks(te, "print(1)")
    QTest.keyClick(te, K.Key_Return, M.ControlModifier)
    n._toggle_inline_code(); settle(); QTest.keyClicks(te, "chip")
    n._toggle_inline_code(); settle(); QTest.keyClicks(te, " zadnji")
    settle()
    assert te._inline_runs(), "set-up: an inline-code chip"


def png(n, name):
    p = os.path.join(_SB, name)
    export.render_note_png(n, p)
    return QImage(p).convertToFormat(QImage.Format.Format_ARGB32)


def ink_rows(img, paper):
    """Device rows that contain anything other than the paper (text, boxes)."""
    pg = QColor(paper); rows = set()
    for y in range(0, img.height(), 3):
        for x in range(10 * S, img.width() - 10 * S, 3):
            c = img.pixelColor(x, y)
            if c.alpha() == 255 and abs(c.red() - pg.red()) + abs(c.green() - pg.green()) \
                    + abs(c.blue() - pg.blue()) > 60:
                rows.add(y); break
    return rows


def diff_pixels(a, b):
    if a.size() != b.size():
        return -1
    n = 0
    for y in range(a.height()):
        for x in range(a.width()):
            if a.pixel(x, y) != b.pixel(x, y):
                n += 1
    return n


# ── a long note scrolled to the bottom, with a selection and the caret ──────
n, te = fresh(300, 200); fill(n, te)
QTest.keyClick(te, K.Key_Left, M.ShiftModifier); QTest.keyClick(te, K.Key_Left, M.ShiftModifier)
settle()
bar = te.verticalScrollBar()
check("set-up: the note is scrolled (text longer than the note)", bar.value() > 0 and bar.maximum() > 0,
      (bar.value(), bar.maximum()))
check("set-up: a selection and focus", te.textCursor().hasSelection() and te.hasFocus())
before = (bar.value(), te.textCursor().position(), te.textCursor().anchor(),
          te.document().isModified(), te.document().availableUndoSteps())
full_h = te.height() + bar.maximum()
img = png(n, "long.png")

print("K-70: the whole note")
check("image is as tall as the whole text", img.height() == full_h * S, (img.height(), full_h * S))
check("image keeps the note's width", img.width() == te.width() * S)
rows = ink_rows(img, n.color)
check("first line 'red 0' is in the image (top has text)", rows and min(rows) < 40 * S,
      min(rows) if rows else None)
check("last line is in the image (bottom has text)", rows and max(rows) > img.height() - 60 * S,
      (max(rows) if rows else None, img.height()))

print("K-70: the live note is untouched")
after = (bar.value(), te.textCursor().position(), te.textCursor().anchor(),
         te.document().isModified(), te.document().availableUndoSteps())
check("scroll, caret, selection, modified flag and undo unchanged", after == before, (before, after))
check("still focused", te.hasFocus())

print("K-70: no selection and no caret in the image")
c = te.textCursor(); c.clearSelection(); te.setTextCursor(c); te.clearFocus(); settle()
bar.setValue(before[0]); settle()
clean = png(n, "clean.png")
check("selected + focused == unselected + unfocused", diff_pixels(img, clean) == 0, diff_pixels(img, clean))

print("K-70: the stitched image equals the note shown at full height")
tall, tte = fresh(300, 200); fill(tall, tte)
grow = full_h - tte.height()
tall.resize(300, 200 + grow); settle()
check("set-up: the tall note shows everything", tte.verticalScrollBar().maximum() == 0
      and tte.height() == full_h, (tte.verticalScrollBar().maximum(), tte.height(), full_h))
tte.clearFocus(); settle()
ref = png(tall, "tall.png")
check("pixel-identical to the tall note", diff_pixels(clean, ref) == 0, diff_pixels(clean, ref))

print("K-74: the code block's hover Copy button is not in the image")
n, te = fresh(300, 200); QTest.keyClicks(te, "x"); n._toggle_code_block(); settle()
QTest.keyClicks(te, "print(1)"); settle()
from PyQt6.QtGui import QTextCursor as _C
from PyQt6.QtCore import QPoint
r = te.cursorRect(_C(te.document().begin()))
te._update_copy_btn(QPoint(r.x() + 20, r.center().y())); settle()
btn = te._copy_btn
check("set-up: the Copy button is showing", btn is not None and btn.isVisible())
with_btn = png(n, "btn.png")
btn.hide(); settle()
without = png(n, "nobtn.png")
btn.show(); settle()
check("image with the button showing == image without it", diff_pixels(with_btn, without) == 0,
      diff_pixels(with_btn, without))
check("the button is still showing after the export", btn.isVisible())

print("K-77: the note's background opacity does not fade the code box in the image")
def code_note():
    n, te = fresh(300, 200); QTest.keyClicks(te, "x"); n._toggle_code_block(); settle()
    QTest.keyClicks(te, "print(1)"); n._toggle_inline_code(); QTest.keyClicks(te, "chip"); settle()
    te.clearFocus(); settle()
    return n, te
app._note_opacity = 100
n, te = code_note(); n._apply_opacity(); settle()
solid = png(n, "op100.png")
app._note_opacity = 50
n, te = code_note(); n._apply_opacity(); settle()
check("set-up: the note is at 50% (code box follows it on screen)", te.paper_alpha < 255, te.paper_alpha)
faded = png(n, "op50.png")
check("50% opacity image == 100% opacity image", diff_pixels(solid, faded) == 0, diff_pixels(solid, faded))
check("the note keeps its opacity after the export", te.paper_alpha < 255, te.paper_alpha)
app._note_opacity = 100

print("Short notes are unchanged")
n, te = fresh(300, 200); QTest.keyClicks(te, "kratko"); settle()
small = png(n, "small.png")
check("short note: image = the text edit's size", small.height() == te.height() * S
      and small.width() == te.width() * S)

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
