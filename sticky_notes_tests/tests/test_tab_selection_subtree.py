"""Tab / Shift+Tab move every selected item, each with its sub-items, and an
item taken out of the middle of a sub-list takes the items below it as its own
sub-items — bullet lists and checklists alike (review 2026-11 K-53…K-56,
user 2026-11-29 "popravi sve kako misliš da treba").

Measured before (recomb4/probe.py): a selection b..c + Tab moved only c
(the caret's line); Tab on a parent left its child behind as a sibling,
Shift+Tab left it TWO levels under (the skip K-49 forbids); Shift+Tab on c
in a sub-list b, c, d left d counting on in b's list ("2." under c); the
same style picked on a first item left two empty Ctrl+Z steps.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_tabsub_")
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
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
DISC = QTextListFormat.Style.ListDisc


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def key(te, k, mod=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(te, k, mod); QApplication.processEvents()



DECIMAL = QTextListFormat.Style.ListDecimal
from sticky_notes.widgets import CHECK_EMPTY

SHIFT = Qt.KeyboardModifier.ShiftModifier


def items(n, te, style, *texts):
    QTest.keyClicks(te, texts[0]); n._fmt_bullet(style)
    for t in texts[1:]:
        key(te, K.Key_Return); QTest.keyClicks(te, t)
    QApplication.processEvents()


def checks(n, te, *texts):
    n._toggle_checklist(); QTest.keyClicks(te, texts[0])
    for t in texts[1:]:
        key(te, K.Key_Return); QTest.keyClicks(te, t)
    QApplication.processEvents()


def on(te, bn):
    b = te.document().findBlockByNumber(bn)
    c = te.textCursor(); c.setPosition(b.position() + b.length() - 1); te.setTextCursor(c)


def select(te, b1, b2):
    """From the text start of line b1 to the end of line b2."""
    d = te.document()
    s = te._text_start(d.findBlockByNumber(b1))
    e = d.findBlockByNumber(b2); e = e.position() + e.length() - 1
    c = te.textCursor(); c.setPosition(s); c.setPosition(e, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)


def tree(te):
    """[(text, level, marker)] — level = list indent for bullets, block
    indent for checklist rows."""
    out, b = [], te.document().begin()
    while b.isValid():
        l = b.textList()
        out.append((b.text(), l.format().indent() if l else b.blockFormat().indent(),
                    l.itemText(b) if l else ""))
        b = b.next()
    return out


def levels(te):
    return [x[1] for x in tree(te)]


def tab(te, n_times=1, back=False):
    for _ in range(n_times):
        key(te, K.Key_Backtab if back else K.Key_Tab, SHIFT if back else Qt.KeyboardModifier.NoModifier)


# ── K-53: a selection moves every selected item ────────────────────────────
print("1 (K-53): bullets a b c d, select b..c, Tab → both in")
n, te = fresh(); items(n, te, DECIMAL, "a", "b", "c", "d")
select(te, 1, 2); tab(te)
check("1: a 1, b 2, c 2, d 1", levels(te) == [1, 2, 2, 1], tree(te))
check("1: b, c one sub-list 1. 2.; d counts on 2.",
      [x[2] for x in tree(te)] == ["1.", "1.", "2.", "2."], tree(te))
before = tree(te)
select(te, 1, 2); tab(te, back=True)
check("1: Shift+Tab takes both back: 1. 2. 3. 4.",
      [x[1:] for x in tree(te)] == [(1, "1."), (1, "2."), (1, "3."), (1, "4.")], tree(te))
te.document().undo(); QApplication.processEvents()
check("1: one Ctrl+Z → as before the Shift+Tab", tree(te) == before, tree(te))

print("2 (K-53): checklist a b c d, select b..c, Tab → both in")
n, te = fresh(); checks(n, te, "a", "b", "c", "d")
select(te, 1, 2); tab(te)
check("2: a 0, b 1, c 1, d 0", levels(te) == [0, 1, 1, 0], tree(te))

print("3 (K-53): a selection whose first item can't go in → nothing moves")
n, te = fresh(); items(n, te, DISC, "a", "b")
select(te, 0, 1); h0 = te.toHtml(); tab(te)
check("3: unchanged", te.toHtml() == h0 and levels(te) == [1, 1], tree(te))

# ── K-54: an item carries its sub-items ────────────────────────────────────
print("4 (K-54): bullets a, B, c (child of B) — Tab on B carries c")
n, te = fresh(); items(n, te, DECIMAL, "a", "B", "c")
on(te, 2); tab(te)
on(te, 1); tab(te)
t = tree(te)
check("4: a 1, B 2, c 3 — c still B's child", levels(te) == [1, 2, 3], t)
check("4: B 1., c 1.", [x[2] for x in t] == ["1.", "1.", "1."], t)

print("5 (K-54): Shift+Tab on B (2) with c (3) → B 1, c 2")
tab(te, back=True)          # caret still on B
check("5: a 1, B 1, c 2", levels(te) == [1, 1, 2], tree(te))
check("5: B counts on: 2.", tree(te)[1][2] == "2.", tree(te))

print("6 (K-54): checklist a, B, c (child of B) — Tab / Shift+Tab on B carry c")
n, te = fresh(); checks(n, te, "a", "B", "c")
on(te, 2); tab(te)
on(te, 1); tab(te)
check("6: Tab: a 0, B 1, c 2", levels(te) == [0, 1, 2], tree(te))
tab(te, back=True)
check("6: Shift+Tab: a 0, B 0, c 1", levels(te) == [0, 0, 1], tree(te))

print("7 (K-54): a Tab that would push a sub-item past level 6 → nothing")
# a..e on 0..4, f and F on 5 (siblings), g under F on 6: Tab on F is allowed
# by the item above (f, 5) but would put g on 7.
n, te = fresh(); checks(n, te, "a", "b", "c", "d", "e", "f", "F", "g")
for i, lvl in enumerate([0, 1, 2, 3, 4, 5, 5, 6]):
    if lvl:
        on(te, i); tab(te, lvl)
check("7: setup 0 1 2 3 4 5 5 6", levels(te) == [0, 1, 2, 3, 4, 5, 5, 6], tree(te))
on(te, 6); h0 = te.toHtml(); tab(te)
check("7: F stays (g would pass 6)", te.toHtml() == h0 and levels(te)[6:] == [5, 6], tree(te))

# ── K-55: Shift+Tab in the middle of a sub-list ────────────────────────────
print("8 (K-55): a; b c d (2) — Shift+Tab on c → d becomes c's sub-item 1.")
n, te = fresh(); items(n, te, DECIMAL, "a", "b", "c", "d")
select(te, 1, 3); tab(te)
on(te, 2); tab(te, back=True)
t = tree(te)
check("8: a 1, b 2, c 1, d 2", levels(te) == [1, 2, 1, 2], t)
check("8: a 1., b 1., c 2., d 1.", [x[2] for x in t] == ["1.", "1.", "2.", "1."], t)

print("9 (K-55): checklist the same — d becomes c's child")
n, te = fresh(); checks(n, te, "a", "b", "c", "d")
select(te, 1, 3); tab(te)
on(te, 2); tab(te, back=True)
check("9: a 0, b 1, c 0, d 1", levels(te) == [0, 1, 0, 1], tree(te))

print("9b: checklist a (0), b (1) selected + Shift+Tab → b out, a stays")
n, te = fresh(); checks(n, te, "a", "b"); tab(te)
select(te, 0, 1); tab(te, back=True)
check("9b: both on 0", levels(te) == [0, 0], tree(te))

# ── untouched lists stay as they were ──────────────────────────────────────
print("10: Tab in one list leaves another list of the note untouched")
n, te = fresh(); items(n, te, DECIMAL, "a", "b")
key(te, K.Key_Return); key(te, K.Key_Return); QTest.keyClicks(te, "x")
key(te, K.Key_Return); QTest.keyClicks(te, "p"); n._fmt_bullet(DISC)
key(te, K.Key_Return); QTest.keyClicks(te, "q")
h_other = [x for x in tree(te)[3:]]
on(te, 1); tab(te)
check("10: the second list untouched", tree(te)[3:] == h_other, tree(te))

print("10b: a selection over two lists (a plain line between) — each list on its own")
n, te = fresh(); items(n, te, DISC, "a", "b"); tab(te)               # b under a
key(te, K.Key_Return); key(te, K.Key_Return)   # Enter on an empty item leaves the list
QTest.keyClicks(te, "x")
key(te, K.Key_Return); QTest.keyClicks(te, "o"); n._fmt_bullet(DISC)
key(te, K.Key_Return); QTest.keyClicks(te, "p"); tab(te)             # p under o
check("10b: setup a 1, b 2, x plain, o 1, p 2",
      [x[:2] for x in tree(te)] == [("a", 1), ("b", 2), ("x", 0), ("o", 1), ("p", 2)], tree(te))
select(te, 1, 4); h0 = te.toHtml(); tab(te)
check("10b: Tab refused as a whole (o is a first item)", te.toHtml() == h0, tree(te))
select(te, 1, 4); tab(te, back=True)
check("10b: Shift+Tab: b and p out, x untouched",
      [x[:2] for x in tree(te)] == [("a", 1), ("b", 1), ("x", 0), ("o", 1), ("p", 1)]
      and tree(te)[2][2] == "", tree(te))

# ── K-56 ───────────────────────────────────────────────────────────────────
print("11 (K-56): the same style picked on a first item → no Ctrl+Z step")
n, te = fresh(); items(n, te, DISC, "a", "b")
on(te, 0); s0 = te.document().availableUndoSteps(); h0 = te.toHtml()
n._fmt_bullet(DISC); QApplication.processEvents()
check("11: nothing written", te.toHtml() == h0 and te.document().availableUndoSteps() == s0,
      te.document().availableUndoSteps() - s0)

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
