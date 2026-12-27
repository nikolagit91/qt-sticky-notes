"""Guard (review 2026-12 O-104): an emoji pasted alone takes the note's size, not the page's.

Web text is mostly 16 px = 12 pt. An emoji copied from a comment brought that into
a 13 pt note: what was typed after it, the next item and — first in a checklist
row — the box all came out at 12. Other pasted text keeps its own look.
"""
import sys, os, time, json, tempfile, atexit, shutil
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
from sticky_notes import widgets as W
G, P = "\U0001F600", "\U0001F389"
FAMILY = "\U0001F468\u200d\U0001F469\u200d\U0001F467"
def web(x, px=16, extra=""): return (f'<meta charset="utf-8"><span style="color: rgb(15, 15, 15); font-family: Roboto, Arial, sans-serif; font-size: {px}px;'
                                     f' {extra}background-color: rgb(255, 255, 255); display: inline !important;">{x}</span>')
def img(alt): return f'<img alt="{alt}" src="https://example.invalid/e.png" width="20">'
def sizes(te, line=0):
    b = te.document().findBlockByNumber(line); out, it = set(), b.begin()
    while not it.atEnd():
        f = it.fragment().charFormat(); it += 1; out.add(f.fontPointSize() or te.document().defaultFont().pointSizeF())
    return out
def box(te, line=0): return round(te._ink_hl.box_display_format(te.document().findBlockByNumber(line)).fontPointSize() / W.CHECK_BOX_DRAW_SCALE, 1)
n, te = new("a"); SIZE = sizes(te).pop()

for name, html, text in (("text", web(G), G), ("a picture", web(img(G)), G), ("two, with a space", web(G + " " + P), G + " " + P), ("text and a picture", web(G + img(P)), G + P),
                         ("a family", web(FAMILY), FAMILY), ("small print", web(G, 11), G), ("a big bold one", web(G, 40, "font-weight: 700; "), G), ("in a paragraph", f"<p style='font-size:16px'>{G}</p>", G)):
    for where, pos in (("an empty row", None), ("the start of a row", 0), ("the middle", 3), ("the end", 7)):
        n, te = new(); te.toggle_checklist(); pump(); t0 = "" if pos is None else "mlijeko"; pos = pos or 0
        if t0: typ(te, t0)
        select(te, 2 + pos, 2 + pos); paste(te, html, text)
        want = "\u2610 " + t0[:pos] + text + t0[pos:]
        check(f"{name}, into {where}", te.toPlainText() == want and sizes(te) == {SIZE} and box(te) == SIZE, (te.toPlainText(), sizes(te), box(te)))
        bold = te.textCursor().charFormat().font().bold(); typ(te, "xy"); key(te, K.Key_Return); typ(te, "novi")
        check("…typing and the next row go on in the note's size", sizes(te) == {SIZE} and sizes(te, 1) == {SIZE} and box(te, 1) == SIZE and not bold, (sizes(te), sizes(te, 1), bold))
n, te = new("prije "); paste(te, web(G), G); te.undo(); pump(); check("one Ctrl+Z takes it back", te.toPlainText() == "prije ", te.toPlainText())
n, te = new("staro"); te.selectAll(); paste(te, web(G), G); check("over a selection", te.toPlainText() == G and sizes(te) == {SIZE}, te.toPlainText())
n, te = new(); paste(te, web(G), None); check("HTML alone, no plain text with it", te.toPlainText() == G and sizes(te) == {SIZE}, (te.toPlainText(), sizes(te)))

# Everything else keeps the look it came with.
for name, html, text in (("a word", web("web"), "web"), ("an emoji in a sentence", web(G + " super"), G + " super"), ("a number", web("5"), "5")):
    n, te = new(); paste(te, html, text); check(f"{name} keeps its size", te.toPlainText() == text and sizes(te) == {12.0}, (te.toPlainText(), sizes(te)))
n, te = new(); paste(te, f'<a href="https://example.org/x">{G}</a>', G); check("an emoji that is a link stays a link", te._link_run(0) == (0, 2), te._link_run(0))
n, te = new(); paste(te, f"<ul><li>{G}</li><li>{P}</li></ul>", G + "\n" + P); check("list items stay items", sum(te.document().findBlockByNumber(i).textList() is not None for i in range(te.document().blockCount())) == 2, te.toHtml()[-400:])
n, te = new(); te.insertPlainText(G); te.selectAll(); n._apply_font_size(30, te.textCursor()); pump(); te.selectAll(); key(te, K.Key_C, CT); m, t2 = new(); key(t2, K.Key_V, CT)
check("a big emoji copied from a note stays big", t2.toPlainText() == G and sizes(t2) == {30.0}, (t2.toPlainText(), sizes(t2)))
n, te = new(); paste(te, f"<ul><li>{G}</li></ul>", G); check("a single list item stays an item", te.document().begin().textList() is not None and te.toPlainText() == G, te.toPlainText())
n, te = new(); paste(te, f"<p>{G}</p><p>{P}</p>", G + "\n" + P); check("two paragraphs stay two lines", te.toPlainText().split() == [G, P] and "\n" in te.toPlainText(), repr(te.toPlainText()))
n, te = new("vazno"); te.selectAll(); paste(te, web(img("Mapa")), "Mapa"); check("a picture alone still does nothing", te.toPlainText() == "vazno", te.toPlainText())
t = time.monotonic(); n, te = new(); paste(te, web("\U0001F3FD" * 60 + "x"), "x"); check("a long row of skin tones is no trap", time.monotonic() - t < 5, time.monotonic() - t)

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
