"""Code and checklist rows pasted into a line that already has text, and the
marker's size after a paste (review 2026-12 T47).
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

from PyQt6.QtCore import QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtWidgets import QApplication
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_HREF

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_block_enabled = True
n = app.create_new_note(); n.show(); te = n.text_edit; te.setFocus()
CODE = '<pre style="background-color:#eeeeee; font-family:monospace">k1\nk2</pre>'
def paste(html=None, text=None):
    m = QMimeData()
    if html is not None: m.setHtml(html)
    if text is not None: m.setText(text)
    te.insertFromMimeData(m); QApplication.processEvents()
def fresh(text="", caret=None, bullet=False):
    te.clear(); QApplication.processEvents()
    if bullet: n._fmt_bullet(QTextListFormat.Style.ListDisc)
    te.textCursor().insertText(text)
    if caret is not None:
        c = te.textCursor(); c.setPosition(caret); te.setTextCursor(c)
    QApplication.processEvents()
def lines():
    """(text, kind) per line; kind: code / bullet / box / ''."""
    out, b = [], te.document().begin()
    while b.isValid():
        kind = ("code" if te._is_code_block(b) else "box" if te._is_check_line(b.text())
                else "bullet" if b.textList() is not None else "")
        out.append((b.text().replace("\u00a0", " "), kind)); b = b.next()
    return out

fresh("prije poslije", 6); paste(html=CODE)
got = lines()
check("code into a filled line: each code line on its own, all of them code",
      [l for l in got if l[1] == "code"] == [("k1", "code"), ("k2", "code")], got)
check("…the line's text stays around it, not code", got[0] == ("prije ", "") and got[-1] == ("poslije", ""), got)
fresh("", bullet=True); paste(html=CODE)
got = lines()
check("code into an empty bullet: code, not a bullet", [l for l in got if l[1] == "code"] == [("k1", "code"), ("k2", "code")], got)

fresh(); paste(html=CODE)
check("code into an empty note: only the code lines, nothing around them", lines() == [("k1", "code"), ("k2", "code")], lines())

BOXES = '<p>☐ jedan</p><p>☐ dva</p>'
fresh("prije poslije", 6); paste(html=BOXES, text="☐ jedan\n☐ dva")
got = lines()
check("checklist rows into a filled line: rows of their own",
      [l for l in got if l[1] == "box"] == [("☐ jedan", "box"), ("☐ dva", "box")], got)
check("…the line's text stays around them", got[0][0].strip() == "prije" and got[-1][0].strip() == "poslije", got)

# A bullet and a checklist row copied from a note, into a filled item: no empty
# line is left above them (K-184 — K-140 covered only an ordinary empty line).
def copy_bullet_and_box():
    fresh("a", bullet=True)
    c = te.textCursor(); c.insertBlock(); te.setTextCursor(c)
    n._toggle_checklist(); te.textCursor().insertText("b"); QApplication.processEvents()
    check("setup: a bullet and a checklist row", lines() == [("a", "bullet"), ("☐ b", "box")], lines())
    te.selectAll(); return te.createMimeDataFromSelection()
PASTED = [("a", "bullet"), ("☐ b", "box")]
md = copy_bullet_and_box()
for text, caret, want in (("prije", 5, [("prije", "bullet"), *PASTED]),
                          ("prije poslije", 6, [("prije ", "bullet"), *PASTED, ("poslije", "bullet")]),
                          ("prije", 0, [*PASTED, ("prije", "bullet")]),
                          ("", 0, PASTED)):
    fresh(text, caret, bullet=True); te.insertFromMimeData(md); QApplication.processEvents()
    check(f"K-184: into the bullet „{text}” at {caret} → no empty line", lines() == want, lines())
    te.undo(); QApplication.processEvents()
    check("…one Ctrl+Z takes it back", lines() == [(text, "bullet")], lines())

# Inside inline code: text stays inline, but checklist rows are rows (K-61),
# also when the copied text only CONTAINS one further down.
fresh(); te.textCursor().insertText("kod")
c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
te.toggle_inline_code()
c = te.textCursor(); c.setPosition(2); te.setTextCursor(c)
check("setup: the caret is in inline code", te._is_inline_code(te.typed_format_at(te.textCursor())))
paste(text="naslov\n☐ stavka")
box = [te.document().findBlockByNumber(i) for i, (t, k) in enumerate(lines()) if k == "box"]
check("a copied text with a checklist row further down → a row whose box ticks",
      len(box) == 1 and box[0].begin().fragment().charFormat().anchorHref()
      == CHECK_HREF, lines())

# The bullet grows with the first letter pasted into it, only then (K-17).
def marker(i=0): return te.document().findBlockByNumber(i).charFormat().fontPointSize()
fresh("", bullet=True); paste(html='<span style="font-size:30pt">V</span>')
check("30pt text into an empty bullet → its marker is that size", marker() == 30, marker())
fresh("obično", bullet=True); te.set_marker_size(te.document().begin(), 21)
paste(html='<span style="font-size:30pt">V</span>')
check("30pt text BEHIND other text → the marker is left alone", marker() == 21, marker())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
