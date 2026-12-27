"""Guard (review 2026-12 K-249, K-250): an ODT keeps every cell of a table, and can be opened.

K-249: Qt's ODF writer ends a list only when it writes the next line. With that line already in a table (or
in the next cell) it closed the wrong element: LibreOffice showed no cell of a table right below a list, and
no row below one whose last cell held a list. It also opened a new cell for every LINE of a cell, so a cell
with two lines pushed the row's last cell out of the table; left out the places merged cells cover; and put
a table inside a cell straight into the row. K-250: at half an emoji (broken web HTML, "&#55357;") it
stopped writing: the file's XML was invalid, and LibreOffice refused it.
"""
import sys, os, re, tempfile, atexit, shutil, zipfile
import xml.etree.ElementTree as ET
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtGui import QTextCursor, QTextTable
from sticky_notes import export
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote
from sticky_notes.widgets import table_cell

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
for _ in range(5): app.processEvents()

def load(html): return StickyNote(app, "t", {"id": "t", "content": html, "content_type": "html"}).text_edit

# Where each element may stand; anything else is a mixed-up file.
PARENTS = {"table": {"text", "table-cell"}, "table-row": {"table"}, "table-cell": {"table-row"},
           "list": {"text", "list-item", "table-cell"}, "list-item": {"list"},
           "p": {"text", "table-cell", "list-item"}}

def read(path):
    """([(cells it stands in, list level, text) of every line], misplaced elements) of the ODT."""
    lines, wrong = [], []
    root = ET.fromstring(zipfile.ZipFile(path).read("content.xml"))
    def walk(e, parent, cells, level):
        tag = e.tag.rsplit("}", 1)[-1]
        if tag in PARENTS and parent not in PARENTS[tag]:
            wrong.append(f"{tag} in {parent}")
        if tag == "p":
            lines.append((cells, level, "".join(e.itertext())))
            return
        n = -1
        for c in e:
            t = c.tag.rsplit("}", 1)[-1]
            n += t in ("table-row", "table-cell", "covered-table-cell")
            if t in ("table-row", "table-cell"):
                walk(c, tag, cells + (n,), 0)
            else:
                walk(c, tag, cells, level + (t == "list"))
        if tag == "table-row":
            widths.add(n + 1)
    widths = set()
    body = next(e for e in root.iter() if e.tag.endswith("}text"))
    walk(body, "body", (), 0)
    if len(widths) > 1:
        wrong.append(f"rows of {widths} cells")
    return lines, wrong

def shown(te):
    """The same, of the note."""
    out, b = [], te.document().begin()
    while b.isValid():
        cells, t = (), QTextCursor(b).currentTable()
        while t is not None:
            cell = t.cellAt(b.position())
            cells, t = (cell.row(), cell.column()) + cells, t.parentFrame()
            t = t if isinstance(t, QTextTable) else None
        out.append((cells, b.textList().format().indent() if b.textList() else 0, b.text()))
        b = b.next()
    return out

path = os.path.join(_SB, "x.odt")
def same(name, te):
    before, steps = te.toHtml(), te.document().availableUndoSteps()
    export.to_odt(te.document(), path)
    try: lines, wrong = read(path)
    except Exception as e:
        check(f"{name}: the file can be read", False, e); return
    check(f"{name}: every element in its place", not wrong, wrong)
    check(f"{name}: every line, in its cell and list", lines == shown(te), f"{lines}\n        {shown(te)}")
    check(f"{name}: the note is not touched", te.toHtml() == before
          and te.document().availableUndoSteps() == steps)

LIST = "<ul><li>one</li><li>two</li></ul>"
DEEP = "<ul><li>one</li><ul><li>two</li></ul></ul>"
def table(a="a", b="b", c="c", d="d"):
    return f"<table border=1><tr><td>{a}</td><td>{b}</td></tr><tr><td>{c}</td><td>{d}</td></tr></table>"
def li(t): return f"<ul><li>{t}</li></ul>"
END = "<p>end</p>"

# 1) a list right above a table
for name, html in (("bullets", LIST + table()), ("numbers", LIST.replace("ul>", "ol>") + table()),
                   ("two levels", DEEP + table()), ("a deeper first cell", LIST + table(a="<ul><ul><li>a</li></ul></ul>")),
                   ("the same kind in the first cell", LIST + table(a=li("a"))),
                   ("lists on both sides", LIST + table() + LIST)):
    same(f"above a table, {name}", load(html + END))

# 2) lists in cells
same("list in every cell", load(table(*map(li, "abcd")) + END))
same("list in a row's last cell", load(table(b=li("b")) + END))
same("list in the table's last cell, plain text below", load(table(d=li("d")) + END))
same("list in the table's last cell, a list below", load(table(d=li("d")) + LIST + END))
same("two items and two levels in a cell", load(table(b=DEEP) + END))

same("a line, a list, a line in a cell", load(table(b="<p>p</p>" + LIST + "<p>q</p>") + END))

# 2b) cells of several lines, merged cells, a table in a cell
same("two lines in a cell", load(table(a="<p>a1</p><p>a2</p>") + END))
same("an empty second line in a cell", load(table(a="<p>a1</p><p></p>", d="<p>d1</p><p></p>") + END))
def rows(*r): return "<table border=1>" + "".join(f"<tr>{x}</tr>" for x in r) + "</table>"
def covered(name, html, count):
    te = load(html + END); same(name, te)
    xml = zipfile.ZipFile(path).read("content.xml").decode()
    check(f"{name}: a place for each covered cell", xml.count("<table:covered-table-cell") == count)
covered("a cell over two columns", rows("<td colspan=2>a</td><td>b</td>", "<td>c</td><td>d</td><td>e</td>"), 1)
covered("a cell over two rows", rows("<td>a</td><td rowspan=2>m</td><td>b</td>", "<td>c</td><td>d</td>"), 1)
covered("a row covered whole", rows("<td rowspan=2>a</td><td rowspan=2>b</td>", "", "<td>c</td><td>d</td>"), 2)
same("a table in a cell", load(table(a="<p>v</p>" + rows("<td>x</td><td>y</td>")) + END))
same("tables in tables, nothing around them", load(rows("<td>" + rows("<td>" + rows("<td>x</td>") + "</td>") + "</td>") + END))
same("two tables", load(LIST + table() + LIST + "<p>q</p>" + table(b=LIST) + END))

# 2c) the lists of a note with a table are written as Qt writes them without one
def body(html):
    export.to_odt(load(html).document(), path)
    xml = zipfile.ZipFile(path).read("content.xml").decode()
    return re.sub(r'\s*\n\s*| text:style-name="[pc]\d+"', "", xml[xml.index("<office:text>"):xml.index(">mark<")])
OL = LIST.replace("ul>", "ol>")
for name, html in (("two kinds", LIST + OL), ("deeper and back", DEEP + LIST), ("a deeper kind in between", "<ul><li>1</li><ol><li>2</li></ol><li>3</li></ul>"),
                   ("two kinds deeper", "<ul><li>1</li><ul><li>2</li></ul><ol><li>3</li></ol><li>4</li></ul>"),
                   ("a deep start", "<ul><ul><ul><li>1</li></ul></ul><li>2</li></ul>"), ("cut by a line", LIST + "<p>q</p>" + OL)):
    check(f"lists as without a table, {name}", body(html + "<p>mark</p>" + table()) == body(html + "<p>mark</p>"))
te = load('<ul style="-qt-list-indent: 0;"><li>one</li></ul>' + table() + END)
check("setup: a list with no level", te.document().begin().textList().format().indent() == 0)
export.to_odt(te.document(), path)
check("a list with no level: every element in its place", not read(path)[1], read(path)[1])

# 3) an empty item above the table keeps its place
te = load("<p>x</p>" + LIST + table() + END)
c = QTextCursor(te.document().findBlockByNumber(2)); c.select(QTextCursor.SelectionType.BlockUnderCursor)
c = QTextCursor(te.document().findBlockByNumber(2)); c.movePosition(c.MoveOperation.EndOfBlock, c.MoveMode.KeepAnchor)
c.removeSelectedText()
check("setup: an empty item right above the table", te.document().findBlockByNumber(2).text() == ""
      and te.document().findBlockByNumber(2).textList() is not None and table_cell(te.document().findBlockByNumber(3)))
same("an empty item above the table", te)

# 4) as before where nothing stands between: a line between list and table, no table at all
same("a line between", load(LIST + "<p>q</p>" + table() + END))
same("no table", load(LIST + END))

# 5) half an emoji (K-250): readable, the character is "\ufffd" as in the saved note; whole ones stay
for name, html, want in (("first half", "a &#55357; b", "a \ufffd b"), ("second half", "a &#56832; b", "a \ufffd b"),
                         ("two first halves", "&#55357;&#55357;x", "\ufffd\ufffdx"),
                         ("a pair cut by a format", "&#55357;<b>&#56832;</b>y", "\ufffd\ufffdy"),
                         ("beside a whole one", "\U0001f600&#55357;<b>k</b>\U0001f600", "\U0001f600\ufffdk\U0001f600")):
    te = load(f"<p>{html}</p><p>end</p>")
    before = te.toHtml()
    export.to_odt(te.document(), path)
    try: got = [t for _, _, t in read(path)[0]]
    except Exception as e: got = repr(e)
    check(f"half an emoji, {name}", got == [want, "end"], ascii(got))
    check(f"{name}: the note is not touched", te.toHtml() == before)

te = load("<p>a<b>&#55357;</b>c</p>"); export.to_odt(te.document(), path)
xml = zipfile.ZipFile(path).read("content.xml").decode()
style = re.search(r'text:style-name="(c\d+)">\ufffd<', xml)
check("half an emoji keeps its format", style and 'fo:font-weight="bold"' in
      re.search(rf'style:name="{style.group(1)}".*?</style:style>', xml, re.S).group(0))

print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED'}", flush=True)
sys.stdout.flush(); os._exit(1 if fails else 0)
