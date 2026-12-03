"""Guard: a numbered list's markers ("1.", "a.") never carry a leaked format.

Qt draws a NUMBER with its line's BLOCK char format colour when it has one
(else the palette), a disc always with the palette (measured on a bare
QTextDocument, review 2026-11 pass 3). The editor's highlighter only recolours
TEXT for the dark look — it cannot reach the marker. Before (2026-11-29):
- K-64: a list started below a checklist (Enter, Enter, then 1.) carried the
  stored light ink #333333 in its block char format → "1." "2." drawn #333333
  on a dark note = invisible (screen and PDF). Notes saved by older dark builds
  carry the dark-note ink #f0f0f0 there → invisible on a light note.
- K-65: right below a TICKED item the first number was struck through and
  faded — the done look leaked into the next line's block char format.
A colour the user picked for the list itself is theirs and stays.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_lmf_")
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
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QTextCursor, QTextListFormat, QColor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
M = Qt.KeyboardModifier
DEC = QTextListFormat.Style.ListDecimal
DARK, LIGHT = "#2b2b30", "#fff59d"


def settle():
    for _ in range(3):
        QApplication.processEvents()


def fresh(color):
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.resize(300, 260); n.show(); settle(); te.setFocus()
    n.color = color; n._apply_color(); settle()
    return n, te


def press(te, k, mod=M.NoModifier):
    QTest.keyClick(te, k, mod); settle()


def typ(te, s):
    QTest.keyClicks(te, s); settle()


def click_box(te, block):
    c = QTextCursor(te.document()); c.setPosition(block.position())
    r = te.cursorRect(c)
    QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, M.NoModifier,
                     QPoint(r.x() + 1, r.center().y())); settle()


def list_blocks(doc):
    out, b = [], doc.begin()
    while b.isValid():
        if b.textList() is not None:
            out.append(b)
        b = b.next()
    return out


def fg(block):
    f = block.charFormat().foreground()
    return None if f.style() == Qt.BrushStyle.NoBrush else f.color()


def marker_brightness(n, te, block, page):
    """Max contrast against the page of the pixels LEFT of the item's text
    (where Qt draws the number), in the note window as shown."""
    img = n.grab().toImage()
    c = QTextCursor(block); r = te.cursorRect(c)
    off = te.viewport().mapTo(n, QPoint(0, 0))
    pg = QColor(page)
    best = 0
    for x in range(max(0, off.x() + r.x() - 24), off.x() + r.x() - 2):
        for y in range(off.y() + r.top() + 2, off.y() + r.bottom() - 2):
            p = img.pixelColor(x, y)
            best = max(best, abs(p.red() - pg.red()) + abs(p.green() - pg.green())
                       + abs(p.blue() - pg.blue()))
    return best


def list_below_checklist(color, tick):
    n, te = fresh(color)
    n._toggle_checklist(); settle(); typ(te, "kruh")
    if tick:
        click_box(te, te.document().lastBlock())
        c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c); settle()
    press(te, K.Key_Return); press(te, K.Key_Return)      # leave the checklist
    n._fmt_bullet(DEC); settle(); typ(te, "d1"); press(te, K.Key_Return); typ(te, "d2")
    return n, te


print("K-64: list below a checklist, dark note")
n, te = list_below_checklist(DARK, tick=False)
items = list_blocks(te.document())
check("two numbered items", [b.text() for b in items] == ["d1", "d2"], [b.text() for b in items])
for b in items:
    check(f"'{b.text()}' marker format carries no stored ink", fg(b) is None,
          fg(b).name(QColor.NameFormat.HexArgb) if fg(b) else "")
    check(f"'{b.text()}' number is visible on the dark note",
          marker_brightness(n, te, b, DARK) > 300, marker_brightness(n, te, b, DARK))

print("K-65: list right below a TICKED item")
for color in (LIGHT, DARK):
    n, te = list_below_checklist(color, tick=True)
    items = list_blocks(te.document())
    first = items[0]
    check(f"{color}: '1.' not struck through", not first.charFormat().fontStrikeOut())
    check(f"{color}: '1.' not faded / no done colour", fg(first) is None,
          fg(first).name(QColor.NameFormat.HexArgb) if fg(first) else "")
    check(f"{color}: the ticked item itself still looks done",
          te.document().begin().text().startswith("☑"))

print("A colour the user picked for the list stays on its numbers")
n, te = fresh(LIGHT)
typ(te, "d1"); press(te, K.Key_Return); typ(te, "d2")
press(te, K.Key_A, M.ControlModifier); n._fmt_bullet(DEC); settle()
press(te, K.Key_A, M.ControlModifier); n._apply_text_color("#1565c0"); settle()
items = list_blocks(te.document())
check("user's blue kept on '2.'", fg(items[1]) is not None and fg(items[1]).name() == "#1565c0",
      fg(items[1]).name() if fg(items[1]) else None)

print("Old notes: leaked ink in a saved list is cleaned on load, with no undo step")
OLD = ('<html><body>'
       '<ol style="-qt-list-indent: 1;">'
       '<li style=" color:#f0f0f0;">jedan</li><li style=" color:#333333;">dva</li>'
       '<li style=" text-decoration: line-through; color:rgba(51,51,51,0.47);">tri</li>'
       '<li style=" color:#1565c0;">plava</li></ol></body></html>')
note = StickyNote(app, "old", {"id": "old", "content": OLD, "content_type": "html",
                               "color": LIGHT, "geometry": [0, 0, 300, 260]})
items = list_blocks(note.text_edit.document())
check("four items loaded", len(items) == 4, len(items))
if len(items) == 4:
    check("dark-build ink #f0f0f0 gone (was invisible on a light note)", fg(items[0]) is None)
    check("light ink #333333 gone", fg(items[1]) is None)
    check("done look gone (faded + struck)", fg(items[2]) is None and not items[2].charFormat().fontStrikeOut())
    check("user's own colour kept", fg(items[3]) is not None and fg(items[3]).name() == "#1565c0")
check("loading left nothing to undo", not note.text_edit.document().isUndoAvailable())

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
