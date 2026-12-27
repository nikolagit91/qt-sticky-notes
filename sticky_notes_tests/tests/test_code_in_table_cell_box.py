"""Guard (review 2026-12 K-211): a code block in a table cell keeps to its cell.

The box was as wide as the note: it covered the cells beside it (their dark text
on the dark box), and in the last cell it was a narrow strip with the code
outside. Code in two neighbouring cells counted as ONE block (one box, one
Copy). The PDF took the cell's own coordinates for the page's. Owner's GNOME
check 2026-12-20.
"""
import sys, os, json, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)


from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier
CT, SH = M.ControlModifier, M.ShiftModifier

def pump():
    for _ in range(5): app.processEvents()
def key(te, k, m=M.NoModifier): QTest.keyClick(te, k, m); pump()
def typ(te, t): QTest.keyClicks(te, t); pump()
def new(text=""):
    for old in list(app.notes.values())[:-8]:       # ACTIVE_LIMIT: a question nobody answers here
        app._close_note_widget(old); del app.notes[old.note_id]
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    if text: typ(n.text_edit, text)
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def bullets(te): te.textCursor().createList(QTextListFormat.Style.ListDisc); pump()
def paste(te, html=None, text="x", mods=CT):
    m = QMimeData()
    if text is not None: m.setText(text)
    if html is not None: m.setHtml(html)
    app.clipboard().setMimeData(m); key(te, K.Key_V, mods)
def load(html): return StickyNote(app, "t", {"id": "t", "content": html, "content_type": "html"})
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data()))).text_edit
def look(te):
    """[(list item?, code line?, [(text, colour, family, inline code?, weight, size)])] per line, as seen."""
    out, b = [], te.document().begin()
    while b.isValid():
        runs, it = [], b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            key_ = (c.foreground().color().name() if c.foreground().style().value else "", (c.fontFamilies() or [""])[0].replace("Sans Serif", ""),
                    c.background().style().value != 0, c.font().weight(), c.fontPointSize() or float(te.document().defaultFont().pointSize()))
            if runs and runs[-1][1:] == key_: runs[-1] = (runs[-1][0] + f.text(),) + key_
            else: runs.append((f.text(),) + key_)
        out.append((b.textList() is not None, te._is_code_block(b), runs)); b = b.next()
    return out

from PyQt6.QtCore import QRectF, QPoint
from PyQt6.QtGui import QImage, QPainter, QColor
from sticky_notes import export
def table(attrs="", first=None):
    app._code_blocks = True
    n, te = new(); n.resize(440, 300); pump()
    paste(te, f'<table{attrs}><tr><th>Header text</th><th>Drugi</th><th>Treci</th></tr><tr><td>lijevo</td><td>sredina</td><td>zadnja</td></tr>'
              '<tr><td>dolje</td><td>d</td><td>e</td></tr></table>')
    return n, te
def block(te, text):
    b = te.document().begin()
    while b.isValid() and b.text() != text: b = b.next()
    return b
def code(n, te, text):
    b = block(te, text); select(te, b.position() + 1, b.position() + 1); n._toggle_code_block(); pump()
def ink(te, text):
    """The text as drawn, in the box's coordinates."""
    b = block(te, text); r = te.document().documentLayout().blockBoundingRect(b); l = b.layout().lineAt(0).naturalTextRect()
    return l.translated(r.topLeft()).translated(-te.horizontalScrollBar().value(), -te.verticalScrollBar().value())
def box(te, text): return te._code_region_rect(*te.code_region_at(block(te, text)))
ALL = ("Header text", "Drugi", "Treci", "lijevo", "sredina", "zadnja", "dolje", "d", "e")
for name, attrs in (("a web table", ""), ("a table with a border and padding", ' border="1" cellpadding="6"')):
    for cell in ("Header text", "Drugi", "sredina", "zadnja", "e"):
        n, te = table(attrs); code(n, te, cell); r = box(te, cell); i = ink(te, cell)
        check(f"{name}, code in '{cell}': the code is inside its box, with room at the sides",
              r.left() + 5 <= i.left() and i.right() + 5 <= r.right() and r.top() <= i.top() + 1 and i.bottom() - 1 <= r.bottom(), (r, i))
        hit = [o for o in ALL if o != cell and r.intersects(ink(te, o).adjusted(0, 2, 0, -2))]
        check(f"{name}, code in '{cell}': no other cell under the box", not hit, (hit, r))
n, te = table(); code(n, te, "lijevo"); code(n, te, "sredina")
check("code in two neighbouring cells: two blocks", te.code_region_at(block(te, "lijevo")) != te.code_region_at(block(te, "sredina"))
      and not box(te, "lijevo").intersects(ink(te, "sredina")), (box(te, "lijevo"), box(te, "sredina")))
check("…Copy takes its own cell's code", [te.code_region_text(*te.code_region_at(block(te, t))) for t in ("lijevo", "sredina")] == ["lijevo", "sredina"])
n, te = table(); code(n, te, "lijevo"); code(n, te, "dolje")
check("code in two cells one above the other: the boxes do not touch", not box(te, "lijevo").intersects(box(te, "dolje")), (box(te, "lijevo"), box(te, "dolje")))
n, te = new("iznad"); app._code_blocks = True; n._toggle_code_block(); pump(); key(te, K.Key_Return, CT); typ(te, "x"); paste(te, "<table><tr><td>A</td><td>B</td></tr></table>")
b = block(te, "x"); select(te, b.position(), b.position() + 1); n._toggle_code_block(); pump(); code(n, te, "A")
check("a code line right above a table with code in it: a block of its own, with its room below",
      te.code_region_text(*te.code_region_at(block(te, "x"))) == "iznad\nx" and block(te, "x").blockFormat().bottomMargin() > 0, block(te, "x").blockFormat().bottomMargin())
n, te = new("red"); app._code_blocks = True; n.resize(440, 160)
for _ in range(12): key(te, K.Key_Return)
paste(te, "<table><tr><td>A</td><td>Bb</td></tr></table>"); code(n, te, "Bb"); te.verticalScrollBar().setValue(te.verticalScrollBar().maximum()); pump()
r, c = box(te, "Bb"), te.cursorRect(QTextCursor(block(te, "Bb")))
check("scrolled down, the box stands on the code", te.verticalScrollBar().value() > 50 and r.top() <= c.top() + 1 and c.bottom() - 2 <= r.bottom() <= c.bottom() + 9, (r, c))
n, te = table(); b = block(te, "sredina"); select(te, b.position() + 7, b.position() + 7)
for w in ("kod1", "kod2", "ispod"): key(te, K.Key_Return); typ(te, w)
select(te, block(te, "kod1").position(), block(te, "kod2").position() + 2); n._toggle_code_block(); pump()
r = box(te, "kod1")
check("two code lines between plain ones in a cell: one box, both lines, the plain ones outside",
      te.code_region_text(*te.code_region_at(block(te, "kod2"))) == "kod1\nkod2" and r.contains(ink(te, "kod1")) and r.contains(ink(te, "kod2"))
      and not r.intersects(ink(te, "sredina")) and not r.intersects(ink(te, "ispod")), (r, ink(te, "sredina"), ink(te, "ispod")))
n, te = new("kod"); te.toggle_code_block(); pump(); r = box(te, "kod")
check("outside a table the box is as wide as the note", abs(r.right() - (te.viewport().width() - r.left())) < 1, r)

# On screen, and in the PDF: the box's colour only in its own cell.
def painted(te, text, img, dx=0):
    r = ink(te, text); y = int(r.bottom()) - 1
    return img.pixelColor(int(r.left()) + dx, y).alpha() > 0      # the paper is the note's, not the viewport's
n, te = table(); code(n, te, "Header text"); te.clearFocus(); pump(); img = te.viewport().grab().toImage()
check("on screen: the box is there, not in the next cells", painted(te, "Header text", img, -4) and not painted(te, "Drugi", img, -6) and not painted(te, "Treci", img, -6))
n, te = table(); code(n, te, "zadnja"); doc = te.document().clone(); doc.setTextWidth(te.viewport().width()); doc.pageCount()     # laid out, as to_pdf does
img = QImage(te.viewport().width(), 300, QImage.Format.Format_RGB32); img.fill(QColor("white"))
p = QPainter(img); export._paint_code_boxes(doc, p, "#000000"); p.end()
dark = [(x, y) for y in range(0, 300, 2) for x in range(0, img.width(), 2) if img.pixelColor(x, y).lightness() < 128]
lay = doc.documentLayout()
b = doc.begin()
while b.text() != "zadnja": b = b.next()
r = lay.blockBoundingRect(b)
check("PDF: the box stands on its cell", dark and min(x for x, _ in dark) >= r.left() - 2 and min(y for _, y in dark) >= r.top() - 9
      and max(y for _, y in dark) <= r.bottom() + 9 and max(x for x, _ in dark) >= r.left() + 40, (r, dark[:1], dark[-1:]))
n, te = table(); code(n, te, "lijevo"); code(n, te, "sredina"); doc = te.document().clone(); export._odt_join_code_lines(doc)
check("ODT: code of two cells is not joined into one line", doc.toPlainText() == te.document().toPlainText(), doc.toPlainText())

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
