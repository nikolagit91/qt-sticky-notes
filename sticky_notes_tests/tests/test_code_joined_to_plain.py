"""Guard (review 2026-12 K-199): code joined to an ordinary line stops looking like code.

Delete at the end of the line above a code block pulled the code up in its light
colour (#ececec, contrast 1.06 on a yellow note): the text was there and could
not be seen, after a restart too. The other way round was K-189.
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
                    c.background().style().value != 0, c.font().weight(), c.fontPointSize() or float(te.document().defaultFont().pointSize()))
            if runs and runs[-1][1:] == key_: runs[-1] = (runs[-1][0] + f.text(),) + key_
            else: runs.append((f.text(),) + key_)
        out.append((b.textList() is not None, te._is_code_block(b), runs)); b = b.next()
    return out

def start():
    n, te = new("obican"); key(te, K.Key_Return); te.toggle_code_block(); pump()
    typ(te, "kodjedan"); key(te, K.Key_Return); typ(te, "koddva"); return n, te
def plain_text(te, t): paste(te, None, t, CT | SH)
def bad(te):
    """Ordinary lines that hold text in the code colour or font."""
    return [r for l, code, runs in look(te) if not code for r in runs if r[1] == "#ececec" or (r[2] == "Monospace" and not r[3])]
def boxes(te):
    """Top and bottom room of each code line."""
    out, b = [], te.document().begin()
    while b.isValid():
        if te._is_code_block(b): out.append((b.blockFormat().topMargin(), b.blockFormat().bottomMargin()))
        b = b.next()
    return out
for name, a, b, do, want in (
        ("Delete at the end of the line above", 6, 6, lambda te: key(te, K.Key_Delete), "obicankodjedan\nkoddva"),
        ("Backspace at the start of the code", 7, 7, lambda te: key(te, K.Key_Backspace), "obicankodjedan\nkoddva"),
        ("a selection over the edge, Backspace", 4, 10, lambda te: key(te, K.Key_Backspace), "obicjedan\nkoddva"),
        ("…typed over", 4, 10, lambda te: typ(te, "X"), "obicXjedan\nkoddva"),
        ("…Enter", 4, 10, lambda te: key(te, K.Key_Return), "obic\njedan\nkoddva"),
        ("…cut", 4, 10, lambda te: key(te, K.Key_X, CT), "obicjedan\nkoddva"),
        ("…plain paste", 4, 10, lambda te: plain_text(te, "XY"), "obicXYjedan\nkoddva"),
        ("…plain paste of two lines", 4, 10, lambda te: plain_text(te, "X\nY"), "obicX\nYjedan\nkoddva"),
        ("…plain paste, as long as what it replaces", 4, 10, lambda te: plain_text(te, "X\nYZab"), "obicX\nYZabjedan\nkoddva")):
    n, te = start(); before = look(te); select(te, a, b); do(te)
    check(f"{name}: the text", te.toPlainText() == want, repr(te.toPlainText()))
    check("…looks like the rest of its line", not bad(te), bad(te))
    check("…the code left over keeps its look and its room",
          look(te)[-1][1] and look(te)[-1][2][0][1:3] == ("#ececec", "Monospace") and boxes(te) == [(11.0, 11.0)], (look(te)[-1], boxes(te)))
    check("…the same after a restart", not bad(again(n)) and again(n).toPlainText() == want, look(again(n)))
    key(te, K.Key_Z, CT)
    check("…one Ctrl+Z brings the code back", look(te) == before, look(te))
    key(te, K.Key_Y, CT)
    check("…and Ctrl+Y the joined line", te.toPlainText() == want and not bad(te), look(te))

OLD = ('<p>obican<span style=" font-family:\'Monospace\'; color:#ececec;">kod</span> <span style=" font-family:\'Monospace\';">biran font</span>'
       ' <span style=" color:#c62828;">crveno</span></p>')
te = load(OLD).text_edit
check("an old note: the invisible text is seen again", not [r for r in look(te)[0][2] if r[1] == "#ececec"], look(te))
check("…a font the user picked and a colour stay", any(r[0] == "biran font" and r[2] == "Monospace" for r in look(te)[0][2])
      and any(r[0] == "crveno" and r[1] == "#c62828" for r in look(te)[0][2]), look(te))
check("…and it is no undo step", not te.document().isUndoAvailable())
L = 'https://example.org/x'
n, te = new("obican"); key(te, K.Key_Return); paste(te, f'<p>a <a href="{L}">link</a></p>'); te.toggle_code_block(); pump()
select(te, 6, 6); key(te, K.Key_Delete)
check("a link in the joined code has the link colour at once", te.toPlainText() == "obicana link" and look(te)[0][2][-1][:2] == ("link", "#1a73e8"), look(te))
te = load(f'<p>a <a href="{L}"><span style=" font-family:\'Monospace\'; color:#ececec;">link</span></a></p>').text_edit
check("a link that came out of code has the link colour", look(te)[0][2][-1][1] == "#1a73e8", look(te))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
