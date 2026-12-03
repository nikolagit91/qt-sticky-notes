"""Guard (review 2026-11 K-89): Tab over a selection that runs out of a checked
(locked) row never writes a tab into it.

Before: a selection from inside a ☑ row's text onto the line below, then Tab →
"☑ m⇥ain": the locked row was cut, joined with the line below and a tab typed
in. The lock's guard lets Tab through (a tab is not a "printable" character), and
the checklist keys looked only at the caret's line — the lower, plain one — so Qt
replaced the selection. Selected the other way round (caret in the ☑ row) Tab
indented the row.
Now: Tab / Shift+Tab with a selection that holds a checklist row indent /
outdent its checklist rows (as with the caret in a row), whichever end the caret
is at; the text is never replaced.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_tab89_")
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

app = StickyNotesApp(sys.argv[:1])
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
    n.resize(300, 300); n.show(); settle(); te.setFocus(); settle()
    return n, te


def lines(te):
    d = te.document()
    return [d.findBlockByNumber(i).text() for i in range(d.blockCount())]


def build(n, te, with_parent, tick=True):
    """[☐ jaja] / ☑ mlijeko / obicno — the middle row ticked (locked)."""
    if with_parent:
        QTest.keyClicks(te, "jaja"); n._toggle_checklist(); settle()
        QTest.keyClick(te, K.Key_Return); QTest.keyClicks(te, "mlijeko")
    else:
        QTest.keyClicks(te, "mlijeko"); n._toggle_checklist()
    settle()
    row = te.textCursor().block()
    if tick:
        te.toggle_checkbox(row.position()); settle()
    QTest.keyClick(te, K.Key_End); QTest.keyClick(te, K.Key_Return)
    QTest.keyClick(te, K.Key_Return); settle()                    # leave the list
    QTest.keyClicks(te, "obicno"); settle()
    return te.document().findBlockByNumber(row.blockNumber())


def select(te, row, downwards):
    a, z = row.position() + 3, row.next().position() + 2
    c = te.textCursor()
    if downwards:
        c.setPosition(a); c.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
    else:
        c.setPosition(z); c.setPosition(a, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)


for downwards in (True, False):
    way = "caret on the line below" if downwards else "caret in the row"
    print(way)
    # Row on top: nothing to indent under → Tab does nothing at all.
    n, te = fresh(); row = build(n, te, with_parent=False)
    before = lines(te)
    select(te, row, downwards); QTest.keyClick(te, K.Key_Tab); settle()
    check(f"{way}, row on top: text untouched", lines(te) == before, lines(te))
    check(f"{way}, row on top: row still ticked", te._is_done(row.blockNumber()))
    # A row above: Tab makes the ☑ row its sub-item, text untouched.
    n, te = fresh(); row = build(n, te, with_parent=True)
    bn = row.blockNumber()
    select(te, row, downwards); QTest.keyClick(te, K.Key_Tab); settle()
    check(f"{way}, row above: ☑ row indented", te._check_indent(bn) == 1, te._check_indent(bn))
    check(f"{way}, row above: texts intact", lines(te)[1:] == ["☑\xa0mlijeko", "obicno"],
          lines(te))
    check(f"{way}, row above: still ticked", te._is_done(bn))
    QTest.keyClick(te, K.Key_Backtab); settle()
    check(f"{way}, Shift+Tab: back out", te._check_indent(bn) == 0, te._check_indent(bn))
    check(f"{way}, Shift+Tab: texts intact", lines(te)[1:] == ["☑\xa0mlijeko", "obicno"],
          lines(te))

print("an unticked row, caret on the plain line below: Tab indents too")
n, te = fresh(); row = build(n, te, with_parent=True, tick=False)
bn = row.blockNumber()
select(te, row, True); QTest.keyClick(te, K.Key_Tab); settle()
check("☐ row indented", te._check_indent(bn) == 1, te._check_indent(bn))
check("texts intact", lines(te) == ["☐\xa0jaja", "☐\xa0mlijeko", "obicno"], lines(te))

print("no checklist row in the selection: Tab is Qt's as before")
n, te = fresh()
QTest.keyClicks(te, "abc"); QTest.keyClick(te, K.Key_Return); QTest.keyClicks(te, "def"); settle()
c = te.textCursor(); c.setPosition(1); c.setPosition(6, QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); QTest.keyClick(te, K.Key_Tab); settle()
check("plain selection replaced by a tab", lines(te) == ["a\tf"], lines(te))

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
