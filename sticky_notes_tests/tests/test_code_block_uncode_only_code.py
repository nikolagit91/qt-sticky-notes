"""Guard (review 2026-11 K-88): { } that takes a code block away touches only
the lines that ARE code.

Before: with a selection running from a code line onto plain lines, { } "un-coded"
every selected line — each got left margin 0 and the note's font family. A
checklist row lost its margin while keeping its hanging indent (-hang), so its
box slid off the note's left edge (screen and PDF); a bullet's margin went too;
a line in its own font (pasted from a page) was switched to the note's font.
Now: only code lines change; the rest stay exactly as they were.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_uncode88_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
K = Qt.Key
M = Qt.KeyboardModifier


def settle():
    for _ in range(4):
        QApplication.processEvents()


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.resize(280, 240); n.show(); settle(); te.setFocus(); settle()
    return n, te


def sel(te, a, z):
    c = te.textCursor(); c.setPosition(a)
    c.setPosition(z, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c)


def look(te, bn):
    b = te.document().findBlockByNumber(bn); bf = b.blockFormat()
    fams, it = [], b.begin()
    while not it.atEnd():
        fams.append(tuple(it.fragment().charFormat().fontFamilies() or ())); it += 1
    return (b.text(), round(bf.leftMargin(), 2), round(bf.textIndent(), 2), fams)


def code_then(n, te, kind):
    """Line 0: code. Line 1: a checklist row / bullet / line in its own font."""
    QTest.keyClicks(te, "code()"); settle(); n._toggle_code_block(); settle()
    QTest.keyClick(te, K.Key_Return, M.ControlModifier); settle()     # out of the block
    if kind == "own font":
        md = QMimeData()
        md.setHtml('<p><span style="font-family:\'DejaVu Serif\'">quoted from a page</span></p>')
        te.insertFromMimeData(md); settle()
    else:
        QTest.keyClicks(te, "milk and bread and butter for the week"); settle()
        if kind == "checklist":
            n._toggle_checklist()
        else:
            n._fmt_bullet(QTextListFormat.Style.ListDisc)
        settle()


for kind in ("checklist", "bullet", "own font"):
    print(kind)
    n, te = fresh()
    code_then(n, te, kind)
    before = look(te, 1)
    html0 = te.toHtml()
    b1 = te.document().findBlockByNumber(1)
    sel(te, 2, b1.position() + 4)                 # from inside the code onto line 1
    n._toggle_code_block(); settle()
    check(f"{kind}: code line is plain again",
          not te._is_code_block(te.document().begin()))
    check(f"{kind}: line below untouched", look(te, 1) == before, (before, look(te, 1)))
    QTest.keyClick(te, K.Key_Z, M.ControlModifier); settle()
    check(f"{kind}: one Ctrl+Z brings the code back",
          te._is_code_block(te.document().begin()) and look(te, 1) == before)
    check(f"{kind}: one Ctrl+Z restores the note", te.toHtml() == html0)

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
