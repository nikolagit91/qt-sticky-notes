"""Guard: a checklist item's further lines start under its TEXT, as in a bullet
item, and a long word never leaves the box alone on the first line.

Before (user, 2026-11-29, after O-6):
- The box is text ("☐ " at the row's start), so every further line of an item —
  a soft wrap or a Shift+Enter line — started under the BOX (x 14), not under
  the text (x 36). A bullet's marker sits outside the text: its lines align.
- The space after the box was a break opportunity: a long word ("dddd…") that
  didn't fit moved WHOLE to the next line and the box stood alone on the first.
  In a bullet item Qt breaks such a word anywhere and the first line stays full.
Now: a no-break space after the box (U+00A0, old notes converted on load), and a
hanging indent — left margin + the box's drawn width, first line pulled back by
it — so the box stays where it was and every further line starts under the text.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_hang_")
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
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote
from sticky_notes.widgets import CHECK_LEFT_MARGIN
from sticky_notes import export

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
M = Qt.KeyboardModifier
NB = " "


def settle():
    for _ in range(3):
        QApplication.processEvents()


def fresh(w=260, h=260, color=None):
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.resize(w, h); n.show(); settle(); te.setFocus(); settle()
    if color:
        n.color = color; n._apply_color(); settle()
    return n, te


def press(te, k, mod=M.NoModifier):
    QTest.keyClick(te, k, mod); settle()


def typ(te, s):
    QTest.keyClicks(te, s); settle()


def x_at(block, pos_in_block):
    """Exact (fractional) x where the glyph at pos_in_block is drawn."""
    lay = block.layout()
    line = lay.lineForTextPosition(pos_in_block)
    return lay.position().x() + line.cursorToX(pos_in_block)[0]


def line_starts(block):
    lay = block.layout()
    return [lay.lineAt(i).textStart() for i in range(lay.lineCount())]


def plain_x(te):
    """x of a plain line's start in the same note (the reference column)."""
    d = te.document()
    c = QTextCursor(d); c.movePosition(QTextCursor.MoveOperation.End)
    c.insertBlock(); te.setTextCursor(c); settle()
    x = x_at(d.lastBlock(), 0)
    c.deletePreviousChar(); settle()
    return x


def aligned(block, label):
    """Every further line of the item starts where its text starts."""
    skip = 2
    tx = x_at(block, skip)
    starts = line_starts(block)
    check(f"{label}: the item has more than one line", len(starts) > 1, starts)
    for s in starts[1:]:
        check(f"{label}: line at {s} starts under the text ({x_at(block, s):.2f} vs {tx:.2f})",
              abs(x_at(block, s) - tx) < 0.05)


print("A long word keeps the box company on the first line")
n, te = fresh()
n._toggle_checklist(); settle(); typ(te, "d" * 60)
b = te.document().begin()
check("the space after the box is a no-break space", b.text()[1:2] == NB, repr(b.text()[:3]))
check("first line holds the box AND the start of the word", line_starts(b)[1] > 2, line_starts(b))
check("TXT still writes '[ ] ddd…'", export.to_plain_text(te.document()).startswith("[ ] ddd"),
      repr(export.to_plain_text(te.document())[:12]))
c = QTextCursor(te.document()); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c); te.copy(); settle()
check("a copy carries a plain space", QApplication.clipboard().text()[:3] == "☐ d",
      repr(QApplication.clipboard().text()[:3]))

print("Further lines start under the text; the box stays put")
for color in (None, "#2b2b30"):
    tag = "dark" if color else "light"
    n, te = fresh(color=color)
    ref = plain_x(te)
    n._toggle_checklist(); settle(); typ(te, "kupiti kruh mlijeko jaja sir maslac i jos nesto dugo")
    b = te.document().begin()
    check(f"{tag}: the box is where it was (plain column + {CHECK_LEFT_MARGIN})",
          abs(x_at(b, 0) - (ref + CHECK_LEFT_MARGIN)) < 0.05, (x_at(b, 0), ref))
    aligned(b, f"{tag} soft wrap")
n, te = fresh()
n._toggle_checklist(); settle(); typ(te, "kruh")
press(te, K.Key_Return, M.ShiftModifier); typ(te, "integralni")
aligned(te.document().begin(), "Shift+Enter line")
n, te = fresh()
n._toggle_checklist(); settle(); typ(te, "a"); press(te, K.Key_Return); press(te, K.Key_Tab)
typ(te, "podstavka koja je dovoljno duga da se prelomi u dva reda")
aligned(te.document().findBlockByNumber(1), "sub-item")
n, te = fresh()
n._toggle_checklist(); settle(); n._apply_font_size(24, te.textCursor()); settle()
typ(te, "veliki tekst koji se prelama")
aligned(te.document().begin(), "24pt item")

print("Leaving the checklist puts the line back exactly")
n, te = fresh()
ref = plain_x(te)
n._toggle_checklist(); settle(); typ(te, "kruh mlijeko")
n._toggle_checklist(); settle()
b = te.document().begin()
check("plain again: no box", b.text() == "kruh mlijeko", repr(b.text()))
check("…no hanging indent left", b.blockFormat().textIndent() == 0, b.blockFormat().textIndent())
check("…and it starts in the plain column", abs(x_at(b, 0) - ref) < 0.05, (x_at(b, 0), ref))

print("Old notes: a plain space after the box becomes a no-break space on load")
OLD = ('<html><body><p>☐ kruh</p><p>☑ mlijeko</p><p>obican tekst</p></body></html>')
note = StickyNote(app, "old", {"id": "old", "content": OLD, "content_type": "html",
                               "color": "#fff59d", "geometry": [0, 0, 300, 260]})
d = note.text_edit.document()
check("☐ row converted", d.findBlockByNumber(0).text() == "☐" + NB + "kruh", repr(d.findBlockByNumber(0).text()))
check("☑ row converted", d.findBlockByNumber(1).text() == "☑" + NB + "mlijeko", repr(d.findBlockByNumber(1).text()))
check("plain row untouched", d.findBlockByNumber(2).text() == "obican tekst")
check("loading left nothing to undo", not d.isUndoAvailable())

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
