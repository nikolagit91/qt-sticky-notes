"""Lists and code (user decision 2026-11-23, review 2026-11 K-31…K-33):

INLINE code inside a list item stays — and draws right:
  K-31  inline code on an item's FIRST word: the box is drawn from the first
        letter's font, Monospace → a tiny box. The box takes that letter's
        size, never the code font.
  K-32  a bullet item ending in inline code + Enter: the new item's BLOCK char
        format stayed Monospace (K-26 cleaned only the typing format), and the
        marker is drawn from it → wider disc, sitting further left.
A CODE BLOCK and a list exclude each other (K-33: boxes tiny and dark on the
dark box, markers outside it, Enter leaving it with invisible code-coloured
text): { } does nothing on a list row, ☑ / bullet do nothing in a code block,
and those buttons are greyed out there. Turning either OFF still works, so
an older note that has both can be cleaned up.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_listcode_")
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
from sticky_notes.widgets import CODE_FONT_FAMILY, CHECK_BOX_DRAW_SCALE, _CODE_MARK_BG

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
K = Qt.Key
DISC = QTextListFormat.Style.ListDisc


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def key(te, k):
    QTest.keyClick(te, k); QApplication.processEvents()


def sel(te, bn, a, b=None):
    blk = te.document().findBlockByNumber(bn); c = QTextCursor(blk)
    c.setPosition(blk.position() + a)
    if b is not None:
        c.setPosition(blk.position() + b, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c); QApplication.processEvents()


def end(te):
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
    QApplication.processEvents()


def block(te, bn):
    return te.document().findBlockByNumber(bn)


def drawn_box(te, bn):
    for r in block(te, bn).layout().formats():
        if r.start == 0:
            return r.format
    return None


def checklist(n, te, *texts):
    QTest.keyClicks(te, "naslov"); key(te, K.Key_Return)
    for i, t in enumerate(texts):
        if i == 0:
            QTest.keyClicks(te, t); te.toggle_checklist(); end(te)
        else:
            key(te, K.Key_Return); QTest.keyClicks(te, t)


def bullets(n, te, *texts):
    for i, t in enumerate(texts):
        if i == 0:
            QTest.keyClicks(te, t); n._fmt_bullet(DISC); end(te)
        else:
            key(te, K.Key_Return); QTest.keyClicks(te, t)


# ── K-31: inline code on the first word keeps a normal box ───────────────────
n, te = fresh(); checklist(n, te, "kruh i mlijeko")
sel(te, 1, 2, 6); n._toggle_inline_code(); QApplication.processEvents()
f = drawn_box(te, 1)
check("inline code on the first word: the box is not drawn in the code font",
      f is not None and CODE_FONT_FAMILY not in (f.fontFamilies() or []), f.fontFamilies() if f else None)
pt = te.document().defaultFont().pointSizeF()
check("…and still at 1.15× the text size",
      f is not None and abs(f.fontPointSize() - pt * CHECK_BOX_DRAW_SCALE) < 0.6, f.fontPointSize() if f else None)

# ── K-32: bullet + inline code at the end + Enter → a normal marker ──────────
n, te = fresh(); bullets(n, te, "prvi", "drugi kod")
sel(te, 1, 6, 9); n._toggle_inline_code(); end(te)
key(te, K.Key_Return); QTest.keyClicks(te, "treci")
bf = block(te, 2).charFormat()
check("bullet, Enter after inline code: the new item's marker font is not the code font",
      CODE_FONT_FAMILY not in (bf.fontFamilies() or []), bf.fontFamilies())
check("…and it carries no chip background", bf.background().style() == Qt.BrushStyle.NoBrush)
n, te = fresh(); checklist(n, te, "drugi kod")
sel(te, 1, 8, 11); n._toggle_inline_code(); end(te)
key(te, K.Key_Return)
bf = block(te, 2).charFormat()
check("checklist, Enter after inline code: the new row's block format is not code either",
      CODE_FONT_FAMILY not in (bf.fontFamilies() or []) and bf.background().style() == Qt.BrushStyle.NoBrush,
      (bf.fontFamilies(), bf.background().style()))

# ── K-33: { } does nothing on list rows ──────────────────────────────────────
for label, make in (("bullet row", lambda n, te: bullets(n, te, "b1", "b2")),
                    ("checklist row", lambda n, te: checklist(n, te, "a", "b"))):
    n, te = fresh(); make(n, te); sel(te, 1, 1)
    html = te.toHtml(); n._toggle_code_block()
    check(f"{{ }} on a {label}: nothing changes", te.toHtml() == html)
    check(f"…the {{ }} button is greyed out on a {label}", not n.btn_code.isEnabled())
    n._code_block_shortcut(); QApplication.processEvents()
    check(f"…Ctrl+Shift+M does nothing either ({label})", te.toHtml() == html)

n, te = fresh(); QTest.keyClicks(te, "obican"); key(te, K.Key_Return); bullets(n, te, "b1")
c = te.textCursor(); c.setPosition(0); c.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); html = te.toHtml(); n._toggle_code_block()
check("{ } over plain + list lines: nothing changes (no half-done code)", te.toHtml() == html)

# ── ☑ / bullet do nothing inside a code block ────────────────────────────────
n, te = fresh(); QTest.keyClicks(te, "kod"); n._toggle_code_block(); QApplication.processEvents()
html = te.toHtml()
n._toggle_checklist(); QApplication.processEvents()
check("☑ in a code block: nothing changes", te.toHtml() == html)
n._fmt_bullet(DISC); QApplication.processEvents()
check("bullet in a code block: nothing changes", te.toHtml() == html)
n._update_toolbar_state()
check("…☑ and bullet buttons are greyed out in a code block",
      not n.btn_check.isEnabled() and not n.btn_bullet.isEnabled())

# ── K-37 (re-comb 2026-11-24): a selection that STARTS on a list row and reaches
# a code line — the K-33 check looked at the first line only, so ☑ / bullet
# turned the code line into a list ("☐ kod" in the box) ────────────────────
def list_then_code(n, te, kind):
    if kind == "bullet":
        bullets(n, te, "stavka")
    else:
        QTest.keyClicks(te, "stavka"); te.toggle_checklist(); end(te)
    key(te, K.Key_Return); key(te, K.Key_Return)          # out of the list
    QTest.keyClicks(te, "kod"); n._toggle_code_block(); QApplication.processEvents()


def select_all(te):
    c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
    QApplication.processEvents()


def code_line_is_list(te):
    b = te.document().lastBlock()
    return b.textList() is not None or b.text().startswith(("☐", "☑"))


for kind in ("bullet", "check"):
    for act in ("☑", "bullet"):
        n, te = fresh(); list_then_code(n, te, kind)
        select_all(te)
        if act == "☑" and kind == "check":
            continue          # that is a REMOVAL — covered below
        if act == "☑":
            n._toggle_checklist()
        else:
            n._fmt_bullet(DISC)
        QApplication.processEvents()
        check(f"{kind} row + code line selected, {act}: the code line is not made a list",
              not code_line_is_list(te), te.toPlainText())
n, te = fresh(); list_then_code(n, te, "bullet"); select_all(te); n._update_toolbar_state()
check("…☑ is greyed out over a bullet row + code (it could only add a list)",
      not n.btn_check.isEnabled())
# removing a list still works across code
n, te = fresh(); list_then_code(n, te, "check"); select_all(te); n._update_toolbar_state()
check("checklist row + code selected: ☑ stays enabled (it removes the checklist)",
      n.btn_check.isEnabled())
n._toggle_checklist(); QApplication.processEvents()
check("…and ☑ removes it", not block(te, 0).text().startswith("☐"), block(te, 0).text())
n, te = fresh(); list_then_code(n, te, "bullet"); select_all(te)
n._fmt_bullet(None); QApplication.processEvents()
check("bullet row + code selected: removing the bullet still works",
      block(te, 0).textList() is None)

# ── a greyed-out button must LOOK greyed out (GNOME 2026-11-24: "only { } looks
# different") — measured: a disabled ☑ drew pixel-for-pixel like an enabled
# one (darkest ink 145 both), so "greyed out" above was only a flag. And a
# disabled { } still wore the checked highlight. Pixels, not isEnabled(). ──
from PyQt6.QtGui import QColor


def shot(btn):
    """The button as drawn IN the note (a lone grab has no background)."""
    n = btn.window()
    from PyQt6.QtCore import QRect
    return n.grab(QRect(btn.mapTo(n, btn.rect().topLeft()), btn.size())).toImage()


def contrast(btn):
    """How far the glyph's strongest pixel stands from the note behind it."""
    img = shot(btn)
    bg = QColor(img.pixel(1, 1)).lightness()
    return max(abs(QColor(img.pixel(x, y)).lightness() - bg)
               for x in range(img.width()) for y in range(img.height()))


for theme_name in ("light", "dark"):
    app._theme = theme_name; app._apply_theme_live(theme_name); QApplication.processEvents()
    n, te = fresh(); list_then_code(n, te, "bullet")
    sel(te, 0, 2); n._update_toolbar_state()
    on = contrast(n.btn_check)
    select_all(te); n._update_toolbar_state()
    off = contrast(n.btn_check)
    check(f"{theme_name}: a disabled ☑ is visibly fainter than an enabled one",
          not n.btn_check.isEnabled() and off <= on * 0.6, f"glyph contrast enabled {on}, disabled {off}")
    mid = lambda b: QColor(shot(b).pixel(4, b.height() // 2)).name()   # left of the glyph
    corner, under = mid(n.btn_code), mid(n.btn_bold)                   # vs an idle button
    check(f"{theme_name}: a disabled {{ }} wears no checked highlight",
          not n.btn_code.isEnabled() and corner == under, (n.btn_code.isEnabled(), corner, under))
app._theme = "light"; app._apply_theme_live("light"); QApplication.processEvents()

# ── controls: plain lines, and turning OFF still works ───────────────────────
n, te = fresh(); QTest.keyClicks(te, "obican"); n._update_toolbar_state()
check("plain line: { }, ☑ and bullet are enabled",
      n.btn_code.isEnabled() and n.btn_check.isEnabled() and n.btn_bullet.isEnabled())
n._toggle_code_block(); QApplication.processEvents()
check("plain line: { } still makes a code block", te._is_code_block(block(te, 0)))

n, te = fresh(); bullets(n, te, "stari")          # an OLD note: a bullet row that is also code
c = QTextCursor(block(te, 0)); bfmt = c.blockFormat(); bfmt.setBackground(_CODE_MARK_BG); c.setBlockFormat(bfmt)
sel(te, 0, 2); n._toggle_code_block(); QApplication.processEvents()
check("old note, code + bullet row: { } turns the code OFF", not te._is_code_block(block(te, 0)))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
