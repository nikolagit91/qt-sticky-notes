"""Guard (K-241, review 2026-12): an empty FIRST line keeps its bullet / number / code box.

When some list item's format has to be put right for the file, the note is saved from a copy
(export._copy_document) - and Qt's clone() leaves an empty first line plain, out of its list.
After a restart the note's first bullet was gone; ODT and PDF use the same copy.
"""
import sys, os, json, tempfile, atexit, shutil, zipfile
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
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
K, CT = Qt.Key, Qt.KeyboardModifier.ControlModifier
S = QTextListFormat.Style

def pump():
    for _ in range(5): app.processEvents()
def key(te, k, m=Qt.KeyboardModifier.NoModifier): QTest.keyClick(te, k, m); pump()
def typ(te, t): QTest.keyClicks(te, t); pump()
def new():
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def line(te): te.textCursor().insertBlock(); pump()      # Enter on an empty item would end the list
def big_item_with_sub(n, te):
    """An item in bigger letters, a plain sub-item under it: its format is put right on a copy."""
    typ(te, "big"); at = te.textCursor().position() - 3
    key(te, K.Key_Return); key(te, K.Key_Tab); typ(te, "sub")
    select(te, at, at + 3)
    for _ in range(4): n.btn_font_up.click()
    pump()
def look(doc, te):
    out, b = [], doc.begin()
    while b.isValid():
        l = b.textList()
        out.append((b.text(), (l.format().style(), l.format().indent(), l.itemNumber(b)) if l else None,
                    te._is_code_block(b), b.blockFormat().alignment(), b.charFormat().fontPointSize()))
        b = b.next()
    return out
def shape(te): return [x[:3] for x in look(te.document(), te)]
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data()))).text_edit

def bullets(n, te): n._fmt_bullet(S.ListDisc); line(te); big_item_with_sub(n, te)
def numbers(n, te): n._fmt_bullet(S.ListDecimal); line(te); big_item_with_sub(n, te)
def two_empty(n, te): n._fmt_bullet(S.ListDisc); line(te); line(te); big_item_with_sub(n, te)
def only_in_its_list(n, te):
    n._fmt_bullet(S.ListDisc); line(te); n._fmt_bullet(S.ListDisc); typ(te, "plain"); key(te, K.Key_Return)
    n._fmt_bullet(S.ListDecimal); big_item_with_sub(n, te)
def struck(n, te):
    n._fmt_bullet(S.ListDisc); line(te); n.btn_strike.click(); typ(te, "x"); key(te, K.Key_Return)
    key(te, K.Key_Tab); n.btn_strike.click(); typ(te, "sub")
def heading_undone(n, te):
    n._fmt_bullet(S.ListDisc); line(te); key(te, K.Key_Tab); typ(te, "sub")
    select(te, 0, 0); m = QMimeData(); m.setText("N"); m.setHtml("<h2>N</h2>")
    app.clipboard().setMimeData(m); key(te, K.Key_V, CT); key(te, K.Key_Z, CT)
def code(n, te):
    n.btn_code.click(); pump(); line(te); typ(te, "y"); line(te); n.btn_code.click(); pump()
    n._fmt_bullet(S.ListDisc); big_item_with_sub(n, te)
def plain_first(n, te): line(te); n._fmt_bullet(S.ListDisc); big_item_with_sub(n, te)

CASES = (("an empty bullet", bullets, 1), ("an empty number", numbers, 1), ("two empty bullets", two_empty, 1),
         ("an empty bullet, alone in its list", only_in_its_list, 1), ("an empty bullet, a struck item below", struck, 1),
         ("a heading pasted on it, then Ctrl+Z", heading_undone, 1), ("an empty line of code", code, 2),
         ("an empty plain line stays plain", plain_first, 0))
for name, make, kind in CASES:
    n, te = new(); make(n, te); te_doc = te.document()
    first = shape(te)[0]
    check(f"set-up: {name}", first[0] == "" and bool(first[1]) == (kind == 1) and first[2] == (kind == 2)
          and te._item_formats_to_save(te_doc), first)
    before, html = shape(te), te.toHtml()
    check("  …after a restart", shape(again(n)) == before, shape(again(n)))
    copy = export._copy_document(te_doc)
    check("  …in the copy ODT and PDF are made from", look(copy, te) == look(te_doc, te), look(copy, te))
    check("  …the note itself is not touched", te.toHtml() == html)

# the only list in the note (saved without a copy; exported from one)
n, te = new(); line(te); select(te, 0, 0); n._fmt_bullet(S.ListDisc); pump()
check("set-up: the only list is the empty first line", [bool(x[1]) for x in shape(te)] == [True, False], shape(te))
copy = export._copy_document(te.document())
check("  …in the copy ODT and PDF are made from", look(copy, te) == look(te.document(), te), look(copy, te))

# the file: the first item is there, numbering starts at it
n, te = new(); numbers(n, te)
path = os.path.join(_SB, "a.odt"); export.to_odt(te.document(), path)
xml = zipfile.ZipFile(path).read("content.xml").decode()
body = xml[xml.index("<office:text"):]
check("ODT: the empty item is the list's first", body.index("<text:list-item") < body.index("<text:p"), body[:300])

for old in list(app.notes.values()): app._close_note_widget(old)
print("ALL PASS" if not fails else f"FAILED: {len(fails)}"); sys.stdout.flush()
os._exit(1 if fails else 0)
