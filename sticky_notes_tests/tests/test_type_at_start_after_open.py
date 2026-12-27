"""Guard (K-242, review 2026-12): text typed at the very start of a just opened note looks like the
text it is typed into.

setHtml leaves an explicit EMPTY typing format on the editor's cursor, and a click where the cursor
already stands (the start) does not take it off: in a 24 pt bold note the first letter came out 13 pt,
thin, in the default font - and was saved so. The same right after Copy Note, without any click; and
there, on a checklist row, the letter also landed in FRONT of the box.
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
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
K, CT = Qt.Key, Qt.KeyboardModifier.ControlModifier
S = QTextListFormat.Style

def pump():
    for _ in range(5): app.processEvents()
def key(te, k, m=Qt.KeyboardModifier.NoModifier): QTest.keyClick(te, k, m); pump()
def typ(te, t): QTest.keyClicks(te, t); pump()
def new():
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    return n, n.text_edit
def again(n):
    """The note as the saved file gives it back, open and in use."""
    m = StickyNote(app, f"again{len(app.notes)}", json.loads(json.dumps(n.get_data())))
    app.notes[m.note_id] = m; m.show(); m.text_edit.setFocus(); pump()
    return m, m.text_edit
def click(te, pos):
    c = te.textCursor(); c.setPosition(pos)
    QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, pos=te.cursorRect(c).center()); pump()
def runs(te):
    """[(text, look)] of the first line: neighbours that look the same are one."""
    out, it = [], te.document().begin().begin()
    while not it.atEnd():
        f = it.fragment(); it += 1; c = f.charFormat()
        look = ((c.fontFamilies() or [te.document().defaultFont().family()])[0], c.fontPointSize() or 13, c.fontWeight(), c.fontItalic(), c.foreground().color().name())
        if out and out[-1][1] == look: out[-1] = (out[-1][0] + f.text(), look)
        else: out.append((f.text(), look))
    return out

def plain(n): pass
def big_bold_serif(n): n._apply_font_family("DejaVu Serif"); n._apply_font_size(24); n.btn_bold.click()
def red(n): n._apply_text_color("#e53935")
def bullet(n): n._fmt_bullet(S.ListDisc); n._apply_font_size(24)
def code(n): n.btn_code.click()
def box(n): n.btn_check.click(); n._apply_font_size(24)

for name, make in (("plain text", plain), ("24 pt bold DejaVu Serif", big_bold_serif), ("red text", red),
                   ("a bullet item, 24 pt", bullet), ("a code block", code), ("a checklist row, 24 pt", box)):
    n, te = new(); make(n); pump(); typ(te, "word")
    before = runs(te)
    want = [(t.replace("word", "Xword"), look) for t, look in before]
    m, mt = again(n)
    check(f"{name}: the note opens as it was saved", runs(mt) == before, runs(mt))
    check("  …and nothing is there to undo", not mt.document().isUndoAvailable())
    if make is not box:                       # a click there ticks the box
        click(mt, 0)
        if make is big_bold_serif:
            check("  …the toolbar shows that text", (m.font_size_label.text(), m.btn_bold.isChecked()) == ("24", True),
                  (m.font_size_label.text(), m.btn_bold.isChecked()))
        typ(mt, "X")
        check("  …first click at the start, a letter: like the text", runs(mt) == want, runs(mt))
        check("  …after the next restart too", runs(again(m)[1]) == want)
    known = set(app.notes); n._copy_note(); pump()
    d = next(x for i, x in app.notes.items() if i not in known).text_edit
    typ(d, "X")
    check("  …Copy Note, a letter: like the text", runs(d) == want, runs(d))
    key(d, K.Key_Z, CT)
    check("  …and one Ctrl+Z takes it back", runs(d) == before, runs(d))

# opening is no choice of font: the note keeps its own though the text begins in another
for name, make in (("plain text", plain), ("a checklist row", lambda n: n.btn_check.click())):
    n, te = new(); make(n); pump(); n._apply_font_family("DejaVu Serif"); typ(te, "one ")
    n._apply_font_family("Liberation Sans"); typ(te, "two")
    check(f"{name}: the note's own font is not the first word's", again(n)[0].get_data()["font_family"] == "Liberation Sans")

for old in list(app.notes.values()): app._close_note_widget(old)
print("ALL PASS" if not fails else f"FAILED: {len(fails)}"); sys.stdout.flush()
os._exit(1 if fails else 0)
