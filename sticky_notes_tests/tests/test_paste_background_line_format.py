"""Guard (K-234, review 2026-12 pass 7 comb 12): pasted lines with a background leave none on
the line itself.

The background was taken off the letters, but the first line's own format kept it. Qt types with
that format once the line is emptied, and a background marks inline code: the user's own text came
out as code (review 2026-12 O-116 was the same in a code block).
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

P = "color:#212121;font-family:Arial;font-size:16px;background-color:#ffffff"
WEB = {"two <p>": f'<p style="{P}">first par</p><p style="{P}">second</p>',
       "a <div>": f'<div style="{P}"><p>first par</p><p>second</p></div>',
       "yellow, no font": '<p style="background:#ff0">first par</p><p style="background:#ff0">second</p>',
       "a last empty line": f'<p style="{P}">first par</p><p style="{P}">second</p><p style="{P}"><br></p>'}
def word(te, w):
    c = te.document().find(w); return c.charFormat(), c.block()
def plain(te, w):
    f, b = word(te, w); return not te._is_inline_code(f) and not te._is_code_block(b) and "mono" not in "".join(f.fontFamilies() or []).lower()
def marks(te):
    out, b = [], te.document().begin()
    while b.isValid(): out.append(b.charFormat().background().style().value); b = b.next()
    return out
def clear(te, how):
    if how == "letter by letter":
        select(te, 9, 9)
        for _ in range(9): key(te, K.Key_Backspace)
        return
    select(te, 0, 9)
    key(te, *{"Delete": (K.Key_Delete,), "Backspace": (K.Key_Backspace,), "Ctrl+X": (K.Key_X, CT)}[how])

for what, html in WEB.items():
    for how in ("Delete", "Backspace", "Ctrl+X", "letter by letter"):
        n, te = new(); paste(te, html); check(f"{what}, {how}: setup", te.toPlainText().startswith("first par\nsecond"), te.toPlainText())
        clear(te, how); typ(te, "mine")
        check(f"{what}, {how}: my own text is plain", plain(te, "mine"), look(te))
        check(f"{what}, {how}: <> is off", not n.btn_inline_code.isChecked())
    n, te = new(); paste(te, html); check(f"{what}: no line keeps a background", not any(marks(te)), marks(te))
    seen = look(te); key(te, K.Key_Z, CT); check(f"{what}: one Ctrl+Z", te.toPlainText() == "", te.toPlainText())
    key(te, K.Key_Y, CT); check(f"{what}: Ctrl+Y", look(te) == seen, look(te))
    n, te = new("above"); key(te, K.Key_Return); paste(te, html); check(f"{what}: below a line", not any(marks(te)), marks(te))

# lines of inline code: a later line had the background AND the code font in its own format
for word_ in ("aaa", "bbb"):
    n, te = new(); paste(te, '<pre><code style="background:#eee">aaa\nbbb</code></pre>')
    f, b = word(te, word_); check(f"inline code in two lines, {word_}: setup", te._is_inline_code(f) and b.text() == word_, look(te))
    select(te, b.position(), b.position() + 3); key(te, K.Key_Delete); typ(te, "mine")
    check(f"inline code in two lines, {word_} emptied: my own text is plain", plain(te, "mine"), look(te))

# unchanged: pasted code is code, and stays it when its first line is emptied
n, te = new(); paste(te, '<pre style="background:#eee"><code>first par\nsecond</code></pre>')
check("a pasted <pre> is a code block", te._is_code_block(te.document().begin()))
select(te, 0, 9); key(te, K.Key_Delete); typ(te, "mine"); f, b = word(te, "mine")
check("…and typing in it too", te._is_code_block(b) and (f.fontFamilies() or [""])[0] == "Monospace")
n, te = new(); paste(te, '<p>a <code style="background:#eee">chip</code> b</p><p>second</p>')
check("a pasted inline code stays one", te._is_inline_code(word(te, "chip")[0]) and plain(te, "second"))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
