"""Guard (review 2026-11 K-22): every editing action is ONE Ctrl+Z, and that
Ctrl+Z puts the caret back where it was — like typing or Enter in plain text.

Two causes, both measured (probes k22_cursor / k22_qt_caret / k22_sweep):
  1. Qt remembers, for undo, where the cursor that OPENS the outermost edit
     block stood at beginEditBlock(); Ctrl+Z puts the caret there. Our actions
     opened their block on a fresh QTextCursor(doc) — position 0 — so Ctrl+Z
     threw the caret to the very start of the note ("above the list") and left
     it there. Nested blocks record nothing, so only the outermost one matters.
  2. A follow-up pass (the margin sweep, the code-box reflow, the box restyle)
     ran AFTER endEditBlock — its own undo step: the first Ctrl+Z only moved the
     box sideways, the second undid the action. Since July (8db90ba).
  3. (2026-11-23, user: Backspace ×2 on a list item, Ctrl+Z → caret jumps to
     the line below) Qt writes that caret only at the block's first TEXT
     change; an action that changes only block formats (indent, list on/off,
     Qt's own Backspace-outdent) records none, and undoing it puts the caret
     at the start of the NEXT line — invisible on the note's last line, where
     every case here used to run. Each case now runs with a line below too.
  4. (re-comb 2026-11-23, K-24) a deletion that leaves a sub-item without its
     parent: the sub-item was moved up by a DEFERRED pass (_promote_orphans,
     a timer after the edit) in a block of its own, opened at position 0 —
     the first Ctrl+Z only re-indented the child and threw the caret to the
     note's start.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_undo1_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + detail if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat, QTextBlockFormat, QTextCharFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app._code_blocks = True
K = Qt.Key; M = Qt.KeyboardModifier
DISC = QTextListFormat.Style.ListDisc


def key(te, k, m=M.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents()


def caret(te):
    c = te.textCursor()
    return (c.blockNumber(), c.positionInBlock())


def place(te, bn, col, sel=0):
    b = te.document().findBlockByNumber(bn)
    c = QTextCursor(b); c.setPosition(b.position() + col)
    if sel:
        c.setPosition(b.position() + col + sel, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)


def plain(n, te):
    QTest.keyClicks(te, "naslov"); key(te, K.Key_Return); QTest.keyClicks(te, "red teksta")


def checklist(n, te, items=("a", "b")):
    """'naslov' + checklist items; caret at the end of the last item."""
    QTest.keyClicks(te, "naslov"); key(te, K.Key_Return)
    for i, t in enumerate(items):
        if i == 0:
            QTest.keyClicks(te, t); te.toggle_checklist()
        else:
            key(te, K.Key_Return); QTest.keyClicks(te, t)
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)


def select_span(te, b1, c1, b2, c2):
    d = te.document()
    c = QTextCursor(d); c.setPosition(d.findBlockByNumber(b1).position() + c1)
    c.setPosition(d.findBlockByNumber(b2).position() + c2, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)


def parent_selected(n, te):
    """'naslov', parent 'P' with child 'c'; selected: from the end of 'naslov'
    to the end of 'P' — deleting it leaves 'c' without a parent (cause 4)."""
    checklist(n, te, ("P", "c")); key(te, K.Key_Tab)
    select_span(te, 0, 6, 1, 3)


def check_row(te, bn):
    te.toggle_checkbox(te.document().findBlockByNumber(bn).position())


def paste(te, html=None, text=None):
    md = QMimeData()
    if html: md.setHtml(html)
    if text: md.setText(text)
    te.insertFromMimeData(md)


def add_line_below(te):
    """A plain 'kraj' line at the very end, caret and selection kept — so the
    action's line is not the note's last (see the module doc, cause 3)."""
    cur = te.textCursor(); anchor, pos = cur.anchor(), cur.position()
    c = QTextCursor(te.document()); c.movePosition(QTextCursor.MoveOperation.End)
    c.insertBlock(QTextBlockFormat(), QTextCharFormat()); c.insertText("kraj", QTextCharFormat())
    keep = QTextCursor(te.document()); keep.setPosition(anchor)
    keep.setPosition(pos, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(keep)


def case(name, setup, action):
    for below in (False, True):
        label = name + (" [line below]" if below else "")
        for e in list(app.notes.values()):     # stay under the active-note limit
            e.hide(); e.deleteLater()
        app.notes.clear()
        n = app.create_new_note(); te = n.text_edit
        n.show(); QApplication.processEvents(); te.setFocus()
        setup(n, te); QApplication.processEvents()
        if below:
            add_line_below(te); QApplication.processEvents()
        te.document().clearUndoRedoStacks()
        h0, c0 = te.toHtml(), caret(te)
        action(n, te); QApplication.processEvents()
        if te.toHtml() == h0:
            check(f"{label}: the action changed something (test setup)", False); n.hide(); continue
        key(te, K.Key_Z, M.ControlModifier)
        check(f"{label}: one Ctrl+Z restores the note", te.toHtml() == h0)
        check(f"{label}: Ctrl+Z puts the caret back", caret(te) == c0,
              f"before {c0}, after undo {caret(te)}")
        n.hide()


# controls — Qt's own editing already behaves
case("typing", plain, lambda n, te: QTest.keyClicks(te, "xyz"))
case("Enter in plain text", plain, lambda n, te: key(te, K.Key_Return))
# checklist
case("☑ on a line", plain, lambda n, te: n._toggle_checklist())
case("☑ off an item", checklist, lambda n, te: n._toggle_checklist())
case("Enter at the end of an item", checklist, lambda n, te: key(te, K.Key_Return))
case("Enter in the middle of an item",
     lambda n, te: (checklist(n, te, ("abcd",)), place(te, 1, 4)),
     lambda n, te: key(te, K.Key_Return))
case("Enter on an empty item (leave the list)",
     lambda n, te: (checklist(n, te), key(te, K.Key_Return)),
     lambda n, te: key(te, K.Key_Return))
case("Enter in front of the box",
     lambda n, te: (checklist(n, te), place(te, 2, 0)),
     lambda n, te: key(te, K.Key_Return))
case("Backspace on an empty item",
     lambda n, te: (checklist(n, te), key(te, K.Key_Return)),
     lambda n, te: key(te, K.Key_Backspace))
case("2nd Backspace (plain line indent → edge)",
     lambda n, te: (checklist(n, te), place(te, 2, 2), key(te, K.Key_Backspace)),
     lambda n, te: key(te, K.Key_Backspace))
case("Backspace at a bullet item's start (bullet off)",
     lambda n, te: (plain(n, te), n._fmt_bullet(DISC), place(te, 1, 0)),
     lambda n, te: key(te, K.Key_Backspace))
def two_bullets(n, te):
    """'prvi' / 'drugi' bullet items, caret at the start of 'drugi'. (Tab on a
    bullet item moves it a level in since K-50 — never the first item, so the
    case needs one above.)"""
    QTest.keyClicks(te, "prvi"); n._fmt_bullet(DISC); key(te, K.Key_Return)
    QTest.keyClicks(te, "drugi"); place(te, 1, 0)


case("Tab in a bullet item (a level in, K-50)", two_bullets,
     lambda n, te: key(te, K.Key_Tab))
case("Shift+Tab in a bullet item (a level out, K-50)",
     lambda n, te: (two_bullets(n, te), key(te, K.Key_Tab)),
     lambda n, te: key(te, K.Key_Backtab, M.ShiftModifier))
case("Backspace right of the box (box off, text kept)",
     lambda n, te: (checklist(n, te), place(te, 2, 2)),
     lambda n, te: key(te, K.Key_Backspace))
case("clicking a box", checklist, lambda n, te: check_row(te, 2))
case("Tab (indent an item)", checklist, lambda n, te: key(te, K.Key_Tab))
case("Shift+Tab (outdent)",
     lambda n, te: (checklist(n, te), key(te, K.Key_Tab)),
     lambda n, te: key(te, K.Key_Backtab, M.ShiftModifier))
case("Alt+Up (move an item)", checklist, lambda n, te: key(te, K.Key_Up, M.AltModifier))
case("Alt+Down (move an item)",
     lambda n, te: (checklist(n, te), place(te, 1, 3)),
     lambda n, te: key(te, K.Key_Down, M.AltModifier))
case("dragging an item (move_range)", checklist, lambda n, te: te.move_range(2, 2, 1))
case("Backspace in a checked row (deletes it)",
     lambda n, te: (checklist(n, te), check_row(te, 2), place(te, 2, 3)),
     lambda n, te: key(te, K.Key_Backspace))
case("Delete over a selection reaching a checked row",
     lambda n, te: (checklist(n, te, ("a", "b", "c")), check_row(te, 2), place(te, 1, 2, 5)),
     lambda n, te: key(te, K.Key_Delete))
case("Delete over a selection taking a parent", parent_selected,
     lambda n, te: key(te, K.Key_Delete))
case("Backspace over a selection taking a parent", parent_selected,
     lambda n, te: key(te, K.Key_Backspace))
case("Ctrl+X over a selection taking a parent", parent_selected,
     lambda n, te: key(te, K.Key_X, M.ControlModifier))
case("typing over a selection taking a parent", parent_selected,
     lambda n, te: QTest.keyClicks(te, "z"))
case("Delete joining a checklist row (K-25)",
     lambda n, te: (checklist(n, te), place(te, 0, 6)),
     lambda n, te: key(te, K.Key_Delete))
# bullets
case("bullet on", plain, lambda n, te: n._fmt_bullet(DISC))
case("Enter on an empty bullet (leave the list)",
     lambda n, te: (plain(n, te), n._fmt_bullet(DISC), key(te, K.Key_Return)),
     lambda n, te: key(te, K.Key_Return))
# code
case("{ } code block on", plain, lambda n, te: n._toggle_code_block())
case("{ } code block off",
     lambda n, te: (plain(n, te), n._toggle_code_block()),
     lambda n, te: n._toggle_code_block())
case("Enter in a code block",
     lambda n, te: (plain(n, te), n._toggle_code_block()),
     lambda n, te: key(te, K.Key_Return))
case("Ctrl+Enter (leave a code block)",
     lambda n, te: (plain(n, te), n._toggle_code_block()),
     lambda n, te: key(te, K.Key_Return, M.ControlModifier))
case("inline code on a selection",
     lambda n, te: (plain(n, te), place(te, 1, 0, 3)),
     lambda n, te: n._toggle_inline_code())
# formatting a selection
case("B on a selection", lambda n, te: (plain(n, te), place(te, 1, 0, 3)),
     lambda n, te: n._fmt_bold())
case("colour on a selection", lambda n, te: (plain(n, te), place(te, 1, 0, 3)),
     lambda n, te: n._apply_text_color("#e53935"))
case("default colour on a selection",
     lambda n, te: (plain(n, te), place(te, 1, 0, 3), n._apply_text_color("#e53935"),
                    place(te, 1, 0, 3)),
     lambda n, te: n._apply_default_text_color())
case("size on a selection", lambda n, te: (plain(n, te), place(te, 1, 0, 3)),
     lambda n, te: n._apply_font_size(24))
case("B on a selection in a note with a checked row",
     lambda n, te: (checklist(n, te), check_row(te, 2), place(te, 0, 0, 3)),
     lambda n, te: n._fmt_bold())
# paste
case("pasting plain text", plain, lambda n, te: paste(te, text="zalijepljeno"))
case("pasting HTML", plain, lambda n, te: paste(te, html="<b>debelo</b> i <i>koso</i>"))
case("pasting into an item", checklist, lambda n, te: paste(te, text="x\ny"))

# cause 4 joined the deletion's step — redo and undo again must still agree
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.show(); QApplication.processEvents(); te.setFocus()
parent_selected(n, te); QApplication.processEvents()
te.document().clearUndoRedoStacks()
h0 = te.toHtml(); key(te, K.Key_Delete); QApplication.processEvents(); h1 = te.toHtml()
key(te, K.Key_Z, M.ControlModifier); key(te, K.Key_Y, M.ControlModifier)
check("parent deleted → Ctrl+Z → Ctrl+Y: the deletion and the promotion are back", te.toHtml() == h1)
key(te, K.Key_Z, M.ControlModifier)
check("…and Ctrl+Z again restores the parent", te.toHtml() == h0)
check("…in one step (nothing left to undo)", not te.document().isUndoAvailable())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
