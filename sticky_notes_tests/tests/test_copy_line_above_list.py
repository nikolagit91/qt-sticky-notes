"""Guard (K-238, review 2026-12 pass 7 comb 15): a copy that starts in an ordinary line ABOVE a list
carries the list as it looks.

The list items were put right (as when saved) only in a copy that STARTS in an item; any other was
Qt's own, and a plain sub-item came out bold, red or underlined, like the item above it.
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
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data()))).text_edit

def lines(te):
    """(list level, text, bold, italic, underlined, struck, colour, size) as seen, in order."""
    out, b = [], te.document().begin()
    while b.isValid():
        level, it = b.textList().format().indent() if b.textList() else 0, b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat(); x = c.font()
            look = (x.bold(), x.italic(), x.underline(), x.strikeOut(),
                    c.foreground().color().name() if c.foreground().style() != Qt.BrushStyle.NoBrush else "", c.fontPointSize() or 13)
            if out and out[-1][0] == b.blockNumber() and out[-1][3:] == look: out[-1] = out[-1][:2] + (out[-1][2] + f.text(),) + look
            else: out.append((b.blockNumber(), level, f.text()) + look)
        b = b.next()
    return [l[1:] for l in out]
def copied(te):
    """Everything in the note copied into a new one."""
    key(te, K.Key_A, CT); key(te, K.Key_C, CT); _, to = new(); key(to, K.Key_V, CT); return to

DISC, DEC = QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListDecimal
TURN = {"bold": (lambda n: n._fmt_bold(),) * 2, "italic": (lambda n: n._fmt_italic(),) * 2,
        "underlined": (lambda n: n._fmt_underline(),) * 2, "struck": (lambda n: n._fmt_strike(),) * 2,
        "red": (lambda n: n._apply_text_color("#e53935"), lambda n: n._apply_default_text_color()),
        "big": (lambda n: n._apply_font_size(24), lambda n: n._apply_font_size(13))}
def start(above):
    n, te = new()
    if above == "box": n._toggle_checklist(); typ(te, "above")
    else: typ(te, "above")
    key(te, K.Key_Return)
    if above == "box": key(te, K.Key_Backspace)
    if above == "code":
        select(te, 0, 5); te.toggle_code_block(); c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c); pump()
    return n, te
def a_list(n, te, what, style=DISC):
    n._fmt_bullet(style); TURN[what][0](n); pump(); typ(te, "title"); key(te, K.Key_Return)
    TURN[what][1](n); pump(); typ(te, "text"); key(te, K.Key_Return); key(te, K.Key_Tab); typ(te, "sub")

def rest(te): return [l for l in lines(te) if l[1].strip(" \xa0\u2610")]
for what in TURN:
    for style in (DISC, DEC):
        n, te = start("line"); a_list(n, te, what, style); seen = rest(te)
        check(f"{what}, {style.name}: setup", [l[:2] for l in seen] == [(0, "above"), (1, "title"), (1, "text"), (2, "sub")] and seen[3][2:] == seen[0][2:], seen)
        check(f"{what}, {style.name}: copied from the line above", rest(copied(te)) == seen, rest(copied(te)))
for above in ("box", "code"):
    n, te = start(above); a_list(n, te, "bold"); seen = rest(te); to = copied(te)
    check(f"{above} above: setup", [l[0] for l in seen] == [0, 1, 1, 2], seen)
    check(f"{above} above: the list as it looks", rest(to)[1:] == seen[1:], (seen, rest(to)))
    check(f"{above} above: the {above} line too", (rest(to)[0], to._is_code_block(to.document().begin())) == (seen[0], above == "code"), rest(to))
# a list with something put in its middle: every item keeps its bullet and level (as in K-205)
SUB, FLAT = "<ul><li>p<ul><li>q</li></ul></li><li>r</li></ul>", "<ul><li>s</li><li>t</li></ul>"
for name, middle in (("a list", FLAT), ("a list with a sub-list", SUB)):
    n, te = start("line"); paste(te, SUB); key(te, K.Key_Tab); key(te, K.Key_Up); paste(te, middle)
    seen = [l[:2] for l in rest(te)]; to = [l[:2] for l in rest(copied(te))]
    check(f"{name} pasted into a sub-list: every level stays", to == seen and seen[-1] == (2, "r"), (seen, to))
# only a part of the line above, and the rest of the clipboard is Qt's own
n, te = start("line"); a_list(n, te, "bold"); seen = rest(te); select(te, 2, te.document().characterCount() - 1); key(te, K.Key_C, CT)
md = app.clipboard().mimeData()
check("from the middle of the line: plain text", md.text() == "ove\ntitle\ntext\nsub", repr(md.text()))
check("  …and text comes first (Qt's paste takes Markdown when that is first)", md.formats()[0] != "text/markdown", md.formats())
m, to = new("X"); key(to, K.Key_V, CT)
check("  …pasted behind text: goes on in that line", [l[1] for l in rest(to)] == ["Xove", "title", "text", "sub"] and rest(to)[1:] == seen[1:], rest(to))
html, steps = te.toHtml(), te.document().availableUndoSteps(); key(te, K.Key_C, CT)
check("copying leaves the note as it was", (te.toHtml(), te.document().availableUndoSteps()) == (html, steps))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
