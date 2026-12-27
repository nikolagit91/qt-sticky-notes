"""Guard (review 2026-12 K-260): the first letter typed is in the same font as the rest of the word.

A font picked on the toolbar, a paragraph from the web (it has no font of its own), End, Enter, "mama": the
"m" came out in the default font and "ama" in the picked one. After a caret key Qt resets the typing format
AFTER the signal on which the note's font is put there, so nothing put it back until a letter moved the caret.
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

def fonts(te):
    """The font of every piece of text in the caret's line, neighbours of one font joined."""
    out, it = [], te.textCursor().block().begin()
    while not it.atEnd():
        f = it.fragment(); it += 1; fam = (f.charFormat().fontFamilies() or [None])[0]
        if out and out[-1][1] == fam: out[-1][0] += f.text()
        else: out.append([f.text(), fam])
    return [tuple(x) for x in out]
def serif():
    n, te = new(); n._apply_font_family("DejaVu Serif"); return n, te

WEB = "<p>zalijepljeno</p>"
TABLE = "<table border=1><tr><td>A</td><td>B</td></tr></table>"
NO = M.NoModifier
WORD = [("mama", "DejaVu Serif")]

print("a line below a pasted paragraph:")
for name, k, m in (("End", K.Key_End, NO), ("Ctrl+End", K.Key_End, CT), ("Right", K.Key_Right, NO),
                   ("Down", K.Key_Down, NO), ("PgDown", K.Key_PageDown, NO)):
    n, te = serif(); paste(te, WEB); key(te, k, m); key(te, K.Key_Return); typ(te, "mama")
    check(f"{name}, Enter, a word", fonts(te) == WORD, fonts(te))
n, te = serif(); paste(te, WEB); key(te, K.Key_End); key(te, K.Key_Enter, M.KeypadModifier); typ(te, "mama")
check("End, Enter of the number pad, a word", fonts(te) == WORD, fonts(te))
n, te = serif(); paste(te, WEB); key(te, K.Key_Home); typ(te, "mama")
check("Home, a word: one font up to the pasted text", fonts(te)[0] == WORD[0], fonts(te))

print("the empty line below a pasted table:")
for name, keys in (("Ctrl+End", [(K.Key_End, CT)]), ("Down, Down", [(K.Key_Down, NO)] * 2)):
    n, te = serif(); paste(te, TABLE)
    for k, m in keys: key(te, k, m)
    typ(te, "mama"); check(f"{name}, a word", fonts(te) == WORD, fonts(te))

print("what was right stays so:")
n, te = serif(); typ(te, "tipkano"); key(te, K.Key_End); key(te, K.Key_Return); typ(te, "mama")
check("typed text, End, Enter", fonts(te) == WORD, fonts(te))
n, te = serif(); app._code_blocks = True; n._toggle_code_block(); typ(te, "ab"); key(te, K.Key_End); key(te, K.Key_Return); typ(te, "cd")
check("in a code block the letters stay monospace", fonts(te) == [("cd", "Monospace")], fonts(te))
n, te = serif(); n._toggle_inline_code(); typ(te, "kod"); key(te, K.Key_Left); typ(te, "x")
check("inside inline code too", fonts(te) == [("koxd", "Monospace")], fonts(te))
n, te = serif(); paste(te, WEB); key(te, K.Key_End); key(te, K.Key_Return); n.btn_bold.click(); typ(te, "ma")
f = te.textCursor().block().begin().fragment().charFormat()
check("bold picked on the new line stays", f.fontWeight() == 700 and fonts(te) == [("ma", "DejaVu Serif")], (f.fontWeight(), fonts(te)))
n, te = serif(); paste(te, WEB); before = te.toHtml(); steps = te.document().availableUndoSteps(); key(te, K.Key_End)
check("a caret key changes nothing in the note", te.toHtml() == before and te.document().availableUndoSteps() == steps)

print(); print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
