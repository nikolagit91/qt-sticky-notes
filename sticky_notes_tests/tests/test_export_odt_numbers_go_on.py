"""Guard (review 2026-12 K-251): a numbered list interrupted by a line or a table goes on in the ODT.

Qt's ODF writer starts a new list after the interruption and doesn't say that the numbers go on:
"1. / text / 2. / 3." in the note was "1. / text / 1. / 2." in LibreOffice.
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

from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes import export
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
for _ in range(5): app.processEvents()
K, S = Qt.Key, QTextListFormat.Style

def note(style=S.ListDecimal, words=("one", "two", "three", "four")):
    te = app.create_new_note().text_edit
    te.textCursor().createList(style)
    for i, w in enumerate(words):
        if i: QTest.keyClick(te, K.Key_Return)
        QTest.keyClicks(te, w)
    return te

def caret(te, line, end=False):
    b = te.document().findBlockByNumber(line)
    c = te.textCursor(); c.setPosition(b.position() + (len(b.text()) if end else 0)); te.setTextCursor(c)

def shown(te):
    """[(number in its list, text)] of every line; None = no numbered item."""
    out, b = [], te.document().begin()
    while b.isValid():
        l = b.textList()
        out.append((l.itemNumber(b) + 1 if l and l.format().style().value <= S.ListDecimal.value else None, b.text()))
        b = b.next()
    return out

def in_odt(te):
    """The same, counted as LibreOffice does: a list starts at 1 unless its item says otherwise."""
    path = os.path.join(_SB, "x.odt")
    export.to_odt(te.document(), path)
    root = ET.fromstring(zipfile.ZipFile(path).read("content.xml"))
    ns = {k: "{urn:oasis:names:tc:opendocument:xmlns:%s:1.0}" % k for k in ("text", "style")}
    numbered = {s.get(ns["style"] + "name"): {n.get(ns["text"] + "level") for n in s
                if n.tag == ns["text"] + "list-level-style-number"} for s in root.iter(ns["text"] + "list-style")}
    out = []
    def walk(e, n, ordered):
        if e.tag == ns["text"] + "p":
            out.append((n if ordered else None, "".join(e.itertext())))
        elif e.tag == ns["text"] + "list":
            i, own = 0, bool(numbered.get(e.get(ns["text"] + "style-name")))
            for item in e:
                if item.find(ns["text"] + "p") is not None:      # one that only holds a sub-list has no number
                    i = int(item.get(ns["text"] + "start-value", i + 1))
                for c in item: walk(c, i, own)
        else:
            for c in e: walk(c, None, False)
    walk(next(e for e in root.iter() if e.tag.endswith("}text") and "office" in e.tag), None, False)
    return out

def same(name, te, want=None):
    s, before = shown(te), te.toHtml()
    if want is not None: check(f"{name}: on screen", [n for n, _ in s] == want, s)
    o = in_odt(te)
    check(f"{name}: the ODT has the same numbers", o == s, f"{o}\n        {s}")
    check(f"{name}: the note is not touched", te.toHtml() == before)

same("whole list", note(), [1, 2, 3, 4])
te = note(); caret(te, 1); QTest.keyClick(te, K.Key_Backspace)
same("one line's number taken off", te, [1, None, 2, 3])
xml = zipfile.ZipFile(os.path.join(_SB, "x.odt")).read("content.xml").decode()
check("only the item after the interruption has a fixed number (a line added in Writer renumbers the rest)",
      xml.count("start-value") == 1, xml.count("start-value"))
caret(te, 2); QTest.keyClick(te, K.Key_Backspace)
same("two lines' numbers taken off", te, [1, None, None, 2])
te = note(S.ListLowerAlpha); caret(te, 2); QTest.keyClick(te, K.Key_Backspace)
same("letters", te, [1, 2, None, 3])
te = note(S.ListDisc); caret(te, 2); QTest.keyClick(te, K.Key_Backspace)
same("bullets", te, [None] * 4)

te = note(); caret(te, 1); QTest.keyClick(te, K.Key_Tab)
same("a sub-list", te)
te = note(words=("one", "two", "three", "four", "five"))
for line in (1, 3): caret(te, line); QTest.keyClick(te, K.Key_Tab)
same("two sub-lists", te)

te = note(); caret(te, 1, end=True)
QTest.keyClick(te, K.Key_Return); QTest.keyClick(te, K.Key_Return)
m = QMimeData(); m.setHtml("<table border=1><tr><td>c1</td><td><ol><li>in a cell</li><li>and more</li></ol></td></tr></table>")
te.insertFromMimeData(m)
s = shown(te)
check("a table in the list: the numbers go on on screen", [n for n, t in s if t in ("three", "four")] == [3, 4], s)
same("a table in the list", te)

print("FAIL" if fails else "ALL PASS"); sys.stdout.flush(); os._exit(1 if fails else 0)
