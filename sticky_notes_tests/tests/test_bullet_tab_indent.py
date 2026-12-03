"""Tab / Shift+Tab on a bullet item move it one level in / out — the way to
a sub-list in the SAME style (review 2026-11 K-50, user decision 2026-11-27
"A + Tab": picking another style in a list still makes a sub-list, as
before; Tab is the missing way to get one with the same markers).

Measured before: Tab in a bullet item typed a tab character (empty item,
item start, item end) and Shift+Tab did nothing. Same rules as the checklist
Tab (K-49): at most one level deeper than the item above, never the first
item, a move that can't happen writes nothing (no empty Ctrl+Z, K-7).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_bultab_")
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
ALPHA = QTextListFormat.Style.ListLowerAlpha


def items(n, te, style, *texts):
    QTest.keyClicks(te, texts[0]); n._fmt_bullet(style)
    for t in texts[1:]:
        key(te, K.Key_Return); QTest.keyClicks(te, t)
    QApplication.processEvents()


def on(te, bn):
    b = te.document().findBlockByNumber(bn)
    c = te.textCursor(); c.setPosition(b.position() + b.length() - 1)
    te.setTextCursor(c)


def tree(te):
    """[(text, list indent, marker text, list style)] per line."""
    out, b = [], te.document().begin()
    while b.isValid():
        l = b.textList()
        out.append((b.text(), l.format().indent() if l else None,
                    l.itemText(b) if l else "", l.format().style() if l else None))
        b = b.next()
    return out


def same_list(te, i, j):
    d = te.document()
    a, b = d.findBlockByNumber(i).textList(), d.findBlockByNumber(j).textList()
    return a is not None and b is not None and a.item(0) == b.item(0)


def steps(te):
    return te.document().availableUndoSteps()


print("1: Tab on the second item → a sub-list in the same style")
n, te = fresh(); items(n, te, DISC, "a", "b")
before = tree(te)
on(te, 1); key(te, K.Key_Tab)
t = tree(te)
check("1: no tab character typed", [x[0] for x in t] == ["a", "b"], t)
check("1: a on level 1, b on level 2", [x[1] for x in t] == [1, 2], t)
check("1: b keeps the Disc style", t[1][3] == DISC, t)
te.document().undo(); QApplication.processEvents()
check("1: one Ctrl+Z → as before", tree(te) == before, tree(te))
check("1: Ctrl+Z leaves the caret on b", te.textCursor().block().blockNumber() == 1,
      te.textCursor().block().blockNumber())

print("2: Tab on the first item does nothing")
n, te = fresh(); items(n, te, DISC, "a", "b")
on(te, 0); s0 = steps(te); key(te, K.Key_Tab)
check("2: unchanged, no tab character", [x[:2] for x in tree(te)] == [("a", 1), ("b", 1)], tree(te))
check("2: no empty Ctrl+Z step", steps(te) == s0, steps(te) - s0)

print("3: Tab twice → still only one level under the item above")
n, te = fresh(); items(n, te, DISC, "a", "b")
on(te, 1); key(te, K.Key_Tab); key(te, K.Key_Tab)
check("3: b on level 2", [x[1] for x in tree(te)] == [1, 2], tree(te))

print("4: numbered — b and c indented go into ONE sub-list, counted on")
n, te = fresh(); items(n, te, DECIMAL, "a", "b", "c")
on(te, 1); key(te, K.Key_Tab); on(te, 2); key(te, K.Key_Tab)
t = tree(te)
check("4: b, c on level 2", [x[1] for x in t] == [1, 2, 2], t)
check("4: one sub-list: 1. 2.", [x[2] for x in t[1:]] == ["1.", "2."], t)
check("4: b and c in the same list", same_list(te, 1, 2))

print("5: Shift+Tab → back into the parent's list, counted on")
n, te = fresh(); items(n, te, DECIMAL, "a", "b", "c")
on(te, 1); key(te, K.Key_Tab); key(te, K.Key_Backtab)
t = tree(te)
check("5: all on level 1 again: 1. 2. 3.", [x[1:3] for x in t] == [(1, "1."), (1, "2."), (1, "3.")], t)
check("5: b back in a's list", same_list(te, 0, 1))

print("6: Shift+Tab on the top level does nothing")
n, te = fresh(); items(n, te, DISC, "a", "b")
on(te, 1); s0 = steps(te); key(te, K.Key_Backtab)
check("6: unchanged", [x[:2] for x in tree(te)] == [("a", 1), ("b", 1)], tree(te))
check("6: no empty Ctrl+Z step", steps(te) == s0, steps(te) - s0)

print("7: picking another style still makes a sub-list (A unchanged)")
n, te = fresh(); items(n, te, DECIMAL, "a", "b")
on(te, 1); n._fmt_bullet(ALPHA); QApplication.processEvents()
t = tree(te)
check("7: b a lettered sub-list on level 2", t[1][1:] == (2, "a.", ALPHA), t)

print("8: a picker-made sub-list — Shift+Tab takes its item back up")
key(te, K.Key_Backtab)
t = tree(te)
check("8: b back in the numbered list: 2.", t[1][1:3] == (1, "2.") and same_list(te, 0, 1), t)

print("9: Tab on an item with a sub-item carries it (K-54, user 2026-11-29)")
n, te = fresh(); items(n, te, DECIMAL, "a", "b", "c")
on(te, 2); key(te, K.Key_Tab)          # c → b's sub-item, level 2
on(te, 1); key(te, K.Key_Tab)          # b → level 2, c along to 3
t = tree(te)
check("9: b 2 (1.), c 3 (1.) — still b's sub-item",
      [x[1:3] for x in t[1:]] == [(2, "1."), (3, "1.")], t)

print("10: Tab on a plain line still types a tab")
n, te = fresh(); QTest.keyClicks(te, "x"); key(te, K.Key_Tab)
check("10: x + tab", te.toPlainText() == "x\t", repr(te.toPlainText()))

print("11: a Tab-made sub-list survives save + reload, and Shift+Tab still works")
n, te = fresh(); items(n, te, DECIMAL, "a", "b", "c")
on(te, 1); key(te, K.Key_Tab); on(te, 2); key(te, K.Key_Tab)
saved, before = te.toHtml(), tree(te)
n, te = fresh(); te.setHtml(saved); QApplication.processEvents()
check("11: same tree after reload", tree(te) == before, tree(te))
on(te, 2); key(te, K.Key_Backtab)
t = tree(te)
check("11: c back on level 1, counted on: 2.", t[2][1:3] == (1, "2.") and same_list(te, 0, 2), t)

print("12: style picked on the FIRST item of a sub-list changes it in place (user 2026-11-27)")
# "1. Naslov" / "a) a" / "b) b", b Tab-bed to its own sub-list, then another
# style: it went a level deeper again (4) — nothing above to nest under.
n, te = fresh()
QTest.keyClicks(te, "Naslov"); n._fmt_bullet(DECIMAL); key(te, K.Key_Return)
QTest.keyClicks(te, "a"); n._fmt_bullet(ALPHA); key(te, K.Key_Return)
QTest.keyClicks(te, "b"); key(te, K.Key_Tab)
before = tree(te)
n._fmt_bullet(DISC); QApplication.processEvents()
t = tree(te)
check("12: b stays on level 3, now Disc", t[2][1] == 3 and t[2][3] == DISC, t)
check("12: Naslov and a untouched", t[:2] == before[:2], t)
te.document().undo(); QApplication.processEvents()
check("12: one Ctrl+Z → as before", tree(te) == before, tree(te))

print("13: one top-level item, another style → restyled, not nested under nothing")
n, te = fresh(); items(n, te, DISC, "a")
n._fmt_bullet(DECIMAL); QApplication.processEvents()
check("13: a on level 1, numbered", tree(te)[0][1:] == (1, "1.", DECIMAL), tree(te))

print("14: the whole list selected, another style → the list restyled in place")
n, te = fresh(); items(n, te, DISC, "a", "b")
te.selectAll(); n._fmt_bullet(DECIMAL); QApplication.processEvents()
check("14: a, b on level 1: 1. 2.", [x[1:3] for x in tree(te)] == [(1, "1."), (1, "2.")]
      and same_list(te, 0, 1), tree(te))

print("15: first item + plain lines below selected → they join the restyled list")
n, te = fresh(); items(n, te, DISC, "a"); key(te, K.Key_Return); key(te, K.Key_Return)
QTest.keyClicks(te, "p")
te.selectAll(); n._fmt_bullet(DECIMAL); QApplication.processEvents()
check("15: a, p numbered 1. 2. in one list", [x[1:3] for x in tree(te)] == [(1, "1."), (1, "2.")]
      and same_list(te, 0, 1), tree(te))

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
