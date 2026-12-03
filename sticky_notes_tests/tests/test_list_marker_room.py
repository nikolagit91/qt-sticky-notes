"""Guard: a list marker always fits left of its text, at any size (review
2026-11 K-12), and checklist/marker margin sweeps leave code blocks alone (K-13).

Qt draws the bullet LEFT of the text start (a space + a disc of ⅓ line height,
or the "1." text). There used to be a fixed 26px (document margin 4 + list
indent 22), so from ~28pt the viewport clipped the marker; at 96pt it vanished.
Now a list line whose marker needs more gets exactly that much left margin
(like a hanging indent in Word); smaller sizes are untouched.

Checked on PIXELS (offscreen render): marker ink present, none in column 0.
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QApplication, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat, QTextCharFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app._code_blocks = True
note = app.create_new_note(); te = note.text_edit; doc = te.document()
note.resize(520, 420); note.show(); QApplication.processEvents(); te.setFocus()
DISC, DEC = QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListDecimal

def marker_pixels(block):
    """(ink left of the text?, ink in viewport column 0/1?) for the block's first line."""
    QApplication.processEvents()
    img = te.viewport().grab().toImage()
    lay = block.layout()
    off = te.verticalScrollBar().value()
    y0 = int(lay.position().y() - off); y1 = int(y0 + lay.lineAt(0).height())
    text_x = int(lay.position().x() + lay.lineAt(0).x())
    def ink(x, y):
        # The editor is transparent: an untouched pixel grabs as alpha-0 black.
        c = img.pixelColor(x, y)
        return c.alpha() > 100 and c.lightness() < 140
    rows = range(max(0, y0), min(img.height(), y1))
    left = any(ink(x, y) for y in rows for x in range(0, max(0, text_x - 1)))
    edge = any(ink(x, y) for y in rows for x in (0, 1))
    return left, edge

def fresh_list(size, style=DISC, text="Ab"):
    te.setCurrentCharFormat(QTextCharFormat()); te.clear(); QApplication.processEvents()
    if size != app._default_font_size:
        note._apply_font_size(size, te.textCursor())
    note._fmt_bullet(style)
    QTest.keyClicks(te, text); QApplication.processEvents()
    return doc.begin()

# ── small sizes: unchanged (no extra margin) ──────────────────────────────────
for size in (13, 24):
    b = fresh_list(size)
    check(f"{size}pt bullet: no extra margin (look unchanged)", b.blockFormat().leftMargin() == 0)

# ── big sizes: marker visible and not clipped ─────────────────────────────────
for size in (28, 32, 48, 72, 96):
    b = fresh_list(size)
    left, edge = marker_pixels(b)
    check(f"{size}pt bullet: marker visible and not cut at the edge", left and not edge)
b = fresh_list(48, DEC)
left, edge = marker_pixels(b)
check("48pt numbered list: '1.' visible and not cut", left and not edge)

# ── resizing an existing list follows (both ways) ─────────────────────────────
b = fresh_list(13)
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, "Cd")
te.selectAll(); note._apply_font_size(48, te.textCursor()); QApplication.processEvents()
check("13→48 by selection: first marker fits", marker_pixels(doc.begin()) == (True, False))
check("13→48 by selection: second marker fits", marker_pixels(doc.begin().next()) == (True, False))
te.selectAll(); note._apply_font_size(13, te.textCursor()); QApplication.processEvents()
check("48→13: margin gone again", doc.begin().blockFormat().leftMargin() == 0)

# ── Enter in a big list: the new item fits ────────────────────────────────────
b = fresh_list(48)
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, "Cd"); QApplication.processEvents()
check("Enter in a 48pt list: new item's marker fits", marker_pixels(doc.begin().next()) == (True, False))

# ── leaving the list drops the margin (text goes back to the edge) ────────────
b = fresh_list(48)
c = te.textCursor(); c.setPosition(0); te.setTextCursor(c)
steps = doc.availableUndoSteps()
QTest.keyClick(te, Qt.Key.Key_Backspace); QApplication.processEvents()
check("Backspace at a 48pt item's start: out of the list", doc.begin().textList() is None)
check("…and its margin is gone", doc.begin().blockFormat().leftMargin() == 0)
te.undo(); QApplication.processEvents()
# availableUndoSteps counts commands INSIDE an edit block too; what the user sees
# is that ONE Ctrl+Z restores exactly the state before the Backspace.
check("ONE Ctrl+Z: back in the list with the marker fitting",
      doc.availableUndoSteps() == steps and doc.begin().textList() is not None
      and marker_pixels(doc.begin()) == (True, False))

b = fresh_list(48)
te.selectAll(); note._fmt_bullet(None); QApplication.processEvents()
check("Remove list: margin gone", doc.begin().blockFormat().leftMargin() == 0)

b = fresh_list(48)
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClick(te, Qt.Key.Key_Return)   # empty item → exit
QApplication.processEvents()
blk = doc.lastBlock()
check("Enter on an empty 48pt item exits the list with no margin",
      blk.textList() is None and blk.blockFormat().leftMargin() == 0)

# ── an old note (saved before this fix) is fitted on load ─────────────────────
te.setHtml('<ul style="-qt-list-indent: 1;"><li style="font-size:48pt;">Ab</li></ul>')
te.normalize_checkboxes(); QApplication.processEvents()
check("old 48pt bullet note: marker fits after load", marker_pixels(doc.begin()) == (True, False))

# ── K-15: mixed sizes in one list share ONE text start ────────────────────────
# Per-row room (K-12) pushed each big row's text further right: 13/20 at 26px,
# 30 at 31px, 48 at 49px. The whole run of list lines now gets the room its
# biggest marker needs; markers keep their own size next to their text.
def text_x(block):
    QApplication.processEvents()
    lay = block.layout()
    return lay.position().x() + lay.lineAt(0).x()

def mixed_list(sizes, style=DISC):
    fresh_list(sizes[0], style, f"s{sizes[0]}")
    for sz in sizes[1:]:
        QTest.keyClick(te, Qt.Key.Key_Return)
        note._apply_font_size(sz, te.textCursor()); QTest.keyClicks(te, f"s{sz}")
    QApplication.processEvents()
    out, b = [], doc.begin()
    while b.isValid():
        out.append(b); b = b.next()
    return out

for style, name in ((DISC, "bullets"), (DEC, "numbers")):
    rows = mixed_list([13, 20, 30, 48, 13], style)
    xs = {text_x(b) for b in rows}
    check(f"mixed {name} 13/20/30/48/13: text starts at ONE x (got {sorted(xs)})", len(xs) == 1)
    check(f"mixed {name}: every marker visible and not cut",
          all(marker_pixels(b) == (True, False) for b in rows))

rows = mixed_list([13, 20, 48])
c = te.textCursor(); c.setPosition(rows[2].position())
c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
note._apply_font_size(13, c); QApplication.processEvents()
check("shrinking the only big item: the whole list goes back to no margin",
      all(b.blockFormat().leftMargin() == 0 for b in rows))

rows = mixed_list([48, 13])
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClick(te, Qt.Key.Key_Return)   # leave the list
QTest.keyClicks(te, "obicno"); QTest.keyClick(te, Qt.Key.Key_Return)
note._apply_font_size(13, te.textCursor()); note._fmt_bullet(DISC); QTest.keyClicks(te, "druga")
QApplication.processEvents()
check("a separate small list below (after a plain line) keeps no margin",
      doc.lastBlock().textList() is not None and doc.lastBlock().blockFormat().leftMargin() == 0)

rows = mixed_list([48, 13])
note._fmt_bullet(DISC)        # the 13pt item → a nested sub-list
QApplication.processEvents()
check("nested sub-list under a big item stays indented further than its parent",
      text_x(doc.begin().next()) > text_x(doc.begin()))

# Removing the big item with a selection that spans lines (end of the line above
# → end of the big line) must take the shared room with it, in the same undo step.
for key, mods, name in ((Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier, "Delete"),
                        (Qt.Key.Key_Backspace, Qt.KeyboardModifier.NoModifier, "Backspace"),
                        (Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier, "Ctrl+X")):
    rows = mixed_list([13, 48, 13])
    big = doc.findBlockByNumber(1)
    c = te.textCursor(); c.setPosition(big.position() - 1)
    c.setPosition(big.position() + big.length() - 1, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c); QTest.keyClick(te, key, mods); QApplication.processEvents()
    left = [doc.findBlockByNumber(i) for i in range(doc.blockCount())]
    check(f"{name} on the big item's line: the rest of the list loses its room",
          len(left) == 2 and all(b.blockFormat().leftMargin() == 0 for b in left))
    te.undo(); QApplication.processEvents()
    back = [doc.findBlockByNumber(i) for i in range(doc.blockCount())]
    check(f"…ONE Ctrl+Z: the big item and the shared room are back",
          len(back) == 3 and len({text_x(b) for b in back}) == 1
          and back[0].blockFormat().leftMargin() > 0)

# ── K-13: the margin sweep leaves code blocks' inset alone ────────────────────
te.setCurrentCharFormat(QTextCharFormat()); te.setPlainText("kod\nobicno")
c = te.textCursor(); c.setPosition(0); te.setTextCursor(c); te.toggle_code_block()
inset = doc.begin().blockFormat().leftMargin()
c = te.textCursor(); c.setPosition(doc.lastBlock().position()); te.setTextCursor(c)
note._toggle_checklist(); QApplication.processEvents()
check("(sanity) code line has its inset", inset > 0)
check("checklist on another line keeps the code block's inset",
      doc.begin().blockFormat().leftMargin() == inset)

print()
print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.exit(1 if fails else 0)
