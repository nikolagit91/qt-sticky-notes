"""Guard (review 2026-12 O-126, found by the user): the toolbar names the font of the text the caret is in.

Noto Serif picked, plain text pasted (it has no font of its own, so it is drawn in the note's default one):
a click into it left "Noto" on the button. The name changed only for text that has a font written in it.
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

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QPushButton, QFontDialog

DEFAULT, PICKED = "DejaVu Sans", "Noto Serif"
app._default_font_family = DEFAULT
def click(te, pos):
    c = te.textCursor(); c.setPosition(pos)
    QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, pos=te.cursorRect(c).center()); pump()
def shown(n): return n.btn_font_family.text()
def name(family): return family.split()[0][:6]
def pasted(html=None, text="Kopirani tekst", mods=CT):
    """Text pasted after a font was picked, "mama" typed below it."""
    n, te = new(); n._apply_font_family(PICKED); paste(te, html, text, mods)
    key(te, K.Key_End); key(te, K.Key_Return); typ(te, "mama"); return n, te
def marked(n):
    """The font the quick menu marks as the current one."""
    seen = []
    def look():
        d = [w for w in app.topLevelWidgets() if w.inherits("QDialog") and w.isVisible()][0]
        seen.extend(b.text() for b in d.findChildren(QPushButton) if b.property("current") == "true"); d.reject()
    QTimer.singleShot(100, look); n._open_font_picker(); return seen
def dialog_start(n):
    seen, old = [], QFontDialog.getFont
    QFontDialog.getFont = staticmethod(lambda start, *a, **k: (seen.append(start.family()), (start, False))[1])
    try: n._open_full_font_picker()
    finally: QFontDialog.getFont = old
    return seen[0]

print("text with no font of its own:")
for what, args in (("plain text", {}), ("Ctrl+Shift+V", {"mods": CT | SH}), ("a web paragraph", {"html": "<p>Kopirani tekst</p>"}),
                   ("a blank font name", {"html": "<p style=\"font-family:' '\">Kopirani tekst</p>"})):
    n, te = pasted(**args)
    check(f"{what}: the picked font while typing", shown(n) == name(PICKED), shown(n))
    click(te, 5); check(f"{what}: a click into it", shown(n) == name(DEFAULT), shown(n))
    click(te, 17); check(f"{what}: a click back into the typed word", shown(n) == name(PICKED), shown(n))
n, te = pasted(); key(te, K.Key_Up); check("the arrow up", shown(n) == name(DEFAULT), shown(n))
select(te, 2, 6); check("a selection in it", shown(n) == name(DEFAULT), shown(n))
select(te, 2, 17); check("a selection that starts in it", shown(n) == name(DEFAULT), shown(n))

print("the menus open at the font shown:")
n, te = pasted(); click(te, 5)
check("quick menu, pasted text", marked(n) == [DEFAULT], marked(n)); check("More fonts…, pasted text", dialog_start(n) == DEFAULT, dialog_start(n))
click(te, 17)
check("quick menu, typed word", marked(n) == [PICKED], marked(n)); check("More fonts…, typed word", dialog_start(n) == PICKED, dialog_start(n))

print("only the name changes:")
n, te = pasted(); html, steps, data = te.toHtml(), te.document().availableUndoSteps(), n.get_data(); click(te, 5)
check("nor the note nor its history", te.toHtml() == html and te.document().availableUndoSteps() == steps)
check("nor the font saved for the note", n.get_data()["font_family"] == data["font_family"] == PICKED, n.get_data()["font_family"])
key(te, K.Key_End, CT); key(te, K.Key_Return); check("an empty line below: the font to be typed", shown(n) == name(PICKED), shown(n))

print("where there is no text the picked font stays:")
n, te = new(); n._apply_font_family(PICKED); pump(); check("an empty note", shown(n) == name(PICKED), shown(n))
click(te, 0); check("…after a click", shown(n) == name(PICKED), shown(n))
n, te = new(); paste(te, None, "Kopirani tekst"); key(te, K.Key_End); n._apply_font_family(PICKED); pump()
check("a font picked right behind pasted text", shown(n) == name(PICKED), shown(n))
n._update_toolbar_state(); check("…and the button read again", shown(n) == name(PICKED), shown(n))
n, te = new(); n._apply_font_family(PICKED); paste(te, None, "a\n\nb"); key(te, K.Key_End); typ(te, "x"); select(te, 2, 3)
check("only an empty line selected", te.document().characterAt(2) == "\u2029" and shown(n) == name(PICKED), shown(n))
n, te = pasted(); click(te, 5); key(te, K.Key_A, CT); key(te, K.Key_Delete)
check("everything deleted", shown(n) == name(PICKED), shown(n)); typ(te, "x"); check("…and a letter typed", shown(n) == name(PICKED), shown(n))
n, te = new(); n._apply_font_family(PICKED); n._toggle_checklist(); pump(); n._update_toolbar_state()
check("an empty checklist item", shown(n) == name(PICKED), shown(n))
n, te = new(); paste(te, None, "Kopirani tekst"); n._toggle_checklist(); n._apply_font_family(PICKED); click(te, 7)
check("a pasted line made a checklist item: a click into its text", shown(n) == name(DEFAULT), shown(n))

print(); print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
