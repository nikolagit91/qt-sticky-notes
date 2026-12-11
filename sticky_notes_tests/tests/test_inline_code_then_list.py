"""Guard (K-150): on an EMPTY note, inline code switched on (Ctrl+M / <>) and
then a list started → the new item starts PLAIN, its marker too — as a
checklist does there (review 2026-11 K-45) and as Enter starts a new item
(K-26/K-32). A colour, bold or size picked before the list still carries over
(K-19).

Before (review 2026-12, pass 3 comb 4): _fmt_bullet built the item's format
from the pending typing format (K-19) and then put the note's family over it:
the first letter typed was inline code in the NOTE font ("a" Sans, "bc"
Monospace — a mixed chip), the marker's format carried the inline marker, and
the first re-ink (note colour, theme flip, the auto theme at 20:00) wrote the
monospace into the document: one Ctrl+Z step the user never made.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k150_")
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



def runs(te):
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1
            out.append((f.text(), te._is_inline_code(f.charFormat()), f.charFormat().fontFamilies()))
        b = b.next()
    return out


for style in (QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListDecimal):
    n, te = fresh()
    fam = n._current_font_family
    n._toggle_inline_code()
    check(f"{style.name}: Ctrl+M on the empty note arms inline code",
          te._is_inline_code(te.currentCharFormat()))
    n._fmt_bullet(style); QApplication.processEvents()
    check(f"{style.name}: after the list the typing is plain (not inline)",
          not te._is_inline_code(te.currentCharFormat()), te.currentCharFormat().fontFamilies())
    check(f"{style.name}: the <> button is off", not n.btn_inline_code.isChecked())
    QTest.keyClicks(te, "abc"); QApplication.processEvents()
    r = runs(te)
    check(f"{style.name}: typed text is plain text in the note font",
          all(not inl and fams == [fam] for _, inl, fams in r), r)
    bcf = te.document().begin().charFormat()
    check(f"{style.name}: the marker's format carries no inline marker",
          not te._is_inline_code(bcf) and bcf.fontFamilies() == [fam], bcf.fontFamilies())
    check(f"{style.name}: still a list item", te.document().begin().textList() is not None)
    html, steps = te.toHtml(), te.document().availableUndoSteps()
    n._set_color("#E3F2FD"); QApplication.processEvents()
    check(f"{style.name}: a re-ink writes nothing (no Ctrl+Z step)",
          te.toHtml() == html and te.document().availableUndoSteps() == steps,
          (steps, te.document().availableUndoSteps()))
    n.hide()

# K-19 kept: what was picked before carries over, only the inline code drops.
# (No colour: Ctrl+M takes a picked colour off — code is the code colour, K-146.)
n, te = fresh()
n._fmt_bold(); n._apply_font_size(24); n._toggle_inline_code()
n._fmt_bullet(QTextListFormat.Style.ListDisc); QTest.keyClicks(te, "abc")
f = fmt_of(te, "abc")
check("K-19 kept: bold", f.fontWeight() >= 600)
check("K-19 kept: 24pt, marker too",
      round(f.fontPointSize()) == 24 and round(te.document().begin().charFormat().fontPointSize()) == 24)
check("K-19 kept: not inline code", not te._is_inline_code(f))
n.hide()

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
