"""Guard (K-235, review 2026-12 pass 7 comb 13): text typed where the first pasted line was
has the size the box shows.

Pixel sizes and Qt's heading size modifier were taken off the letters, but the first line's own
format kept them. Qt types with that format once the line is emptied: after a heading the text
was drawn twice as big while the box said 13 and ▲▼ did nothing; after a pixel-sized line the box
said 13 for any size after a restart, and ▲ made the text smaller (same place as K-234).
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
from PyQt6.QtGui import QTextCursor, QTextListFormat, QTextFormat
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
                    c.background().style().value != 0, (c.font().weight(), c.font().underline(), c.font().strikeOut()), c.fontPointSize() or float(te.document().defaultFont().pointSize()))
            if runs and runs[-1][1:] == key_: runs[-1] = (runs[-1][0] + f.text(),) + key_
            else: runs.append((f.text(),) + key_)
        out.append((b.textList() is not None, te._is_code_block(b), runs)); b = b.next()
    return out

def same(name, n, te): check(name, look(again(n)) == look(te), (look(te), look(again(n))))
def item(text="prva"):
    n, te = new(text); bullets(te); te.moveCursor(QTextCursor.MoveOperation.End); pump(); return n, te


WEB = {"h1": "<h1>first</h1><p>second</p>", "h2": "<h2>first</h2><p>second</p>", "h3": "<h3>first</h3><p>second</p>",
       "h1 with a size": "<h1 style='font-size:28px'>first</h1><p style='font-size:16px'>second</p>",
       "p 16px": "<p style='font-size:16px'>first</p><p style='font-size:16px'>second</p>",
       "p 24px": "<p style='font-size:24px'>first</p><p style='font-size:24px'>second</p>",
       "font-size: large": "<p style='font-size:large'>first</p><p>second</p>",
       "a list, 24px": "<ul style='font-size:24px'><li>first</li><li>second</li></ul>",
       "a table": "<p style='font-size:24px'>first</p><table><tr><td>a</td><td>b</td></tr></table>"}
PT = {"h1 with a size": 21, "p 16px": 12, "p 24px": 18, "a list, 24px": 18, "a table": 18}
def find(te, w):
    c = te.document().find(w); assert c.hasSelection(), (w, te.toPlainText()); return c
def drawn(te, w):
    te.document().documentLayout().documentSize(); lay = find(te, w).block().layout()
    return lay.lineAt(0).height() if lay.lineCount() else None
def box(n, te, w):
    e = find(te, w).selectionEnd(); select(te, 0, 0); select(te, e, e); return int(n.font_size_label.text())
def typed_height(pt):
    n, te = new(); n._apply_font_size(pt); typ(te, "mine"); return drawn(te, "mine")
def left(te):
    """Which lines still carry a pixel size or a heading's modifier."""
    P = QTextFormat.Property; out, b = [], te.document().begin()
    while b.isValid():
        f = b.charFormat(); out.append(f.hasProperty(P.FontPixelSize) or f.hasProperty(P.FontSizeAdjustment)); b = b.next()
    return out
def clear(te, how):
    if how == "letter by letter":
        select(te, 5, 5)
        for _ in range(5): key(te, K.Key_Backspace)
        return
    select(te, 0, 5); key(te, *{"Delete": (K.Key_Delete,), "Ctrl+X": (K.Key_X, CT)}[how])

for what, html in WEB.items():
    pt = PT.get(what, 13)
    for how in ("Delete", "Ctrl+X", "letter by letter"):
        n, te = new(); paste(te, html); check(f"{what}, {how}: setup", te.toPlainText().startswith("first\n"), te.toPlainText())
        clear(te, how); typ(te, "mine"); name = f"{what}, {how}"
        check(f"{name}: the box", box(n, te, "mine") == pt, (box(n, te, "mine"), pt))
        check(f"{name}: drawn in that size", drawn(te, "mine") == typed_height(pt), (drawn(te, "mine"), typed_height(pt)))
        t = StickyNote(app, "again", json.loads(json.dumps(n.get_data())))
        t.show(); pump()                  # laid out, or its lines have no height
        check(f"{name}: the same after a restart", (box(t, t.text_edit, "mine"), drawn(t.text_edit, "mine")) == (pt, drawn(te, "mine")),
              (box(t, t.text_edit, "mine"), drawn(t.text_edit, "mine")))
        for m, e, step in ((n, te, 1), (t, t.text_edit, 1), (n, te, -1)):
            was = drawn(e, "mine"); c = find(e, "mine"); select(e, c.selectionStart(), c.selectionEnd())
            for _ in range(3): m._change_font_size(step)
            check(f"{name}: {'▲▲▲' if step > 0 else '▼▼▼'} is seen", (drawn(e, "mine") - was) * step > 0, (was, drawn(e, "mine")))
    n, te = new(); paste(te, html); check(f"{what}: nothing left on a line", not any(left(te)), left(te))
    seen = look(te); key(te, K.Key_Z, CT); check(f"{what}: one Ctrl+Z", te.toPlainText() == "", te.toPlainText())
    key(te, K.Key_Y, CT); check(f"{what}: Ctrl+Y", look(te) == seen, look(te))
    n, te = new("above"); key(te, K.Key_Return); paste(te, html); check(f"{what}: below a line", not any(left(te)), left(te))

# a size next to the modifier: Qt hid the pixel size, the letters kept both, and Qt drew the other after a restart
for what, html, pt in (("a heading in a list", "<ul><li><h2 style='font-size:24px'>first</h2></li></ul>", 20),
                       ("h4", "<h4 style='font-size:16px'>first</h4><p>x</p>", 13),
                       ("<big>", "<p><big style='font-size:28px'>first</big></p><p>x</p>", 21),
                       ("<small>", "<p><small style='font-size:12px'>first</small></p><p>x</p>", 9)):
    n, te = new(); paste(te, html); t = StickyNote(app, "again", json.loads(json.dumps(n.get_data()))); t.show(); pump()
    for m, when in ((n, "pasted"), (t, "after a restart")):
        e = m.text_edit
        check(f"{what}, {when}: box and size agree", (box(m, e, "first"), drawn(e, "first")) == (pt, typed_height(pt)), (box(m, e, "first"), drawn(e, "first"), typed_height(pt)))

# a dark page's colour: the first line's own is stored in its light look, as the letters' is
n, te = new(); paste(te, "<p style='color:#8ab4f8'>first</p><p style='color:#8ab4f8'>second</p>")
was = find(te, "first").charFormat().foreground().color().name()
select(te, 0, 5); key(te, K.Key_Delete); typ(te, "mine")
check("a dark page's colour", find(te, "mine").charFormat().foreground().color().name() == was == "#1565c0",
      find(te, "mine").charFormat().foreground().color().name())

# unchanged: the pasted text itself, and the line it is pasted into
n, te = new(); paste(te, WEB["h1"]); check("the heading stays big", box(n, te, "first") == 26 and drawn(te, "first") == typed_height(26), box(n, te, "first"))
n, te = new(); n._apply_font_size(20); typ(te, "own "); before = te.document().begin().charFormat()
paste(te, WEB["p 24px"]); check("the line pasted into keeps its own format", te.document().begin().charFormat() == before)

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
