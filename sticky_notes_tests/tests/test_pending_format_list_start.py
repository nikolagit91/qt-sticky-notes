"""Guard (review 2026-11 K-19, K-20): a format picked BEFORE starting a list is
what gets typed into it.

K-19 (old, since at least July): on an EMPTY note, pick red (or B), click the
bullet, type → default text. createList on the empty document resets the
editor's typing format to the block's char format, which _fmt_bullet filled
with size + family only — the pending pick lived in the typing format alone.

K-20 (since a03cd5a, 2026-10-15): pick red, start a checklist, type → the item
text is the default ink. _plain_format stamps checkbox_text_color on the new
item; before a03cd5a the picker wrote the pick INTO checkbox_text_color (the
"leak" bug), so this worked only by accident. User decision 2026-11-22: the
text takes the picked colour, the box stays in the ink, later items unchanged.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_pfl_")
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
RED = "#e53935"


def fresh():
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def fmt_of(te, word):
    i = te.toPlainText().index(word) + 1
    c = QTextCursor(te.document()); c.setPosition(i)
    c.setPosition(i + 1, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat()


def fg(f):
    return f.foreground().color().name() if f.foreground().style() != Qt.BrushStyle.NoBrush else None


def bullet(n):
    n._fmt_bullet(QTextListFormat.Style.ListDisc)


# ── K-19: empty note, pick → bullet → type ────────────────────────────────────
n, te = fresh()
n._apply_text_color(RED); bullet(n); QTest.keyClicks(te, "crveno")
check("K-19 empty note: red picked before the bullet → typed text red",
      fg(fmt_of(te, "crveno")) == RED)
check("K-19 the item is a bullet", te.document().begin().textList() is not None)
n.hide()

n, te = fresh()
n._fmt_bold(); bullet(n); QTest.keyClicks(te, "debelo")
check("K-19 empty note: B before the bullet → typed text bold",
      fmt_of(te, "debelo").fontWeight() >= 600)
n.hide()

n, te = fresh()
n._apply_font_size(24); bullet(n); QTest.keyClicks(te, "veliko")
f = fmt_of(te, "veliko")
check("K-19 size picked before the bullet still applies (24)", round(f.fontPointSize()) == 24)
check("K-19 marker follows that size (block char format 24)",
      round(te.document().begin().charFormat().fontPointSize()) == 24)
n.hide()

n, te = fresh()
bullet(n); QTest.keyClicks(te, "obicno")
check("K-19 nothing picked: bullet text has no colour of its own",
      fg(fmt_of(te, "obicno")) is None)
n.hide()

# ── K-20: pick → checklist → type ─────────────────────────────────────────────
for label, prefix in [("empty note", False), ("new line under text", True)]:
    n, te = fresh()
    if prefix:
        QTest.keyClicks(te, "x"); QTest.keyClick(te, Qt.Key.Key_Return)
    n._apply_text_color(RED); n._toggle_checklist(); QTest.keyClicks(te, "stavka")
    ink = te.checkbox_text_color
    b = te.document().findBlock(te.toPlainText().index("stavka"))
    box = QTextCursor(b); box.movePosition(QTextCursor.MoveOperation.NextCharacter,
                                           QTextCursor.MoveMode.KeepAnchor)
    check(f"K-20 {label}: red picked before the checklist → item text red",
          fg(fmt_of(te, "stavka")) == RED)
    check(f"K-20 {label}: the box stays in the note ink",
          fg(box.charFormat()) == ink)
    # Enter: the next item's box stays the ink (the old leak painted every later
    # box), but its TEXT carries the colour on, like plain text and bullets do
    # (user decision 2026-11-23).
    QTest.keyClick(te, Qt.Key.Key_Return)
    nb = te.textCursor().block()
    c = QTextCursor(nb); c.movePosition(QTextCursor.MoveOperation.NextCharacter,
                                        QTextCursor.MoveMode.KeepAnchor)
    check(f"K-20 {label}: next item's box still the ink (no leak)", fg(c.charFormat()) == ink)
    QTest.keyClicks(te, "druga")
    check(f"K-20 {label}: Enter carries the text colour into the next item",
          fg(fmt_of(te, "druga")) == RED)
    n.hide()

n, te = fresh()
n._toggle_checklist(); QTest.keyClicks(te, "obicna")
check("K-20 nothing picked: item text in the ink as before",
      fg(fmt_of(te, "obicna")) in (None, te.checkbox_text_color))
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, "sljedeca")
check("K-20 nothing picked: the next item's text in the ink too",
      fg(fmt_of(te, "sljedeca")) in (None, te.checkbox_text_color))
n.hide()

# Enter in the MIDDLE of a red item: the moved-down text keeps its own red
n, te = fresh()
n._apply_text_color(RED); n._toggle_checklist(); QTest.keyClicks(te, "prvidrugi")
c = te.textCursor(); c.setPosition(te.toPlainText().index("drugi")); te.setTextCursor(c)
QTest.keyClick(te, Qt.Key.Key_Return)
check("K-20 Enter mid-item: the moved text keeps its colour", fg(fmt_of(te, "drugi")) == RED)
n.hide()

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
