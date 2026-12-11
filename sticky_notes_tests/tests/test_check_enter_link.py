"""Guard (K-154, review 2026-12 prolaz 3 češalj 7): in a ☐ item Enter and
Shift+Enter keep a link one piece, as on a plain line and in a bullet item.

The ☐ item's Enter (_handle_checklist_enter) and Shift+Enter
(_line_break_in_check_item, O-6) ran BEFORE _handle_link_edit, so the step out
of a link never happened there: Enter in the middle of a link split it into two
items ("https://exa" / "mple.com", both to the full address), Shift+Enter put a
line break inside it, and a Shift+Enter right after it made the break part of
the link — the Backspace that took the break back deleted the whole link.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k154_")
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
from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextCharFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(460, 240); n.show(); app.processEvents(); te.setFocus()
K, M = Qt.Key, Qt.KeyboardModifier
HREF = "https://example.com"
LS = " "

def settle():
    for _ in range(3):
        app.processEvents()

def build(after=" x"):
    """☐ vidi <link><after>, caret at the end."""
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    n._toggle_checklist(); settle()
    QTest.keyClicks(te, "vidi ")
    md = QMimeData(); md.setText(HREF); te.insertFromMimeData(md); settle()
    if after:
        QTest.keyClicks(te, after); settle()

def caret(pos):
    c = te.textCursor(); c.setPosition(pos); te.setTextCursor(c)

def link_start():
    return te.toPlainText().index("https")

def link_runs():
    """[(block number, text)] of every run carrying the link's address."""
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1
            cf = f.charFormat()
            if cf.isAnchor() and cf.anchorHref() == HREF:
                if out and out[-1][0] == b.blockNumber() and out[-1][2] == f.position():
                    out[-1] = (b.blockNumber(), out[-1][1] + f.text(), f.position() + f.length())
                else:
                    out.append((b.blockNumber(), f.text(), f.position() + f.length()))
        b = b.next()
    return [(bn, t) for bn, t, _ in out]

def rows():
    """Block texts as stored (toPlainText makes U+2028 a new line)."""
    out, b = [], te.document().begin()
    while b.isValid():
        out.append(b.text()); b = b.next()
    return out

# (a) Enter in the middle of a link: the link stays whole, the item splits after it
build(); caret(link_start() + len("https://exa"))
QTest.keyClick(te, K.Key_Return); settle()
check("☐ Enter mid-link: the link stays one piece", link_runs() == [(0, HREF)], link_runs())
check("☐ Enter mid-link: the new item starts after the link",
      rows() == ["☐ vidi " + HREF, "☐  x"], rows())

# (b) Shift+Enter in the middle of a link: no line break inside it
build(); caret(link_start() + len("https://exa"))
QTest.keyClick(te, K.Key_Return, M.ShiftModifier); settle()
check("☐ Shift+Enter mid-link: the link stays one piece, no break in it",
      link_runs() == [(0, HREF)], link_runs())
check("☐ Shift+Enter mid-link: the break comes after the link",
      rows() == ["☐ vidi " + HREF + LS + " x"], rows())

# (c) Shift+Enter right after a link ending the item: the break is no part of it.
# The caret comes there by a key (End, arrows) or a click — that gives it the
# link's typing format; right after a paste, or a setPosition to the same spot,
# it keeps a plain one and the bug hid (p3c7/probe_ls_format_paths.log).
build(after=""); QTest.keyClick(te, K.Key_End); settle()
check("set-up: at the link's end the typing format is the link's (Qt)",
      te.currentCharFormat().isAnchor())
QTest.keyClick(te, K.Key_Return, M.ShiftModifier); settle()
check("☐ Shift+Enter after a link: the break is not the link", link_runs() == [(0, HREF)], link_runs())
QTest.keyClicks(te, "dalje"); settle()
check("☐ … typing after the break is plain text", link_runs() == [(0, HREF)], link_runs())
caret(te.textCursor().position() - len("dalje"))
QTest.keyClick(te, K.Key_Backspace); settle()
check("☐ … Backspace at the next line's start takes the break only, the link stays",
      rows() == ["☐ vidi " + HREF + "dalje"] and link_runs() == [(0, HREF)],
      (rows(), link_runs()))

# (d) Shift+Enter over a selected link: the break replacing it is no link
build()
c = te.textCursor(); c.setPosition(link_start()); c.setPosition(link_start() + len(HREF),
                                                                QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c)
QTest.keyClick(te, K.Key_Return, M.ShiftModifier); settle()
check("☐ Shift+Enter over a selected link: nothing links to it any more",
      link_runs() == [], (rows(), link_runs()))

# Unchanged: Enter at a link's end starts a new ☐ item, typed plain
build(after=""); QTest.keyClick(te, K.Key_End); settle()
QTest.keyClick(te, K.Key_Return); QTest.keyClicks(te, "novo"); settle()
check("☐ Enter after a link: a new item, its text no link",
      rows() == ["☐ vidi " + HREF, "☐ novo"] and link_runs() == [(0, HREF)],
      (rows(), link_runs()))
# Unchanged: Enter / Shift+Enter in the item's plain text
build(); caret(len(rows()[0]))
QTest.keyClick(te, K.Key_Return, M.ShiftModifier); QTest.keyClicks(te, "y"); settle()
check("☐ Shift+Enter in plain text: a break inside the item, as before",
      rows() == ["☐ vidi " + HREF + " x" + LS + "y"], rows())
# One Ctrl+Z takes the whole Enter back (the step out adds no step of its own)
build(); caret(link_start() + len("https://exa"))
before = te.toHtml()
QTest.keyClick(te, K.Key_Return); settle()
te.undo(); settle()
check("☐ Enter mid-link: one Ctrl+Z brings the note back", te.toHtml() == before)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
