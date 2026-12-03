"""☑ turned on after inline code: the box and the space after it are never
inline code, so the first item's text sits as close to its box as any other.

Bug report 2026-11-25 (user): "inline code on, then checklist → the first
item is further from its box than default; the items below are normal".
Measured: on an empty line the new box and space took the TYPING format's
font (so a picked size/font carries on) — with inline code on that is
Monospace, and the monospace space is 10.2 px against 4.4 px. Items made by
Enter were fine: Enter already starts plain after inline code (K-26).
Same cause, line starting with inline code: the box and space were built
from that text's format and sat inside the grey code chip.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_chkinl_")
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
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CODE_FONT_FAMILY

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
K = Qt.Key


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def ctrl_m(te):
    QTest.keyClick(te, K.Key_M, Qt.KeyboardModifier.ControlModifier)
    QApplication.processEvents()


def gap(block):
    """Pixels between the end of the box and the start of the item's text."""
    line = block.layout().lineAt(0)
    x = lambda p: (lambda r: r[0] if isinstance(r, tuple) else r)(line.cursorToX(p))
    return x(2) - x(1)


def char_fmt(te, pos):
    c = QTextCursor(te.document()); c.setPosition(pos + 1)
    return c.charFormat()   # format of the char at pos


def plain_prefix(te, block, tag):
    for i, what in ((0, "box"), (1, "space")):
        f = char_fmt(te, block.position() + i)
        check(f"{tag}: {what} is not inline code", not te._is_inline_code(f))
        check(f"{tag}: {what} is not monospace",
              CODE_FONT_FAMILY not in (f.fontFamilies() or []), f.fontFamilies())


# Reference gap: a checklist made without inline code.
n, te = fresh()
n._toggle_checklist(); QTest.keyClicks(te, "abc"); QApplication.processEvents()
REF = gap(te.document().begin())
print(f"reference gap {REF:.1f} px")

print("A: empty line, Ctrl+M, then ☑, type, Enter, type")
n, te = fresh()
ctrl_m(te)
n._toggle_checklist(); QApplication.processEvents()
QTest.keyClicks(te, "abc"); QTest.keyClick(te, K.Key_Return); QTest.keyClicks(te, "def")
QApplication.processEvents()
b0 = te.document().begin(); b1 = b0.next()
check("A: first item's gap = default", abs(gap(b0) - REF) < 0.5, f"{gap(b0):.1f} vs {REF:.1f}")
check("A: second item's gap = default", abs(gap(b1) - REF) < 0.5, f"{gap(b1):.1f} vs {REF:.1f}")
plain_prefix(te, b0, "A")

print("B: line starting with inline code, caret in it, then ☑")
n, te = fresh()
ctrl_m(te); QTest.keyClicks(te, "abc"); QApplication.processEvents()
n._toggle_checklist(); QApplication.processEvents()
b0 = te.document().begin()
check("B: gap = default", abs(gap(b0) - REF) < 0.5, f"{gap(b0):.1f} vs {REF:.1f}")
plain_prefix(te, b0, "B")
check("B: the text itself stays inline code",
      te._is_inline_code(char_fmt(te, b0.position() + 2)))

print("C: two inline-code lines selected, then ☑")
n, te = fresh()
ctrl_m(te); QTest.keyClicks(te, "abc"); QTest.keyClick(te, K.Key_Return)
QTest.keyClicks(te, "def"); QApplication.processEvents()
te.selectAll(); n._toggle_checklist(); QApplication.processEvents()
b = te.document().begin(); i = 0
while b.isValid():
    check(f"C{i}: gap = default", abs(gap(b) - REF) < 0.5, f"{gap(b):.1f} vs {REF:.1f}")
    plain_prefix(te, b, f"C{i}")
    b = b.next(); i += 1

print("D: a size picked on the empty line still reaches the box (with inline on)")
n, te = fresh()
ctrl_m(te)
f = te.currentCharFormat(); f.setFontPointSize(22); te.setCurrentCharFormat(f)
n._toggle_checklist(); QApplication.processEvents()
box = char_fmt(te, 0)
check("D: box takes the picked size", box.fontPointSize() == 22, box.fontPointSize())

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
