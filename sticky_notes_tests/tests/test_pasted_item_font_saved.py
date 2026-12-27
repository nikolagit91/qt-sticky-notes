"""Guard (K-233, review 2026-12 pass 7 comb 12): text pasted into a list item keeps its
font after a restart.

Pasted text has no font of its own: it is drawn in the default one. The item's own format had
the note's font, Qt saved it as the style of the <li>, and the text took it from there.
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
                    c.background().style().value != 0, (c.font().weight(), c.font().underline(), c.font().strikeOut()), c.fontPointSize() or float(te.document().defaultFont().pointSize()))
            if runs and runs[-1][1:] == key_: runs[-1] = (runs[-1][0] + f.text(),) + key_
            else: runs.append((f.text(),) + key_)
        out.append((b.textList() is not None, te._is_code_block(b), runs)); b = b.next()
    return out

def same(name, n, te): check(name, look(again(n)) == look(te), (look(te), look(again(n))))
def item(text="prva"):
    n, te = new(text); bullets(te); te.moveCursor(QTextCursor.MoveOperation.End); pump(); return n, te

F = "Liberation Mono"
def chosen():
    n, te = new(); n._apply_font_family(F); return n, te

# plain text, web text; the first item, a later one, several lines, next to typed text
for what, k in (("plain text", dict(text="pasted")), ("web text", dict(html="<p>pasted</p>", text="pasted")),
                ("three lines", dict(text="a\nb\nc"))):
    for style in (QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListDecimal):
        n, te = chosen(); n._fmt_bullet(style); paste(te, **k); same(f"{what}, first item, {style.name}", n, te)
        n, te = chosen(); n._fmt_bullet(style); typ(te, "one"); key(te, K.Key_Return); paste(te, **k)
        same(f"{what}, second item, {style.name}", n, te)
        n, te = chosen(); n._fmt_bullet(style); typ(te, "one "); paste(te, **k); same(f"{what} after typed text, {style.name}", n, te)
n, te = chosen(); typ(te, "one"); key(te, K.Key_Return); paste(te, text="pasted"); n._fmt_bullet(QTextListFormat.Style.ListDisc)
same("pasted first, then made an item", n, te)
n, te = chosen(); n._fmt_bullet(QTextListFormat.Style.ListDisc); typ(te, "parent"); key(te, K.Key_Return); key(te, K.Key_Tab); paste(te, text="child")
same("in a sub-item", n, te)

# saving writes nothing into the note; a duplicate and a second restart look the same
n, te = chosen(); n._fmt_bullet(QTextListFormat.Style.ListDisc); paste(te, text="pasted")
html, steps, seen = te.toHtml(), te.document().availableUndoSteps(), look(te); n.get_data()
check("saving leaves the note as it was", (te.toHtml(), te.document().availableUndoSteps()) == (html, steps))
t = again(n); second = StickyNote(app, "z", {"id": "z", "content": t.saved_html(), "content_type": "html"}).text_edit
check("the same after a second restart", look(second) == seen, look(second))

# unchanged: a font the text HAS comes back, and such items need no copy of the note
n, te = chosen(); n._fmt_bullet(QTextListFormat.Style.ListDisc); typ(te, "typed"); key(te, K.Key_Return); typ(te, "more")
same("typed items", n, te)
check("their font is saved", all(r[2][0][2] == F for r in look(again(n))), look(again(n)))
check("no copy for them", te._item_formats_to_save(te.document()) == [])
n, te = new(); paste(te, text="a\nb"); te.selectAll(); n._fmt_bullet(QTextListFormat.Style.ListDisc); n._apply_font_family(F)
same("a font chosen after the paste", n, te)
check("…is saved too", all(r[2][0][2] == F for r in look(again(n))), look(again(n)))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
