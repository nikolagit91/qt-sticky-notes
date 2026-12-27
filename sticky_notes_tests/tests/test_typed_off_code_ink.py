"""Guard (review 2026-12 K-207): what is typed in an ordinary line is never in the code colour.

The code colour is #ececec, light text for the dark box; on a yellow note it has a
contrast of 1.06, so typed text could not be seen (it showed after a restart).
(a) { } took a line out of code but left the colour in the LINE's own format (the
block char format): once its letters were gone, Qt typed with that format again —
and a line made from it with Enter did too. (b) A selection from the end of an
ordinary line into the code below, typed over: the first letter was fixed after
the edit, the next ones kept the code colour of the typing format.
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

INK = "#ececec"
def light(te):
    """Ordinary lines' text in the code colour — or the code font, as the
    first letter typed over a selection into code got (2026-12-20, GNOME)."""
    return [r for l, code, runs in look(te) if not code for r in runs if r[1] == INK or (r[2] == "Monospace" and not r[3])]
def typed(te, t):
    for ch in t: typ(te, ch)              # a letter at a time: the deferred fixes run between
def code_then(prefix_line=True):
    n, te = new("iznad" if prefix_line else "")
    if prefix_line: key(te, K.Key_Return)
    te.toggle_code_block(); pump(); typ(te, "b"); key(te, K.Key_Return); typ(te, "l")
    return n, te

# (a) { } takes a line out of code
for name, keys in (("Backspace", [K.Key_Backspace]), ("Left, Delete", [K.Key_Left, K.Key_Delete]),
                   ("Backspace, Enter", [K.Key_Backspace, K.Key_Return]),
                   ("Home, Enter, Up", [K.Key_Home, K.Key_Return, K.Key_Up])):
    n, te = code_then(); te.toggle_code_block(); pump()
    for k in keys: key(te, k)
    typed(te, "xy")
    check(f"un-coded line, {name}, typing: the text can be seen", not light(te), look(te))
n, te = code_then(); key(te, K.Key_Return); te.toggle_code_block(); pump()
key(te, K.Key_Up); key(te, K.Key_Down); typed(te, "xy")
check("an empty code line taken out of code, up and back, typing: seen", not light(te), look(te))
n, te = code_then(); te.toggle_code_block(); pump()
b = te.textCursor().block()
check("{ } leaves no code colour in the line's own format",
      not (b.charFormat().foreground().style() != Qt.BrushStyle.NoBrush
           and b.charFormat().foreground().color().name() == INK), b.charFormat().foreground().color().name())

# (b) typing over a selection from an ordinary line into the code
def over_edge():
    n, te = new("gore"); key(te, K.Key_Return); te.toggle_code_block(); pump(); typ(te, "kod"); return n, te
for name, keys in (("Shift+Up from the code's end", [(K.Key_Up, SH)]),
                   ("Shift+Left back to the line above", [(K.Key_Left, SH)] * 4),
                   ("from the line above's end, Shift+Down", [(K.Key_Up,), (K.Key_End,), (K.Key_Down, SH)])):
    n, te = over_edge()
    for k in keys: key(te, *k)
    typed(te, "rijec")
    check(f"selection into code, {name}, typed over: the word can be seen, in the note's font", not light(te), look(te))

# What stays as it was
n, te = code_then(); typed(te, "zz")
check("typing IN code still gets the code colour", all(r[1] == INK for r in look(te)[2][2]) and look(te)[2][1], look(te))
n, te = new("crveno"); select(te, 0, 6)
from PyQt6.QtGui import QTextCharFormat, QColor
f = QTextCharFormat(); f.setForeground(QColor("#c62828")); te.mergeCurrentCharFormat(f); pump()
key(te, K.Key_End); typed(te, "ab")
check("a colour of the user's own keeps going when typing on", look(te)[0][2] == [("crvenoab", "#c62828", "", False, 400, look(te)[0][2][0][5])], look(te))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
