"""Guard (review 2026-12 O-120, O-121): "1." takes a colour, U and "Default colour", B, I, S and a font as "2." and "3." do, also in the note's first line — and Ctrl+Z / Ctrl+Y take it along.

A number is drawn in its line's own format, which hangs on the line break in FRONT of the line. The
note's first line has none, so Ctrl+A + a colour left its "1." dark; and Qt keeps that line's own
format out of Ctrl+Z, so a number coloured there would have stayed so. Written alone, that format also
makes Qt drop the line's layout: the whole first line went blank.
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

RED, BLUE = "#e53935", "#1565c0"
S = QTextListFormat.Style
def rows(te):
    out, b = [], te.document().begin()
    while b.isValid(): out.append(b); b = b.next()
    return out
def own(b):
    f = b.charFormat()
    return (f.foreground().color().name() if f.foreground().style() != Qt.BrushStyle.NoBrush else None, f.fontUnderline())
def owns(te): return [own(b) for b in rows(te)]
def state(te):
    """Every letter's colour and underline, every line's own, and whether the line is laid out (drawn) at all."""
    out = []
    for b in rows(te):
        it, r = b.begin(), []
        while not it.atEnd():
            f = it.fragment().charFormat()
            r.append((it.fragment().text(), f.foreground().color().name() if f.foreground().style() != Qt.BrushStyle.NoBrush else None, f.fontUnderline())); it += 1
        out.append((own(b), r, b.layout().lineCount() > 0))
    return out
def every(te): key(te, K.Key_A, CT)
def colour(n, c): n._apply_text_color(c); pump()
def default(n): n._apply_default_text_color(); pump()
def undo(te): key(te, K.Key_Z, CT)
def redo(te): key(te, K.Key_Y, CT)
def numbered(*items, style=S.ListDecimal):
    n, te = new(); n._fmt_bullet(style); pump()
    for i, t in enumerate(items):
        if i: key(te, K.Key_Return)
        typ(te, t)
    return n, te
THREE = ("one", "two", "three")
def reds(te):
    """The number's colour as drawn, line by line: True = red, False = dark, None = nothing there."""
    te.clearFocus(); pump(); im = te.viewport().grab().toImage(); out = []
    for b in rows(te):
        c = QTextCursor(b); r = te.cursorRect(c); s = im.devicePixelRatio()
        dots = [im.pixelColor(x, y) for x in range(0, int((r.left() - 1) * s)) for y in range(int(r.top() * s), int(r.bottom() * s))]
        dark = sum(1 for q in dots if q.lightness() < 110)
        red_ = sum(1 for q in dots if q.red() - q.green() > 90 and q.red() - q.blue() > 60)
        out.append(True if red_ > 3 else False if dark > 3 else None)
    return out

print("── the first number goes with the others ──", flush=True)
n, te = numbered(*THREE); plain = state(te); every(te); colour(n, RED); red = state(te)
check("Ctrl+A + red: all three", owns(te) == [(RED, False)] * 3, owns(te))
c = te.textCursor(); c.clearSelection(); te.setTextCursor(c)
check("…and so they are drawn", reds(te) == [True] * 3, reds(te))
te.setFocus(); undo(te)
check("Ctrl+Z: all dark", state(te) == plain, state(te)); check("…and drawn so", reds(te) == [False] * 3, reds(te))
te.setFocus(); redo(te); check("Ctrl+Y: all red", state(te) == red, state(te))
check("…also in the saved note", owns(again(n)) == [(RED, False)] * 3, owns(again(n)))
every(te); default(n); check("Default colour: all dark", state(te) == plain, state(te))
undo(te); check("…Ctrl+Z: red", state(te) == red, state(te)); undo(te); check("…Ctrl+Z: dark", state(te) == plain, state(te))
redo(te); redo(te); check("…Ctrl+Y twice: Default colour again", state(te) == plain, state(te))
n, te = numbered(*THREE); before = state(te); every(te); n._fmt_underline(); pump()
check("U: all three", owns(te) == [(None, True)] * 3, owns(te)); undo(te); check("…Ctrl+Z", state(te) == before, state(te))
n, te = numbered("one"); every(te); colour(n, RED); check("a single item", owns(te) == [(RED, False)], owns(te))
n, te = numbered(*THREE, style=S.ListDisc); every(te); colour(n, RED); n._fmt_bullet(S.ListDecimal); pump()
check("bullets coloured, then numbered: all three", [o[0] for o in owns(te)] == [RED] * 3, owns(te))
n, te = numbered(*THREE); select(te, 0, rows(te)[1].position() + 1); colour(n, RED)
check("a selection from the first line into the second: both", [o[0] for o in owns(te)] == [RED, RED, None], owns(te))

print("── what it leaves alone ──", flush=True)
n, te = numbered(*THREE); select(te, 0, 3); colour(n, RED)
check("a word alone leaves its number, as in the other lines", owns(te) == [(None, False)] * 3, owns(te))
part = state(te); undo(te); redo(te); check("…after Ctrl+Z and Ctrl+Y too", state(te) == part, state(te))
n, te = numbered("one"); select(te, 0, 2); colour(n, RED); n._fmt_bold(); pump()
check("a part of the only item leaves its number", owns(te) == [(None, False)] and rows(te)[0].charFormat().fontWeight() <= 500, owns(te))
n, te = numbered(*THREE); select(te, 1, rows(te)[1].position() + 1); colour(n, RED)
check("a selection from inside the first word into the second line leaves 1.", [o[0] for o in owns(te)] == [None, RED, None], owns(te))
n, te = new("one"); key(te, K.Key_Return); typ(te, "two"); every(te); colour(n, RED)
check("a first line without a list has no format of its own", owns(te)[0] == (None, False), owns(te))
n = load('<ol><li><a href="https://e.org/">there</a> and</li><li>two</li></ol>'); n.show(); te = n.text_edit; te.setFocus(); pump()
was = owns(te)[0]; every(te); colour(n, RED); check("an item that starts with a link keeps its number", owns(te)[0] == was and owns(te)[1][0] == RED, (was, owns(te)))

print("── Ctrl+Z and Ctrl+Y through other changes ──", flush=True)
n, te = numbered(*THREE); s = [state(te)]
every(te); colour(n, RED); s.append(state(te)); colour(n, BLUE); s.append(state(te))      # no key between the two
key(te, K.Key_End, CT); typ(te, "x"); s.append(state(te))
every(te); n._fmt_bullet(None); pump(); s.append(state(te)); every(te); key(te, K.Key_Delete); s.append(state(te))
bad = []
for r in range(2):
    for i in (4, 3, 2, 1, 0):
        undo(te)
        if state(te) != s[i]: bad.append(("Z", r, i, state(te)))
    for i in (1, 2, 3, 4, 5):
        redo(te)
        if state(te) != s[i]: bad.append(("Y", r, i, state(te)))
check("red, blue, a letter, no list, all deleted: there and back twice", not bad, bad[:2])
n = load("<ol><li>one</li><li>two</li></ol>"); n.show(); te = n.text_edit; te.setFocus(); pump(); before = state(te)
every(te); colour(n, RED); red = state(te); undo(te); check("a note just opened: Ctrl+Z", state(te) == before, state(te))
redo(te); check("…Ctrl+Y", state(te) == red and owns(te) == [(RED, False)] * 2, state(te))
n, te = numbered(*THREE); every(te); colour(n, RED); te._menu_undo_redo(False); pump()
check("Undo in the menu", owns(te) == [(None, False)] * 3, owns(te)); te._menu_undo_redo(True); pump()
check("Redo in the menu", owns(te) == [(RED, False)] * 3, owns(te))
app._code_blocks = True
n, te = numbered("code", "two"); select(te, 0, 4); n._toggle_inline_code(); pump(); before = state(te)
every(te); colour(n, RED); check("an item that is all inline code is still drawn", all(l[2] for l in state(te)), state(te))
undo(te); check("an item that starts with inline code: Ctrl+Z", state(te) == before, state(te))
# a history taken back and gone on differently: the old states are not brought back
n, te = numbered(*THREE); every(te); colour(n, RED); every(te); colour(n, BLUE); undo(te); undo(te)
key(te, K.Key_End, CT); s = [state(te)]
for act in (n._fmt_bold, n._fmt_italic, n._fmt_bold, n._fmt_italic, n._fmt_bold, n._fmt_italic):
    te.selectAll(); act(); s.append(state(te))
bad = []
for i in range(len(s) - 2, -1, -1):
    te._menu_undo_redo(False)
    if owns(te)[0] != (None, False): bad.append((i, owns(te)))
check("after a new change the old red and blue stay gone", not bad, bad[:2])

print("── B, I, S and the font (O-121) ──", flush=True)
def look(f): return (f.fontWeight() > 500, f.fontItalic(), f.fontStrikeOut(), (f.fontFamilies() or [""])[0])
def looks(te):
    """Every line: its own look (the number's), its letters' and whether it is drawn."""
    out = []
    for b in rows(te):
        it, r = b.begin(), []
        while not it.atEnd(): r.append((it.fragment().text(), look(it.fragment().charFormat()))); it += 1
        out.append((look(b.charFormat()), r, b.layout().lineCount() > 0))
    return out
ACTIONS = (("B", lambda n: n.btn_bold.click(), lambda l: l[0]), ("I", lambda n: n.btn_italic.click(), lambda l: l[1]),
           ("S", lambda n: n.btn_strike.click(), lambda l: l[2]), ("font", lambda n: n._apply_font_family("Monospace"), lambda l: l[3] == "Monospace"))
for name, act, has in ACTIONS:
    n, te = numbered(*THREE); s0 = looks(te); every(te); act(n); pump(); s1 = looks(te)
    check(f"{name}: all three numbers", [has(l[0]) for l in s1] == [True] * 3, [l[0] for l in s1])
    saved = [has(look(b.charFormat())) for b in rows(again(n))]
    check(f"{name}: the three are alike in the saved note", len(set(saved)) == 1, saved)
    undo(te); check(f"{name}: Ctrl+Z", looks(te) == s0, looks(te)); redo(te); check(f"{name}: Ctrl+Y", looks(te) == s1, looks(te))
    if name != "font":
        every(te); act(n); pump(); check(f"{name} again: off on all three", not any(has(l[0]) for l in looks(te)), [l[0] for l in looks(te)])
        undo(te); undo(te); check(f"{name}: two Ctrl+Z", looks(te) == s0, looks(te))
    n, te = numbered(*THREE); select(te, 0, 3); act(n); pump()
    check(f"{name} on a word alone leaves its number", not has(looks(te)[0][0]), looks(te)[0])
    n = load('<ol><li><a href="https://e.org/">there</a> and</li><li><a href="https://e.org/">there</a> and</li></ol>'); n.show(); te = n.text_edit; te.setFocus(); pump()
    every(te); act(n); pump(); check(f"{name}: an item that starts with a link as the second one", has(looks(te)[0][0]) == has(looks(te)[1][0]) == True, looks(te))
    n, te = numbered(""); was = look(rows(te)[0].charFormat()); act(n); pump()
    check(f"{name} picked in an empty item (nothing selected) is for the typing only", look(rows(te)[0].charFormat()) == was, look(rows(te)[0].charFormat()))
    n, te = new("one"); key(te, K.Key_Return); typ(te, "two"); every(te); act(n); pump()
    check(f"{name}: a first line without a list", not has(looks(te)[0][0]), looks(te)[0])

n, te = numbered(*THREE); s = [looks(te)]; every(te)
for name, act, has in ACTIONS: act(n); pump(); s.append(looks(te))      # one after another from the toolbar, no key between
bad = []
for i in (3, 2, 1, 0):
    te._menu_undo_redo(False); pump()
    if looks(te) != s[i]: bad.append(("Z", i, looks(te)[0]))
for i in (1, 2, 3, 4):
    te._menu_undo_redo(True); pump()
    if looks(te) != s[i]: bad.append(("Y", i, looks(te)[0]))
check("all four in a row, back and forth", not bad, bad)

print(); print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
