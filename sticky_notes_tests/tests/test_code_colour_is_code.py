"""Guard (K-146, user decision 2026-12-08: option A, inline code too): code is
always the code colour — a code block's light code ink, inline code the
note's own ink — like K-132 for the font.

Before (review 2026-12, pass 3 comb 3): the colour picker worked inside code.
In a code block the pick vanished at the next re-ink (note colour, theme —
also the automatic one — restart), which also WROTE the document (+3 Ctrl+Z
steps); inline code kept it. Now:
  * caret in code (block or inline) + a colour → nothing happens;
  * a selection over code → the code keeps its colour, the rest takes it,
    in one Ctrl+Z;
  * making inline code of coloured text drops the colour (a code block
    always did);
  * an old note with coloured code is fixed on load, with no undo step;
  * a checklist row's ink (explicit, faded when done) is the note's ink:
    left alone, so a re-ink writes nothing.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k146_")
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
def check(name, cond, info=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}" + (f"   {info}" if info and not cond else ""))
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QColor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(420, 300); n.show(); app.processEvents(); te.setFocus()
RED = "#e53935"

def settle():
    for _ in range(3):
        app.processEvents()

def fresh(text):
    te.clear(); settle()
    te.setCurrentCharFormat(QTextCharFormat())
    QTest.keyClicks(te, text); settle()

def select(a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)

def caret(p):
    c = te.textCursor(); c.setPosition(p); te.setTextCursor(c)

def fg(p, doc=None):
    """Colour of the char at p, or None when it has none of its own."""
    c = QTextCursor(doc or te.document()); c.setPosition(p + 1)
    f = c.charFormat()
    return None if f.foreground().style() == Qt.BrushStyle.NoBrush else f.foreground().color().name(QColor.NameFormat.HexArgb)

def code_fg():
    return QColor(te.code_fg_color).name(QColor.NameFormat.HexArgb)

def steps():
    return te.document().availableUndoSteps()

# ── code block ─────────────────────────────────────────────────────────────
fresh("print(x)"); n._toggle_code_block(); settle()
caret(3); s0, html0 = steps(), te.toHtml()
n._apply_text_color(RED); settle()
typing = te.currentCharFormat().foreground().color().name()
check("block, caret: the pick does nothing to the typing", typing != RED.lower(), typing)
check("block, caret: the document is untouched", te.toHtml() == html0 and steps() == s0, (steps(), s0))

select(0, 5); n._apply_text_color(RED); settle()
check("block, selection: the code keeps the code colour", fg(0) == code_fg() and fg(4) == code_fg(), (fg(0), code_fg()))
s1 = steps(); n._apply_ink(); settle()
check("block: re-ink adds no Ctrl+Z step", steps() == s1, (s1, steps()))

fresh("abc"); QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, "code"); settle()
n._toggle_code_block(); settle()
select(0, te.document().characterCount() - 1); html0 = te.toHtml()
n._apply_text_color(RED); settle()
check("plain + code selected: the plain text takes the colour", fg(1) == QColor(RED).name(QColor.NameFormat.HexArgb), fg(1))
check("plain + code selected: the code keeps the code colour", fg(5) == code_fg(), fg(5))
QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); settle()
check("plain + code selected: one Ctrl+Z gives the note back exactly", te.toHtml() == html0)
check("plain + code selected: Ctrl+Z gives the plain text back uncoloured", fg(1) is None, fg(1))

# ── inline code ────────────────────────────────────────────────────────────
fresh("a kod b"); select(2, 5); n._toggle_inline_code(); settle()
select(2, 5); n._apply_text_color(RED); settle()
check("inline, selection: no colour of its own", fg(3) is None, fg(3))
s1 = steps(); n._apply_ink(); settle()
check("inline: re-ink adds no Ctrl+Z step", steps() == s1, (s1, steps()))

select(0, 7); n._apply_text_color(RED); settle()
check("inline in a wider selection: the text around takes the colour",
      fg(0) == QColor(RED).name(QColor.NameFormat.HexArgb) and fg(6) == QColor(RED).name(QColor.NameFormat.HexArgb), (fg(0), fg(6)))
check("inline in a wider selection: the code keeps the ink", fg(3) is None, fg(3))

caret(4); s0, html0 = steps(), te.toHtml()
n._apply_text_color(RED); settle()
check("inline, caret: the pick does nothing", te.toHtml() == html0 and steps() == s0
      and te.currentCharFormat().foreground().style() == Qt.BrushStyle.NoBrush,
      te.currentCharFormat().foreground().color().name())

fresh("a kod b"); select(2, 5); n._apply_text_color(RED); settle()
select(2, 5); n._toggle_inline_code(); settle()
check("coloured text made inline code loses the colour", fg(3) is None, fg(3))
s1 = steps(); n._apply_ink(); settle()
check("…and a re-ink then writes nothing", steps() == s1, (s1, steps()))

fresh("a "); n._apply_text_color(RED); settle(); n._toggle_inline_code(); settle()
QTest.keyClicks(te, "z"); settle()
check("typing colour, then inline code on: typed code has no colour", fg(2) is None, fg(2))

# ── an old note: coloured code is fixed on load, without an undo step ─────
fresh("a kod b"); select(2, 5); n._toggle_inline_code(); settle()
f = QTextCharFormat(); f.setForeground(QColor(RED))
c = QTextCursor(te.document()); c.setPosition(2); c.setPosition(5, QTextCursor.MoveMode.KeepAnchor); c.mergeCharFormat(f)
check("(setup) the old note carries the colour", fg(3) == QColor(RED).name(QColor.NameFormat.HexArgb), fg(3))
m = StickyNote(app, data=n.get_data()); settle()
check("old note: coloured inline code loses it on load", fg(3, m.text_edit.document()) is None, fg(3, m.text_edit.document()))
check("old note: no Ctrl+Z step from the load", not m.text_edit.document().isUndoAvailable())
m.hide(); m.deleteLater()

# ── checklist rows: their ink is the note's ink ────────────────────────────
fresh("x kod"); te.toggle_checklist(); settle()
b = te.document().begin(); p = b.position() + 4
select(p, p + 3); n._toggle_inline_code(); settle()
own = fg(p + 1)
s1 = steps(); n._apply_ink(); settle()
check("☐ row inline code: re-ink adds no Ctrl+Z step", steps() == s1, (s1, steps(), own))
te.toggle_checkbox(b.position()); settle()
s1 = steps(); n._apply_ink(); settle()
check("☑ row inline code: re-ink adds no Ctrl+Z step", steps() == s1, (s1, steps()))
check("☑ row inline code stays faded", fg(p + 1) is not None and QColor(fg(p + 1)).alpha() < 255, fg(p + 1))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
