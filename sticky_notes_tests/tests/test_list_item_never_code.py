"""Guard (review 2026-12 K-200): a list item never turns into a code block.

Text of several lines pasted into inline code gave the new lines the inline
background on the LINE itself; Qt writes it into the item's <li> and reads it
back as the line's background — after a restart the item was a code block inside
the list (against K-33). A web list with a background on <li> did it at once.
"""
import sys, os, re, json, tempfile, atexit, shutil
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
                    c.background().style().value != 0, c.font().weight(), c.fontPointSize() or float(te.document().defaultFont().pointSize()))
            if runs and runs[-1][1:] == key_: runs[-1] = (runs[-1][0] + f.text(),) + key_
            else: runs.append((f.text(),) + key_)
        out.append((b.textList() is not None, te._is_code_block(b), runs)); b = b.next()
    return out

def rows(te): return [(l, c, "".join(r[0] for r in runs), bool(runs) and all(r[3] for r in runs)) for l, c, runs in look(te)]
for mods, how in ((CT, "Ctrl+V"), (CT | SH, "Ctrl+Shift+V")):
    for text, want in (("prvi\ndrugi", ["kodprvi", "drugi"]), ("prvi\n", ["kodprvi", ""]), ("a\nb\nc", ["koda", "b", "c"]), ("a\r\nb", ["koda", "b"])):
        n, te = new(); bullets(te); te.toggle_inline_code(); pump(); typ(te, "kod"); paste(te, None, text, mods)
        ok = [(True, False, t, bool(t)) for t in want]
        check(f"{how}, {text!r} into inline code in an item", rows(te) == ok, rows(te))
        check("…the same after a restart", rows(again(n)) == ok, rows(again(n)))
        check("…no line keeps the inline background", "background-color" not in "".join(re.findall(r'<li style="([^"]*)" style=', te.toHtml())), te.toHtml()[-500:])
        te.undo(); pump(); check("…one Ctrl+Z", te.toPlainText() == "kod", repr(te.toPlainText()))
n, te = new(); te.toggle_inline_code(); pump(); typ(te, "kod"); paste(te, None, "prvi\ndrugi")
check("on an ordinary line as before", [r[2:] for r in rows(te)] == [("kodprvi", True), ("drugi", True)], rows(te))

WEB = '<ul><li style="background:#eee;font-family:monospace">npm i</li><li>druga</li></ul>'
for name, t0, pos in (("an empty note", "", 0), ("the middle of a line", "tekst reda", 3)):
    n, te = new(t0); select(te, pos, pos); paste(te, WEB)
    check(f"a web list with a background on <li>, into {name}", not any(l and c for l, c, *_ in rows(te)) and "npm i" in te.toPlainText(), rows(te))
    check("…its item is inline code", any(r[2].endswith("npm i") and r[3] for r in rows(te)) or t0, rows(te))
    check("…after a restart too", rows(again(n)) == rows(te), rows(again(n)))
n, te = new(); paste(te, '<pre style="background:#eee">a\nb</pre>')
check("a code block outside a list stays one", [r[1] for r in rows(te)][:2] == [True, True], rows(te))

# A note an older build saved that way (the first style is the line's own).
LI = '<li style=" font-family:\'Monospace\'; background-color:transparent;" style=" margin-top:0px;">%s</li>'
EMPTY = (LI % "<br />").replace('"">', '">').replace(' margin-top:0px;', '-qt-paragraph-type:empty; margin-top:0px;')
m = load("<ul><li>prva</li>" + LI % "druga" + EMPTY + "</ul><p>iza</p>"); te = m.text_edit
check("an old note: the item is an item again, its inline code stays",
      rows(te) == [(True, False, "prva", False), (True, False, "druga", True), (True, False, "", False), (False, False, "iza", False)], rows(te))
select(te, 11, 11); typ(te, "novo"); check("…typing in the empty item is ordinary text", rows(te)[2] == (True, False, "novo", False), rows(te)); te.undo(); pump()
m = load("<ul><li>prva</li>" + LI % "druga" + EMPTY + "</ul><p>iza</p>"); te = m.text_edit
check("…its text has the note's ink", all(r[1] != "#ececec" for r in look(te)[1][2]), look(te))
check("…no undo step, and the same after a restart", not te.document().isUndoAvailable() and rows(again(m)) == rows(te), rows(again(m)))
te = load('<ul><li style=" margin-left:9px; background-color:transparent;"><span style=" font-family:\'Monospace\'; color:#ececec;">stari kod</span></li></ul>').text_edit
check("a code line in a list from long ago: inline code", rows(te) == [(True, False, "stari kod", True)] and look(te)[0][2][0][1] != "#ececec", look(te))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
