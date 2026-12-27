"""Guard (review 2026-12 O-111): a web heading that comes FIRST in a paste keeps
its size too.

Qt joins a paste's first line to the line at the caret, and the heading's level
was lost with its line: on an empty line under some text a copied title came in
bold but small. Only the pasted text gets the size, not what the line had.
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

def blocks(te):
    d = te.document(); return [d.findBlockByNumber(i) for i in range(d.blockCount())]
def line(te, word): return next(b for b in blocks(te) if word in b.text())
def caret(te, word, at=None):
    b = line(te, word); p = b.position() + (b.length() - 1 if at is None else at); select(te, p, p)
def fonts(b):
    out, it = [], b.begin()
    while not it.atEnd():
        f = it.fragment(); it += 1; out.append((f.text(), (f.charFormat().fontFamilies() or [""])[0]))
    return out

def sizes(te): return [[(t, s) for t, s in runs] for runs in ([(f.text(), f.charFormat().fontPointSize()) for f in frags(b)] for b in blocks(te))]
def frags(b):
    out, it = [], b.begin()
    while not it.atEnd(): out.append(it.fragment()); it += 1
    return out
def size_of(te, word): return next(f.charFormat().fontPointSize() for b in blocks(te) for f in frags(b) if word in f.text())
def items(*w):
    n, te = new(); n._fmt_bullet(QTextListFormat.Style.ListDisc)
    for i, t in enumerate(w):
        if i: key(te, K.Key_Return)
        typ(te, t)
    return n, te

first = new(); paste(first[1], "<h1>Naslov</h1>"); H1 = size_of(first[1], "Naslov")
second = new(); paste(second[1], "<h2>Naslov</h2>"); H2 = size_of(second[1], "Naslov")
check("in an empty note a heading has its size (as before)", H1 > H2 > 13, (H1, H2))
def line_under(): n, te = new("iznad"); key(te, K.Key_Return); return n, te
def text_end(): return new("tekst")
def text_middle(): n, te = new("tekst"); select(te, 2, 2); return n, te
def over_word(): n, te = new("jedan dva"); select(te, 0, 5); return n, te
def item_end(): n, te = items("jedan", "dva"); return n, te
def item_empty(): n, te = items("jedan"); key(te, K.Key_Return); return n, te
def item_start(): n, te = items("jedan", "dva"); caret(te, "dva", 0); return n, te
def check_row(): n, te = new("stavka"); te.toggle_checklist(); pump(); caret(te, "stavka"); return n, te
def check_empty(): n, te = new("a"); te.toggle_checklist(); pump(); caret(te, "a"); key(te, K.Key_Return); return n, te
def cell():
    n, te = new(); paste(te, "<table><tr><td>c</td><td>z</td></tr></table>"); caret(te, "c"); return n, te
PLACES = [line_under, text_end, text_middle, over_word, item_end, item_empty, item_start, check_row, check_empty, cell]
def own(te):
    """Sizes of everything that is not the heading and not the pasted rest."""
    return {f.charFormat().fontPointSize() or 13.0 for b in blocks(te) for f in frags(b) if "Naslov" not in f.text() and f.text()[:1] not in "\u2610\u2611"}
for place in PLACES:
    for h, want in (("<h1>Naslov</h1>", H1), ("<h2>Naslov</h2><p>kraj</p>", H2), ("<div><h1><b>Naslov</b></h1><p>kraj</p></div>", H1),
                    ("<html><body><!--StartFragment--><h1 style='color:red'>Naslov</h1><!--EndFragment--></body></html>", H1)):
        n, te = place(); was = te.toPlainText(); paste(te, h); name = f"{place.__name__}, {h[:34]}"
        check(name + ": the heading's size", size_of(te, "Naslov") == want, sizes(te))
        check(name + ": nothing else grows", own(te) <= {13.0}, sizes(te))
        check(name + ": no heading level is left", all(b.blockFormat().headingLevel() == 0 for b in blocks(te)))
        if h == "<h1>Naslov</h1>":
            back = again(n); check(name + ": the same after a restart", size_of(back, "Naslov") == want, sizes(back))
        key(te, K.Key_Z, CT); check(name + ": one Ctrl+Z", te.toPlainText() == was, te.toPlainText())
n, te = line_under(); paste(te, "<h1>Naslov</h1>"); typ(te, "x")
n2, t2 = first; typ(t2, "x")
check("typing goes on as after a heading in an empty note", size_of(te, "x") == size_of(t2, "x"), (sizes(te), sizes(t2)))
n, te = line_under(); paste(te, "<p>obican</p><h1>Naslov</h1>"); check("an ordinary first line stays ordinary", (size_of(te, "obican") or 13) == 13 and size_of(te, "Naslov") == H1, sizes(te))
n, te = line_under(); paste(te, '<h1><a href="https://e.org/x">Naslov</a></h1>'); check("a heading that is a link", size_of(te, "Naslov") == H1 and te._href_right(line(te, "Naslov").position()) == "https://e.org/x", sizes(te))
n, te = line_under(); paste(te, "<h1>Naslov</h1>", text="Naslov", mods=CT | SH); check("pasted as plain text: no size", (size_of(te, "Naslov") or 13) == 13, sizes(te))

for h in ("<h1></h1>", "<h1> </h1><p></p>"):
    n, te = text_end(); paste(te, h, text=" "); check(f"an empty heading {h} leaves the line alone", all(b.blockFormat().headingLevel() == 0 for b in blocks(te)) and own(again(n)) <= {13.0}, sizes(te))

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAIL'}")
sys.stdout.flush(); os._exit(1 if fails else 0)
