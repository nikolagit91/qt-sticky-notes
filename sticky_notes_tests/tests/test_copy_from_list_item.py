"""Guard (K-140, user report 2026-12-08, user decision „A”): copying text out of
a bulleted / numbered item.

Before: Qt's copy of ANY part of a list item's text (even „va” out of „dva”)
carried the whole item — an empty block first, then the list item. Plain text
was '\\ndva'; pasted on an empty line it gave an empty line and then a new
bullet line. A ☐ row (not a Qt list) copied only the text.

Now:
  * a selection inside ONE item copies only its text (formatting kept), like a
    ☐ row — pasted on an empty line, that line holds the text;
  * a selection over several lines still carries the items, but pasted on an
    empty line they take that line (no empty line before them), and the plain
    text has no leading new line.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k140_")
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

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat, QFont
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(420, 400); n.show(); app.processEvents(); te.setFocus()

def settle():
    for _ in range(3):
        app.processEvents()

def build(style=QTextListFormat.Style.ListDisc):
    """•jedan •dva •tri | 'obican tekst' | '' (empty last line)"""
    te.clear(); settle()
    QTest.keyClicks(te, "jedan"); n._fmt_bullet(style)
    for w in ("dva", "tri"):
        QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, w)
    QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClick(te, Qt.Key.Key_Return)
    QTest.keyClicks(te, "obican tekst"); QTest.keyClick(te, Qt.Key.Key_Return)
    settle()

def blocks():
    b, out = te.document().begin(), []
    while b.isValid():
        out.append(("•" if b.textList() is not None else "") + b.text()); b = b.next()
    return out

def select(s, e):
    c = te.textCursor(); c.setPosition(s); c.setPosition(e, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)

def to_end():
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)

def pos(n_block, off=0):
    return te.document().findBlockByNumber(n_block).position() + off

BASE = ["•jedan", "•dva", "•tri", "obican tekst", ""]

# ── one item: only its text ────────────────────────────────────────────────
for label, s, e, want in [("whole text 'dva'", 0, 3, "dva"), ("'va' from the middle", 1, 3, "va")]:
    build(); select(pos(1, s), pos(1, e)); te.copy()
    md = QApplication.clipboard().mimeData()
    check(f"one item, {label}: plain text is only the text", md.text() == want, repr(md.text()))
    check(f"one item, {label}: no list item in the HTML", "<li" not in md.html())
    to_end(); te.paste(); settle()
    check(f"one item, {label}: pasted on the empty line, as text", blocks() == BASE[:-1] + [want], blocks())

build(); select(pos(1), pos(1, 3)); QTest.keyClick(te, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier); settle()
check("one item, Cut: the item stays, empty (as a ☐ row)", blocks() == ["•jedan", "•", "•tri", "obican tekst", ""], blocks())
to_end(); QTest.keyClick(te, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier); settle()
check("one item, Cut → Ctrl+V on the empty line: only the text", blocks()[-1] == "dva" and len(blocks()) == 5, blocks())

build(QTextListFormat.Style.ListDecimal); select(pos(1), pos(1, 3)); te.copy()
check("numbered item: plain text is only the text", QApplication.clipboard().text() == "dva",
      repr(QApplication.clipboard().text()))

build(); select(pos(1), pos(1, 3))
c = te.textCursor(); f = c.charFormat(); f.setFontWeight(QFont.Weight.Bold); c.mergeCharFormat(f)
te.copy(); to_end(); te.paste(); settle()
last = te.document().lastBlock()
k = QTextCursor(te.document()); k.setPosition(last.position() + 1)   # format of the 1st char
check("one item: formatting comes along (bold)",
      last.text() == "dva" and k.charFormat().fontWeight() == QFont.Weight.Bold, (last.text(), k.charFormat().fontWeight()))

# ── several lines: the items come along, no empty line before them ─────────
build(); select(pos(0, 3), pos(1, 3)); te.copy()
check("several lines: plain text has no leading new line", QApplication.clipboard().text() == "an\ndva",
      repr(QApplication.clipboard().text()))
before = blocks()
to_end(); te.paste(); settle()
check("several lines → empty line: the items take that line", blocks() == BASE[:-1] + ["•an", "•dva"], blocks())
QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); settle()
check("several lines → empty line: one Ctrl+Z undoes the paste", blocks() == before, blocks())

# the rebuilt clipboard must keep text/plain FIRST: Qt's paste takes Markdown
# when it is first — colours were lost and the last empty line dropped
from PyQt6.QtGui import QColor, QTextCharFormat
build(); select(pos(1), pos(1, 3))
c = te.textCursor(); f = QTextCharFormat(); f.setForeground(QColor("#c62828")); c.mergeCharFormat(f)
select(pos(0, 3), pos(1, 3)); te.copy()
check("several lines: Markdown is not the first clipboard format",
      QApplication.clipboard().mimeData().formats()[:1] != ["text/markdown"], QApplication.clipboard().mimeData().formats())
to_end(); te.paste(); settle()
k = QTextCursor(te.document()); k.setPosition(te.document().lastBlock().position() + 1)
check("several lines: colour comes along", blocks()[-1] == "•dva" and k.charFormat().foreground().color().name() == "#c62828",
      (blocks()[-1], k.charFormat().foreground().color().name()))

build(); select(pos(0, 3), pos(1, 3)); te.copy()
c = te.textCursor(); c.setPosition(pos(3, 6)); te.setTextCursor(c); te.paste(); settle()
check("several lines → middle of a text line: as before (line splits around the items)",
      blocks() == ["•jedan", "•dva", "•tri", "obican", "•an", "•dva tekst", ""], blocks())

build(); c = te.textCursor(); c.setPosition(pos(3, 6)); c.setPosition(pos(3, 12), QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); te.copy(); to_end(); te.paste(); settle()
check("plain text copy unchanged", blocks() == BASE[:-1] + [" tekst"], blocks())

# Ctrl+Shift+V (plain) of several items: no empty line first
build(); select(pos(0, 3), pos(1, 3)); te.copy(); to_end(); te.paste_as_plain_text(); settle()
check("several lines, Ctrl+Shift+V: no empty line first", blocks() == BASE[:-1] + ["an", "dva"], blocks())

# ── K-142: a selection from the note's very start (and Ctrl+A) ────────────
# Qt put its "copied part starts here" marker INSIDE the first item; the paste
# dropped everything before it — the list too — so every bullet vanished.
build(); select(0, pos(1, 2)); te.copy()
check("from the note's start: plain text", QApplication.clipboard().text() == "jedan\ndv",
      repr(QApplication.clipboard().text()))
to_end(); te.paste(); settle()
check("from the note's start → empty line: bullets kept", blocks() == BASE[:-1] + ["•jedan", "•dv"], blocks())

n2 = app.create_new_note(); te2 = n2.text_edit
for style, label in [(QTextListFormat.Style.ListDisc, "bullets"), (QTextListFormat.Style.ListDecimal, "numbers")]:
    build(style); src = blocks()
    c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c); te.copy()
    te2.clear(); settle(); te2.paste(); settle()
    b, got = te2.document().begin(), []
    while b.isValid():
        got.append(("•" if b.textList() is not None else "") + b.text()); b = b.next()
    first = te2.document().begin().textList()
    check(f"Ctrl+A of a note with {label} → empty note: list kept", got == src, got)
    check(f"Ctrl+A of a note with {label} → empty note: same list style",
          first is not None and first.format().style() == style)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
