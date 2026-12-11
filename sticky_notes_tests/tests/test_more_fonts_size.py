"""Guard (K-148): "More fonts…" (QFontDialog) sets a size the way the size
popup does, and opens at the selection's own family and size.

Before (review 2026-12, pass 3 comb 3):
  * the size was merged straight onto the selection: the FIRST list item's
    marker kept its old size (13 beside 40pt text) and the list got no marker
    room (margin 0 instead of 15 / 45 px — a big "1." ran off the edge, K-12);
  * the dialog opened at the default font's size, not the selection's, so
    changing ONLY the family of a 30pt heading shrank it to that size.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k148_")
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
def check(name, cond, info=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}" + (f"   {info}" if info and not cond else ""))
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QFontDialog
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat, QFont
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(420, 300); n.show(); app.processEvents(); te.setFocus()

def settle():
    for _ in range(3):
        app.processEvents()

seen = {}
def dialog(change):
    """QFontDialog.getFont stand-in: records the font it was opened with and
    returns it changed by `change` (what the user did in the dialog)."""
    def fake(initial, *a, **k):
        seen["family"], seen["size"] = initial.family(), initial.pointSize()
        f = QFont(initial); change(f)
        return f, True
    QFontDialog.getFont = staticmethod(fake)

def select_all():
    c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)

def lines(*words):
    te.clear(); settle()
    for i, w in enumerate(words):
        if i:
            QTest.keyClick(te, Qt.Key.Key_Return)
        QTest.keyClicks(te, w)
    settle()

def build_list(style):
    lines("aaa", "bbb", "ccc"); select_all()
    n._fmt_bullet(style); settle(); select_all()

def state():
    out, b = [], te.document().begin()
    while b.isValid():
        c = QTextCursor(b); c.movePosition(QTextCursor.MoveOperation.NextCharacter)
        out.append((round(c.charFormat().fontPointSize()), round(b.charFormat().fontPointSize()),
                    round(b.blockFormat().leftMargin(), 1)))
        b = b.next()
    return out

def size_at(pos):
    c = QTextCursor(te.document()); c.setPosition(pos + 1)
    return round(c.charFormat().fontPointSize()), c.charFormat().fontFamilies()

# 1) a size over a list: markers and room as the size popup gives them
for style in (QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListDecimal):
    build_list(style); n._apply_font_size(40, te.textCursor()); settle()
    want = state()
    build_list(style); dialog(lambda f: f.setPointSize(40)); n._open_full_font_picker(); settle()
    got = state()
    check(f"{style.name}: every marker follows the size", all(m == 40 for _, m, _ in got), got)
    check(f"{style.name}: same marker room as the size popup", got == want, (got, want))
    QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); settle()
    check(f"{style.name}: one Ctrl+Z takes the whole pick back",
          all(t == 13 or t == 0 for t, _, _ in state()) and te.document().begin().textList() is not None,
          state())

# 2) the dialog opens at the selection's family and size
lines("Naslov"); select_all(); n._apply_font_size(30, te.textCursor()); settle(); select_all()
n._update_toolbar_state(); dialog(lambda f: None); n._open_full_font_picker(); settle()
check("dialog opens at the selection's size", seen.get("size") == 30, seen)
check("dialog opens at the note's family", seen.get("family") == n._current_font_family, seen)

# 3) only the family changed: the size stays
lines("Naslov"); select_all(); n._apply_font_size(30, te.textCursor()); settle(); select_all()
n._update_toolbar_state(); dialog(lambda f: f.setFamily("DejaVu Serif")); n._open_full_font_picker(); settle()
check("family-only pick keeps a 30pt heading at 30", size_at(2)[0] == 30, size_at(2))
check("family-only pick sets the family", size_at(2)[1] == ["DejaVu Serif"], size_at(2))

# 4) a mixed-size selection keeps its sizes when only the family changes
lines("Naslov", "tekst")
c = te.textCursor(); c.setPosition(0); c.setPosition(6, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c)
n._apply_font_size(30, c); settle(); select_all(); n._update_toolbar_state()
dialog(lambda f: f.setFamily("DejaVu Serif")); n._open_full_font_picker(); settle()
body = te.document().findBlockByNumber(1).position()
check("mixed selection: heading stays 30", size_at(2)[0] == 30, size_at(2))
check("mixed selection: body keeps its size", size_at(body + 1)[0] == 13, size_at(body + 1))

# 5) no selection, empty bullet item: its marker follows (K-14/K-29, unchanged)
te.clear(); settle(); n._fmt_bullet(QTextListFormat.Style.ListDisc); settle()
dialog(lambda f: f.setPointSize(40)); n._open_full_font_picker(); settle()
check("empty item: marker follows the size", round(te.document().begin().charFormat().fontPointSize()) == 40,
      te.document().begin().charFormat().fontPointSize())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
