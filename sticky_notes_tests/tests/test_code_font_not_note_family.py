"""Guard (review 2026-11 K-35, user report 2026-11-24 "small boxes in this
note, a new note is fine"): the CODE font never becomes the note's font.

Root cause (measured): the toolbar mirrors the caret's font into the note's
family (_current_font_family). With the caret in code that is Monospace — and
the note's family is what is saved (font_family) and what a re-ink (theme
flip, the auto theme, a colour, a restart) hands the editor as the family to
return to when code is turned off. So once the caret had stood in code, code
turned off stayed Monospace, and so did the text typed after it — the note
went monospace for good.

Since K-261 (review 2026-12) the note's family changes only by a pick; the
caret's font is mirrored into _shown_font_family, where the font list opens.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_cfnf_")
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
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CODE_FONT_FAMILY

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app._code_blocks = True


def fresh():
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def caret(te, where):
    c = te.textCursor(); c.movePosition(where); te.setTextCursor(c)
    QApplication.processEvents()


def last_line_family(te):
    b = te.document().lastBlock()
    c = QTextCursor(b); c.setPosition(b.position() + 1)
    return c.charFormat().fontFamilies()


# ── code block: the caret stands in it, then a re-ink ────────────────────────
n, te = fresh()
family = n._current_font_family
check("setup: the note's family is not the code font", family != CODE_FONT_FAMILY, family)
te.insertPlainText("tekst\nkod")
te.toggle_code_block()
caret(te, QTextCursor.MoveOperation.Start)
caret(te, QTextCursor.MoveOperation.End)          # back into the code
n._apply_ink()                                     # theme flip / colour / restart
check("caret in a code block: the note's family is unchanged",
      n._current_font_family == family, n._current_font_family)
check("…the saved family is the note's, not the code font",
      n.get_data()["font_family"] == family, n.get_data()["font_family"])
check("…code is turned off into the note's family",
      te.code_revert_family == family, te.code_revert_family)
te.toggle_code_block(); QApplication.processEvents()
check("…the un-coded line is in the note's family", last_line_family(te) == [family],
      last_line_family(te))
n.hide()

# ── inline code: the caret stands in it ──────────────────────────────────────
n, te = fresh()
family = n._current_font_family
te.toggle_inline_code(); QTest.keyClicks(te, "x = 1"); QApplication.processEvents()
n._apply_ink()
check("caret in inline code: the note's family is unchanged",
      n._current_font_family == family, n._current_font_family)
check("…the saved family is the note's", n.get_data()["font_family"] == family,
      n.get_data()["font_family"])
n.hide()

# ── a family the user PICKS is the note's ───
n, te = fresh()
QTest.keyClicks(te, "abc")
n._apply_font_family("DejaVu Serif"); QApplication.processEvents()
check("a picked family becomes the note's", n.get_data()["font_family"] == "DejaVu Serif",
      n.get_data()["font_family"])
n.hide()

# ── a selection that touches code but ends (its caret) in plain text ─────────
# (review 2026-12 K-245: Ctrl+A over a code block and a plain line)
def lines(*kinds):
    """A note of plain ("t"), empty ("") and code ("k", empty: "K") lines."""
    n, te = fresh()
    te.setPlainText("\n".join({"t": "tekst", "k": "kod"}.get(x, "") for x in kinds))
    for i, x in enumerate(kinds):
        if x in ("k", "K"):
            c = QTextCursor(te.document().findBlockByNumber(i)); te.setTextCursor(c); te.toggle_code_block()
    QApplication.processEvents()
    code = [te._is_code_block(te.document().findBlockByNumber(i)) for i in range(te.document().blockCount())]
    check(f"setup: lines {kinds}", code == [x in ("k", "K") for x in kinds], code)
    return n, te


def pick(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c); QApplication.processEvents()


def edges(te, i):
    b = te.document().findBlockByNumber(i); return b.position(), b.position() + b.length() - 1


for kinds in (("k", "t"), ("", "k", "t"), ("", "", "k", "t"), ("", "K", "t"), ("", "K", "k"), ("K", "t")):
    n, te = lines(*kinds); n._shown_font_family = family
    te.selectAll(); QApplication.processEvents()
    check(f"Ctrl+A over {kinds}: the font list's font is unchanged", n._shown_font_family == family,
          n._shown_font_family)
    check("…and the saved one", n.get_data()["font_family"] == family, n.get_data()["font_family"])
    n.hide()

n, te = lines("t", "k"); n._shown_font_family = family
pick(te, edges(te, 1)[1], edges(te, 0)[1])          # dragged back to the end of the line above
check("from code back to the end of the line above: unchanged", n._shown_font_family == family,
      n._shown_font_family)
n.hide()
n, te = lines("", "K", "k"); n._shown_font_family = family
pick(te, 0, edges(te, 1)[1])                        # only empty lines, the code just below them
check("empty lines above code: unchanged", n._shown_font_family == family, n._shown_font_family)
n.hide()

# the same in a table: an empty cell ends in Qt's own mark, not in a line break
n, te = fresh()
from PyQt6.QtCore import QMimeData
md = QMimeData(); md.setHtml("<table><tr><td></td><td>kod</td></tr><tr><td></td><td>x</td></tr></table>")
te.insertFromMimeData(md); QApplication.processEvents()
b = te.document().begin()
while QTextCursor(b).currentTable() is None: b = b.next()
t = QTextCursor(b).currentTable()
te.setTextCursor(t.cellAt(0, 1).firstCursorPosition()); te.toggle_code_block(); QApplication.processEvents()
check("setup: a code cell beside an empty one", te._is_code_block(t.cellAt(0, 1).firstCursorPosition().block())
      and not te._is_code_block(t.cellAt(0, 0).firstCursorPosition().block()))
n._shown_font_family = family
pick(te, t.cellAt(0, 0).firstCursorPosition().position(), t.cellAt(1, 0).lastCursorPosition().position())
check("a column of empty cells beside code: unchanged", n._shown_font_family == family, n._shown_font_family)
n.hide()

# …while a selection of plain text still shows its font
n, te = lines("t", "k", "t")
pick(te, *edges(te, 0)); n._apply_font_family("DejaVu Serif"); pick(te, edges(te, 2)[1], edges(te, 2)[1])
n._shown_font_family = family
pick(te, *edges(te, 0))
check("plain text in another font, selected: the font list opens at it",
      n._shown_font_family == "DejaVu Serif", n._shown_font_family)
n._shown_font_family = family
pick(te, edges(te, 0)[0], edges(te, 1)[1])          # …also when the caret ends in the code
check("…also with the caret at the code below it",
      n._shown_font_family == "DejaVu Serif", n._shown_font_family)
n.hide()
n, te = lines("", "t")
pick(te, *edges(te, 1)); n._apply_font_family("DejaVu Serif"); n._shown_font_family = family
te.selectAll(); QApplication.processEvents()
check("…also below an empty line", n._shown_font_family == "DejaVu Serif", n._shown_font_family)
n.hide()

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
