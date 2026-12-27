"""Guard (K-236, review 2026-12 pass 7 comb 13): a list item comes back with its own line only,
under or through the text, not with both.

Enter in a struck item, S off, U on: the item's own format stayed struck. The text said "not
struck", but Qt writes only the line that IS there, so the text took the other one from the <li>
when the note was read back.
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


DISC, DEC = QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListDecimal
def lines(te):
    """(text, underlined?, struck?) as seen, in order."""
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; out.append((f.text(), f.charFormat().fontUnderline(), f.charFormat().fontStrikeOut()))
        b = b.next()
    return out
U, S = "_fmt_underline", "_fmt_strike"
def press(n, *which):
    for w in which: getattr(n, w)()
    pump()
for one, other in ((U, S), (S, U)):
    want = (other == U, other == S); way = "struck, then underlined" if other == U else "underlined, then struck"
    for style in (DISC, DEC):
        n, te = new(); n._fmt_bullet(style); press(n, one); typ(te, "one"); key(te, K.Key_Return); press(n, one, other); typ(te, "two")
        check(f"{way}, {style.name}: setup", lines(te)[-1] == ("two", *want), lines(te)); same(f"{way}, {style.name}", n, te)
    n, te = new(); n._fmt_bullet(DISC); press(n, one); typ(te, "one"); key(te, K.Key_Return); typ(te, "two")
    c = te.document().find("two"); select(te, c.selectionStart(), c.selectionEnd()); press(n, one, other)
    check(f"{way}, selected: setup", lines(te)[-1] == ("two", *want), lines(te)); same(f"{way}, selected", n, te)
    n, te = new(); n._fmt_bullet(DISC); press(n, one); typ(te, "one"); key(te, K.Key_Return); key(te, K.Key_Tab); press(n, one, other); typ(te, "two")
    same(f"{way}, in a sub-item", n, te)
    n, te = new(); n._fmt_bullet(DISC); press(n, one); typ(te, "one"); key(te, K.Key_Return); press(n, one); typ(te, "plain "); press(n, other); typ(te, "two")
    same(f"{way}, after plain text", n, te)
    # unchanged: a line the text has comes back; saving writes nothing into the note
    n, te = new(); n._fmt_bullet(DISC); press(n, one); typ(te, "one"); key(te, K.Key_Return); typ(te, "two"); same(f"{one}: both items have it", n, te)
    check(f"{one}: …and still do", lines(again(n)) == lines(te) and lines(te)[-1] == ("two", *want[::-1]), lines(again(n)))
    n, te = new(); n._fmt_bullet(DISC); press(n, one, other); typ(te, "one"); same("both lines wanted", n, te)
    check("…and both there", lines(again(n)) == [("one", True, True)], lines(again(n)))
    n, te = new(); n._fmt_bullet(DISC); press(n, one); typ(te, "one"); key(te, K.Key_Return); press(n, one, other); typ(te, "two")
    html, steps, seen = te.toHtml(), te.document().availableUndoSteps(), lines(te); n.get_data()
    check(f"{way}: saving leaves the note as it was", (te.toHtml(), te.document().availableUndoSteps()) == (html, steps))
    t = again(n); second = StickyNote(app, "z", {"id": "z", "content": t.saved_html(), "content_type": "html"}).text_edit
    check(f"{way}: the same after a second restart", lines(second) == seen, lines(second))

# a link in front of struck text
n, te = new(); n._fmt_bullet(DISC); paste(te, text="https://x.y"); typ(te, " milk")
c = te.document().find("milk"); select(te, c.selectionStart(), c.selectionEnd()); press(n, S); same("a link, then struck text", n, te)

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
