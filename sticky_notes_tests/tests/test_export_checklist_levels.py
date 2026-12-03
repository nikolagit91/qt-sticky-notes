"""Guard: exports keep a checklist's levels and write clean plain text.

Before (review 2026-11 pass 3, measured 2026-11-29):
- K-66 ODT: sub-items sat flush with their parent. A checklist level is the
  block INDENT (× the document's indent width, 22 px, on screen); Qt 6.4's ODF
  writer writes margin-left = margin + indent, i.e. the level as ONE pixel —
  levels 0/1/2 came out 7.5 / 8.25 / 9 pt.
- K-67 TXT: "[ ] podstavka" had no indent (bullet sub-lists were indented).
- K-71 TXT: a line break from pasted HTML (<br> → U+2028) and a no-break space
  went out raw; Qt's own toPlainText writes "\\n" and a space.
- K-73: the suggested file name started with the box: "☐ kupiti kruh.pdf".
"""
import sys, os, tempfile, atexit, shutil, zipfile, re
_SB = tempfile.mkdtemp(prefix="sn_ecl2_")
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
from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_LEFT_MARGIN
from sticky_notes import export

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
M = Qt.KeyboardModifier


def settle():
    for _ in range(3):
        QApplication.processEvents()


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); settle(); te.setFocus()
    return n, te


def press(te, k, mod=M.NoModifier):
    QTest.keyClick(te, k, mod); settle()


def typ(te, s):
    QTest.keyClicks(te, s); settle()


n, te = fresh(); doc = te.document()
n._toggle_checklist(); settle(); typ(te, "kupiti")
press(te, K.Key_Return); press(te, K.Key_Tab); typ(te, "podstavka")
press(te, K.Key_Return); press(te, K.Key_Tab); typ(te, "pod")
levels = [doc.findBlockByNumber(i).blockFormat().indent() for i in range(3)]
check("set-up: three checklist levels on screen", levels == [0, 1, 2], levels)

print("K-66: ODT keeps the levels")
odt = os.path.join(_SB, "n.odt")
export.to_odt(doc, odt)
xml = zipfile.ZipFile(odt).read("content.xml").decode("utf-8")
props = {name: dict(re.findall(r'fo:(margin-left|text-indent)="(-?[\d.]+)pt"', body))
         for name, body in re.findall(r'<style:style style:name="(p\d+)"[^>]*>\s*'
                                      r'(<style:paragraph-properties[^>]*?/?>)', xml)}
def box_column(word):
    """Where the row's BOX sits in the ODT: the row hangs (margin-left = box
    column + box width, text-indent = −box width — 2026-11-29)."""
    m = re.search(r'<text:p text:style-name="(p\d+)">(?:(?!</text:p>).)*?' + word + r'</', xml, re.S)
    if not m:
        return None
    pr = props.get(m.group(1), {})
    return float(pr.get("margin-left", "nan")) + float(pr.get("text-indent", "0"))
def hangs(word):
    m = re.search(r'<text:p text:style-name="(p\d+)">(?:(?!</text:p>).)*?' + word + r'</', xml, re.S)
    return m is not None and float(props.get(m.group(1), {}).get("text-indent", "0")) < 0
step = doc.indentWidth()
for lvl, word in enumerate(["kupiti", "podstavka", "pod"]):
    want = (CHECK_LEFT_MARGIN + lvl * step) * 72.0 / 96.0
    got = box_column(word)
    check(f"level {lvl} '{word}' box at {want:g}pt", got is not None and abs(got - want) < 0.01, got)
    check(f"level {lvl} '{word}' hangs (further lines under its text)", hangs(word))
check("the live note keeps its levels (only the clone changed)",
      [doc.findBlockByNumber(i).blockFormat().indent() for i in range(3)] == [0, 1, 2])

print("K-67: TXT keeps the levels")
lines = export.to_plain_text(doc).splitlines()
check("TXT levels indented like bullet sub-lists",
      lines == ["[ ] kupiti", "    [ ] podstavka", "        [ ] pod"], lines)

print("K-71: pasted <br> and no-break space in TXT")
n, te = fresh()
md = QMimeData(); md.setHtml("<p>prvi<br>drugi&nbsp;x</p>"); md.setText("prvi\ndrugi x")
QApplication.clipboard().setMimeData(md); settle(); press(te, K.Key_V, M.ControlModifier)
check("set-up: paste kept the line break inside one line",
      " " in te.document().begin().text(), repr(te.document().begin().text()))
check("TXT: line break → newline, no-break space → space",
      export.to_plain_text(te.document()) == "prvi\ndrugi x\n", repr(export.to_plain_text(te.document())))

print("K-76: a line break inside an item continues under the item's text")
from PyQt6.QtGui import QTextListFormat
n, te = fresh()
n._fmt_bullet(QTextListFormat.Style.ListDisc); settle()
typ(te, "b1"); press(te, K.Key_Return, M.ShiftModifier); typ(te, "dalje")
check("set-up: Shift+Enter kept 'dalje' inside the bullet item",
      te.document().blockCount() == 1 and " " in te.document().begin().text())
check("bullet: continuation under the text", export.to_plain_text(te.document()) == "● b1\n  dalje\n",
      repr(export.to_plain_text(te.document())))
press(te, K.Key_Return); press(te, K.Key_Tab); typ(te, "pod"); press(te, K.Key_Return, M.ShiftModifier); typ(te, "nast")
check("sub-item: continuation under ITS text",
      export.to_plain_text(te.document()) == "● b1\n  dalje\n    ● pod\n      nast\n",
      repr(export.to_plain_text(te.document())))
n, te = fresh()
n._fmt_bullet(QTextListFormat.Style.ListDisc); settle()
typ(te, "a"); press(te, K.Key_Return, M.ShiftModifier); press(te, K.Key_Return, M.ShiftModifier); typ(te, "b")
check("K-78: an empty continuation line has no trailing spaces",
      export.to_plain_text(te.document()) == "● a\n\n  b\n", repr(export.to_plain_text(te.document())))
n, te = fresh()
n._fmt_bullet(QTextListFormat.Style.ListDecimal); settle()
typ(te, "a"); press(te, K.Key_Return, M.ShiftModifier); typ(te, "x")
check("numbered: continuation under the text", export.to_plain_text(te.document()) == "1. a\n   x\n",
      repr(export.to_plain_text(te.document())))
n, te = fresh()
n._toggle_checklist(); settle()
md = QMimeData(); md.setHtml("prvi<br>drugi"); md.setText("prvi\ndrugi")
QApplication.clipboard().setMimeData(md); settle(); press(te, K.Key_V, M.ControlModifier)
first = te.document().begin().text()
check("set-up: a line break pasted inside a checklist item", first.startswith("☐") and " " in first,
      repr(first))
check("checklist: continuation under the text",
      export.to_plain_text(te.document()).startswith("[ ] prvi\n    drugi"),
      repr(export.to_plain_text(te.document())))

print("K-73: file name without the checklist box")
check("'☐ kupiti kruh' → 'kupiti kruh'", export.suggest_filename("☐ kupiti kruh\n") == "kupiti kruh",
      export.suggest_filename("☐ kupiti kruh\n"))
check("'☑ gotovo' → 'gotovo'", export.suggest_filename("☑ gotovo") == "gotovo")
check("box without its space", export.suggest_filename("☐kruh") == "kruh")
check("an empty item is skipped like an empty line", export.suggest_filename("☐ \nx") == "x")
check("plain title unchanged", export.suggest_filename("Popis za ducan") == "Popis za ducan")

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
