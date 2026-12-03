"""Guard: a checklist box that is pasted (Ctrl+V, a cut row moved, a drop)
looks like any other box — not underlined like a web link.

The box is an anchor (href x-sticky-check) so a click toggles it. Qt's HTML
import gives EVERY anchor the default link look: underline (the colour is
overridden by the box's own span colour). Loading a note re-styles the boxes
(normalize_checkboxes), pasting did not — a copied/cut checklist row pasted
on an empty line had an underlined box (user 2026-11-25, seen with the new
cut on a checked row; old for Ctrl+C/Ctrl+V of any checklist).
"""
import sys, os, tempfile, atexit, shutil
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}" + (f"   {detail}" if detail and not cond else ""))
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextCharFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY, CHECK_DONE, CHECK_HREF

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
note = app.create_new_note()
te = note.text_edit
doc = te.document()
note.show(); te.setFocus()
E, D = CHECK_EMPTY, CHECK_DONE
CTRL = Qt.KeyboardModifier.ControlModifier

def lines():
    return [doc.findBlockByNumber(i).text() for i in range(doc.blockCount())]

def setup():
    te.setCurrentCharFormat(QTextCharFormat())    # setPlainText takes the typing format
    te.setPlainText("prvi\nmlijeko\ntreci")
    for bn in range(3):
        c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position())
        te.setTextCursor(c); te.toggle_checklist()
    te.toggle_checkbox(doc.findBlockByNumber(1).position())

def select_rows(a, b):
    c = te.textCursor(); c.setPosition(doc.findBlockByNumber(a).position())
    last = doc.findBlockByNumber(b)
    c.setPosition(last.position() + last.length() - 1, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)

def to_fresh_line():
    """End of the note, Enter twice: a new item, then out of the list."""
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
    QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClick(te, Qt.Key.Key_Return)

def boxes():
    """(row text, box format) for every row that starts with a box."""
    out = []
    for i in range(doc.blockCount()):
        b = doc.findBlockByNumber(i)
        if b.text()[:1] in (E, D):
            c = QTextCursor(doc); c.setPosition(b.position() + 1)
            out.append((b.text(), c.charFormat()))
    return out

def plain_box(f):
    return (not f.fontUnderline() and f.isAnchor() and f.anchorHref() == CHECK_HREF
            and not f.fontStrikeOut())

for label, rows, keyname in (("a checked row", (1, 1), "X"),
                             ("an unchecked row", (0, 0), "X"),
                             ("two rows", (0, 1), "C"),
                             ("a checked row", (1, 1), "C")):
    setup(); select_rows(*rows)
    QTest.keyClick(te, getattr(Qt.Key, f"Key_{keyname}"), CTRL)
    n_before = len(boxes())
    to_fresh_line()
    QTest.keyClick(te, Qt.Key.Key_V, CTRL); QApplication.processEvents()
    pasted = boxes()[n_before:]
    how = "cut" if keyname == "X" else "copied"
    check(f"{how} {label} pasted: rows came back", len(pasted) == rows[1] - rows[0] + 1, lines())
    check(f"{how} {label} pasted: box not underlined, still a clickable box",
          all(plain_box(f) for _, f in pasted),
          [(t, f.fontUnderline(), f.anchorHref()) for t, f in pasted])
    ref = boxes()[0][1]
    check(f"{how} {label} pasted: box colour as an untouched box",
          all(f.foreground().color().name() == ref.foreground().color().name() for _, f in pasted))

# the pasted box still toggles
setup(); select_rows(0, 0); QTest.keyClick(te, Qt.Key.Key_X, CTRL)
to_fresh_line(); QTest.keyClick(te, Qt.Key.Key_V, CTRL)
last = doc.lastBlock(); te.toggle_checkbox(last.position())
check("a pasted box still ticks", doc.lastBlock().text().startswith(D), lines())

# one paste = one Ctrl+Z
setup(); select_rows(0, 1); QTest.keyClick(te, Qt.Key.Key_C, CTRL); to_fresh_line()
before = lines(); QTest.keyClick(te, Qt.Key.Key_V, CTRL); te.undo()
check("paste + one Ctrl+Z: as before the paste", lines() == before, (before, lines()))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
