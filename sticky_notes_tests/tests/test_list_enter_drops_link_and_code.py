"""Enter at the END of a link or of inline code starts the next item plain, in
a checklist and in a bullet list — as a plain line already does (the Enter
branch for plain text drops inline code on purpose; a link never extends).

Review 2026-11 re-comb (2026-11-23):
  K-23 — the checklist Enter carried the text colour into the new item
         (b0488e2) and a link's colour is a text colour: the next item was
         typed link blue without being a link.
  K-26 — the checklist Enter built the new box and space from the caret's
         format, inline code included: the box was painted as a code chip and
         the typing went on as inline code; a bullet's Enter (Qt's own) also
         carried the chip on.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_enterlc_")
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
from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
K = Qt.Key
RED = "#e53935"


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def key(te, k):
    QTest.keyClick(te, k); QApplication.processEvents()


def to_end(te):
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)


def paste_link(te):
    md = QMimeData(); md.setHtml('<a href="https://example.com">link</a>')
    te.insertFromMimeData(md); to_end(te)


def inline_x(n, te):
    """Type 'x' and make it inline code; caret after it."""
    QTest.keyClicks(te, "x")
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c); n._toggle_inline_code(); to_end(te)


def frags(block):
    out = []; it = block.begin()
    while not it.atEnd():
        f = it.fragment(); it += 1; out.append((f.text().replace("\u00a0", " "), f.charFormat()))
    return out


def typed(te):
    """'dalje' typed into the new last line — the format of its first letter
    (later letters may split off into their own fragment)."""
    QTest.keyClicks(te, "dalje"); QApplication.processEvents()
    b = te.document().lastBlock()
    at = b.position() + b.text().replace("\u00a0", " ").find("dalje")
    c = QTextCursor(te.document()); c.setPosition(at)
    c.setPosition(at + 1, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat()


def plain_ink(te, f):
    return (f is not None and not f.isAnchor() and not te._is_inline_code(f)
            and (f.foreground().style() == Qt.BrushStyle.NoBrush
                 or f.foreground().color().name() == te.checkbox_text_color.lower()
                 or f.foreground().color().name() == QColor_name(te)))


def QColor_name(te):
    from PyQt6.QtGui import QColor
    return QColor(te.checkbox_text_color).name()


def checklist_with(n, te, fill):
    QTest.keyClicks(te, "naslov"); key(te, K.Key_Return)
    QTest.keyClicks(te, "vidi "); te.toggle_checklist(); to_end(te)
    fill(n, te)


def bullet_with(n, te, fill):
    QTest.keyClicks(te, "vidi "); n._fmt_bullet(QTextListFormat.Style.ListDisc); to_end(te)
    fill(n, te)


# ── K-23: link at the end of a checklist item ─────────────────────────────────
n, te = fresh(); checklist_with(n, te, lambda n, te: paste_link(te))
key(te, K.Key_Return)
check("checklist, after a link: a new item", te.document().lastBlock().text().replace("\u00a0", " ") == CHECK_EMPTY + " ")
f = typed(te)
check("checklist, after a link: the new item is typed in the ink, not link blue", plain_ink(te, f),
      (f.foreground().color().name(), f.foreground().style().name, f.isAnchor(), f.fontFamilies()) if f is not None else "")

# the colour carry itself still works (b0488e2)
n, te = fresh(); QTest.keyClicks(te, "naslov"); key(te, K.Key_Return)
n._apply_text_color(RED); QTest.keyClicks(te, "crveno"); te.toggle_checklist(); to_end(te)
key(te, K.Key_Return); f = typed(te)
check("checklist, red text: Enter still carries the red", f is not None and f.foreground().color().name() == RED)

# ── K-26: inline code at the end of a checklist item ─────────────────────────
n, te = fresh(); checklist_with(n, te, inline_x)
key(te, K.Key_Return)
box = frags(te.document().lastBlock())[0][1]
check("checklist, after inline code: the new box is not a code chip", not te._is_inline_code(box))
check("checklist, after inline code: the new box is not monospace",
      box.fontFamilies() != ["Monospace"] and "Monospace" not in (box.fontFamilies() or []))
f = typed(te)
check("checklist, after inline code: typing is plain, not inline code", plain_ink(te, f),
      str((f.background().style(), f.fontFamilies())) if f is not None else "")

# ── K-26: inline code at the end of a bullet item ────────────────────────────
n, te = fresh(); bullet_with(n, te, inline_x)
key(te, K.Key_Return)
check("bullet, after inline code: a new bullet item", te.document().lastBlock().textList() is not None)
f = typed(te)
check("bullet, after inline code: typing is plain, not inline code",
      f is not None and not te._is_inline_code(f) and "Monospace" not in (f.fontFamilies() or []),
      str((f.background().style(), f.fontFamilies())) if f is not None else "")

# ── reference: a plain line already behaves ──────────────────────────────────
n, te = fresh(); QTest.keyClicks(te, "vidi "); inline_x(n, te)
key(te, K.Key_Return); f = typed(te)
check("plain line, after inline code: typing is plain (reference)",
      f is not None and not te._is_inline_code(f))

# ── Enter in the MIDDLE of inline code still splits it as code text ──────────
n, te = fresh(); checklist_with(n, te, lambda n, te: None)
QTest.keyClicks(te, "ab"); c = te.textCursor()
c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, 2); te.setTextCursor(c)
n._toggle_inline_code()
b = te.document().lastBlock(); c = QTextCursor(b); c.setPosition(b.position() + len(b.text().replace("\u00a0", " ")) - 1); te.setTextCursor(c)
key(te, K.Key_Return)
rest = frags(te.document().lastBlock())
check("checklist, Enter inside a chip: the moved 'b' keeps being inline code",
      any(t == "b" and te._is_inline_code(f) for t, f in rest), str([(t, f.background().style()) for t, f in rest]))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
