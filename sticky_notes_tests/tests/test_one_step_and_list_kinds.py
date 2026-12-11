"""Findings of the random-action tester (review 2026-11 K-58…K-62, user
2026-11-29 "popravi sve"): one action is one Ctrl+Z, Ctrl+Y stays, and no
action makes a row two kinds of list or a box that doesn't tick.

Measured before (~/Pictures/sticky-probe/review-2026-11/fuzz/):
- K-58: Backspace / Delete / typing over a selection that changes the number
  of CODE lines — the first Ctrl+Z only put the code margins back: the
  deferred code reflow wrote in a step of its own. Qt's own Backspace isn't
  an edit block, so a later joinPreviousEditBlock can't join it.
- K-59: the action that EMPTIES the note — its reset (K-11) was a step of
  its own for the same reason ("A", Backspace, Ctrl+Z → still empty); and
  Ctrl+Z back to an empty note ran the reset, which cut the redo history.
- K-60: ☑ on an indented plain line made a checklist item under nothing;
  the next Ctrl+Z then ran the orphan promotion, a new step (Ctrl+Y gone).
- K-61: a paste inside inline code skipped the K-57 rule: "qkod☐ x" and a
  box that didn't tick.
- K-62: Enter over a selection ending at a bullet line's start made the
  line above a bullet item — a ☐ row became "• ☐".
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k58_")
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



from PyQt6.QtCore import QMimeData
from sticky_notes.widgets import CHECK_EMPTY, CHECK_HREF

M = Qt.KeyboardModifier
CV = M.ControlModifier


def settle():
    for _ in range(3):
        QApplication.processEvents()


def rows(te):
    out, b = [], te.document().begin()
    while b.isValid():
        c = QTextCursor(b); c.movePosition(QTextCursor.MoveOperation.NextCharacter,
                                           QTextCursor.MoveMode.KeepAnchor)
        out.append((b.text().replace("\u00a0", " "), b.textList() is not None, te._is_code_block(b),
                    b.blockFormat().indent(), c.charFormat().anchorHref() == CHECK_HREF))
        b = b.next()
    return out


def undo(te):
    te.document().undo(); settle()


def redo(te):
    te.document().redo(); settle()


def caret(te, bn, col):
    b = te.document().findBlockByNumber(bn)
    c = te.textCursor(); c.setPosition(b.position() + col); te.setTextCursor(c)


def code_note(*lines):
    n, te = fresh()
    QTest.keyClicks(te, lines[0]); n._toggle_code_block()
    for ln in lines[1:]:
        key(te, K.Key_Return); QTest.keyClicks(te, ln)
    settle(); te.document().clearUndoRedoStacks()
    return n, te


# ── K-59: emptying the note ────────────────────────────────────────────────
for k in (K.Key_Backspace, K.Key_Delete):
    nm = "Backspace" if k == K.Key_Backspace else "Delete"
    print(f"1 (K-59): 'A' + {nm} → empty → one Ctrl+Z brings 'A' back")
    n, te = fresh(); QTest.keyClicks(te, "A"); settle(); te.document().clearUndoRedoStacks()
    if k == K.Key_Delete:
        caret(te, 0, 0)
    key(te, k); settle()
    check(f"1 {nm}: note empty (setup)", te.document().isEmpty(), te.toPlainText())
    undo(te)
    check(f"1 {nm}: one Ctrl+Z → 'A'", te.toPlainText() == "A", repr(te.toPlainText()))

print("2 (K-59): Ctrl+Z back to an empty note keeps Ctrl+Y")
n, te = fresh(); QTest.keyClicks(te, "A"); settle()
undo(te)
check("2: empty after Ctrl+Z", te.toPlainText() == "", repr(te.toPlainText()))
redo(te)
check("2: Ctrl+Y → 'A'", te.toPlainText() == "A", repr(te.toPlainText()))

# ── K-58: code lines removed / joined by Qt's own keys ─────────────────────
print("3 (K-58): Backspace on an empty last code line → one Ctrl+Z")
n, te = code_note("k1", "")
before = rows(te)
key(te, K.Key_Backspace); settle()
check("3: the empty line went (setup)", len(rows(te)) == 1, rows(te))
after = rows(te)
undo(te)
check("3: one Ctrl+Z → both lines again", rows(te) == before, rows(te))
redo(te)
check("3: Ctrl+Y → one line again", rows(te) == after, rows(te))

print("4 (K-58): Delete at the end of a code line joins the next → one Ctrl+Z")
n, te = code_note("k1", "k2")
before = rows(te)
caret(te, 0, 2); key(te, K.Key_Delete); settle()
check("4: joined (setup)", [r[0] for r in rows(te)] == ["k1k2"], rows(te))
undo(te)
check("4: one Ctrl+Z → two lines", rows(te) == before, rows(te))

print("5 (K-58): typing over a selection of all code lines → one Ctrl+Z")
n, te = code_note("k1", "k2")
before = rows(te)
key(te, K.Key_A, CV); QTest.keyClicks(te, "z"); settle()
undo(te)
check("5: one Ctrl+Z → two lines", rows(te) == before, rows(te))

# ── K-60: ☑ on an indented plain line ──────────────────────────────────────
print("6 (K-60): ☑ on an indented plain line → never a sub-item of nothing")
n, te = fresh()
QTest.keyClicks(te, "x"); key(te, K.Key_Return)
n._toggle_checklist(); QTest.keyClicks(te, "a")
caret(te, 1, 2); key(te, K.Key_Backspace)          # box off, "a" stays one level in
check("6: a indented plain (setup)", rows(te)[1][:4] == ("a", False, False, 1), rows(te))
n._toggle_checklist(); settle()
check("6: ☐ a on level 0", rows(te)[1][0] == CHECK_EMPTY + " a" and rows(te)[1][3] == 0, rows(te))

print("7 (K-60): an orphan from an older note is left alone by Ctrl+Z / Ctrl+Y")
n, te = fresh()
QTest.keyClicks(te, "x"); key(te, K.Key_Return); n._toggle_checklist(); QTest.keyClicks(te, "a")
bc = QTextCursor(te.document().findBlockByNumber(1)); bf = bc.blockFormat(); bf.setIndent(1)
bc.setBlockFormat(bf); settle(); te.document().clearUndoRedoStacks()
caret(te, 0, 1); QTest.keyClicks(te, "y"); settle()
after = rows(te)
undo(te)
check("7: Ctrl+Z only takes the y away", [r[0] for r in rows(te)] == ["x", CHECK_EMPTY + " a"]
      and rows(te)[1][3] == 1, rows(te))
redo(te)
check("7: Ctrl+Y brings the y back", rows(te) == after, rows(te))

# ── K-61: paste inside inline code ─────────────────────────────────────────
print("8 (K-61): a copied checklist pasted inside inline code")
n, te = fresh(); n._toggle_checklist(); QTest.keyClicks(te, "x"); key(te, K.Key_Return)
QTest.keyClicks(te, "y"); te.selectAll(); te.copy()
n, te = fresh(); QTest.keyClicks(te, "q"); n._toggle_inline_code(); QTest.keyClicks(te, "kod")
key(te, K.Key_V, CV); settle()
r = rows(te)
check("8: q kod, then real ☐ x, ☐ y on lines of their own",
      [x[0] for x in r] == ["qkod", CHECK_EMPTY + " x", CHECK_EMPTY + " y"]
      and r[1][4] and r[2][4], r)

print("9 (K-61): one line of text pasted inside inline code still stays inline")
n, te = fresh(); QTest.keyClicks(te, "q"); n._toggle_inline_code(); QTest.keyClicks(te, "ko")
md = QMimeData(); md.setText("d"); QApplication.clipboard().setMimeData(md)
key(te, K.Key_V, CV)
c = QTextCursor(te.document()); c.setPosition(4)
check("9: 'd' is inline code", te._is_inline_code(c.charFormat()) and te.toPlainText() == "qkod",
      te.toPlainText())

# ── K-62: Enter over a selection that ends at a bullet line's start ────────
print("10 (K-62): ☐ r / • kxA, selection r-end → kxA-start, Enter")
n, te = fresh(); n._toggle_checklist(); QTest.keyClicks(te, "r")
key(te, K.Key_Return); key(te, K.Key_Return)          # out of the checklist
QTest.keyClicks(te, "kxA"); n._fmt_bullet(DISC); settle()
before = rows(te)
b0 = te.document().begin(); b1 = b0.next()
c = te.textCursor(); c.setPosition(b0.position() + b0.length() - 1)
c.setPosition(b1.position(), QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c)
key(te, K.Key_Return); settle()
r = rows(te)
check("10: no row is both bullet and checklist", not [x for x in r if x[1] and te._is_check_line(x[0])], r)
check("10: ☐ r, then ☐ kxA (the break went, Enter split there)",
      [x[0] for x in r] == [CHECK_EMPTY + " r", CHECK_EMPTY + " kxA"], r)
undo(te)
check("10: one Ctrl+Z → as before", rows(te) == before, rows(te))

# ── second fuzzer run (2026-11-29) ─────────────────────────────────────────
def parent_child():
    n, te = fresh(); n._toggle_checklist(); QTest.keyClicks(te, "P")
    key(te, K.Key_Return); QTest.keyClicks(te, "c"); key(te, K.Key_Tab); settle()
    te.document().clearUndoRedoStacks()
    return n, te


def orphans(te):
    return [te.document().findBlockByNumber(bn).text().replace("\u00a0", " ") for bn in range(te.document().blockCount())
            if (te._check_indent(bn) or 0) > 0 and te._parent_of(bn) is None]


print("11 (K-60): Enter at a sub-item's start (plain line above it) → no sub-item of nothing")
n, te = parent_child(); before = rows(te)
caret(te, 1, 2); key(te, K.Key_Return); settle()
check("11: no orphan", not orphans(te), rows(te))
undo(te)
check("11: one Ctrl+Z → as before", rows(te) == before, rows(te))

print("12 (K-60): lines pasted between a parent and its sub-item → no orphan")
n, te = parent_child(); before = rows(te)
md = QMimeData(); md.setText("a2\n"); QApplication.clipboard().setMimeData(md)
caret(te, 0, 3); key(te, K.Key_V, CV); settle()
check("12: no orphan", not orphans(te), rows(te))
undo(te)
check("12: one Ctrl+Z → as before", rows(te) == before, rows(te))

print("13: a cut ☑ row pasted back keeps the exact done look")
n, te = fresh(); n._toggle_checklist(); QTest.keyClicks(te, "mlijeko"); settle()
te.toggle_checkbox(0); settle()
b = te.document().begin()
c = te.textCursor(); c.setPosition(b.position()); c.setPosition(b.position() + b.length() - 1,
                                                                 QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); key(te, K.Key_X, CV); key(te, K.Key_Return); key(te, K.Key_V, CV); settle()
rowb = [bb for bb in (te.document().findBlockByNumber(i) for i in range(te.document().blockCount()))
        if bb.text().replace("\u00a0", " ").startswith("☑")]
check("13: the ☑ row is there", len(rowb) == 1, rows(te))
check("13: done look exact (struck, alpha as stored)",
      rowb and not te._lacks_done_look(rowb[0], rowb[0].position() + 2), rows(te))

print("14 (K-60; O-57 2026-12-07, user option A): Alt+Down on the LAST sub-item above a plain line")
# Before O-57 Alt+Down moved the sub-item alone below the plain line (K-60 then
# promoted it). Now an item moves with its sub-items among its siblings only:
# the last sub-item of its parent stays (Shift+Tab takes it out) — no orphan,
# nothing written.
n, te = parent_child()
key(te, K.Key_Return); key(te, K.Key_Return); QTest.keyClicks(te, "x"); settle()
te.document().clearUndoRedoStacks(); before = rows(te)
caret(te, 1, 3); key(te, K.Key_Down, M.AltModifier); settle()
check("14: c stays under P (last sub-item)", rows(te) == before, rows(te))
check("14: no orphan", not orphans(te), rows(te))
check("14: nothing written (no empty Ctrl+Z)", te.document().availableUndoSteps() == 0,
      te.document().availableUndoSteps())

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
