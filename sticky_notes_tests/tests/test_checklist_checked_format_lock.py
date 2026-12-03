"""Guard: formatting actions reach CHECKED checklist rows like any other text,
and the "done" look survives them — the row stays struck through and its
colour stays faded (_DONE_ALPHA). Unchecking brings the full colour back and
keeps the formatting. Covers every toolbar / shortcut formatting path:
B/I/U/S, text colour, default colour, font family, absolute and ▲▼ font size,
inline code, bullet list. (Code block: since 2026-11-23 (K-33) { } does
nothing on checklist rows — checked here; an OLDER note that has a code block
over a checklist still keeps the done look in it, built below as a load does.)

User decision 2026-11-22 (option B): formatting checked rows used to be refused
(snapshot → action → restore) — select-all + Bold left the done items thin,
which looked wrong. The TEXT of a checked row stays locked
(test_checklist_checked_locked.py, 2026-10-14).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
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

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QTextBlockFormat, QTextListFormat, QFont, QColor
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_DONE

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
note = app.create_new_note()
te = note.text_edit
doc = te.document()

def setup():
    # setPlainText inherits the current typing format — reset it, or the last
    # action's font/size leaks into the fresh text and the next one is a no-op.
    te.setCurrentCharFormat(QTextCharFormat())
    te.setPlainText("prvi\nmlijeko\ntreci")
    for bn in range(3):
        c = te.textCursor(); c.setPosition(doc.findBlockByNumber(bn).position())
        te.setTextCursor(c); te.toggle_checklist()
    te.toggle_checkbox(doc.findBlockByNumber(1).position())

def snapshot(bn):
    b = doc.findBlockByNumber(bn)
    frags, it = [], b.begin()
    while not it.atEnd():
        f = it.fragment()
        frags.append((f.position(), f.length(), QTextCharFormat(f.charFormat())))
        it += 1
    return (b.text().replace("\u00a0", " "), QTextBlockFormat(b.blockFormat()), b.textList() is None, frags)

def select(a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)

def select_all():
    select(0, doc.characterCount() - 1)

def text_fmt(bn):
    """Char format of the first TEXT char (past "☐ ") of row bn."""
    b = doc.findBlockByNumber(bn)
    c = QTextCursor(doc); c.setPosition(b.position() + 2)
    c.setPosition(b.position() + 3, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat()

def code(bn):
    return te._is_code_block(doc.findBlockByNumber(bn))

from sticky_notes.widgets import _DONE_ALPHA

def done_look(bn):
    """Every body run of row bn struck through AND faded to the done alpha."""
    b = doc.findBlockByNumber(bn); skip = 2 if b.text().replace("\u00a0", " ")[1:2] == " " else 1
    body_start, body_end = b.position() + skip, b.position() + b.length() - 1
    it, ok, seen = b.begin(), True, False
    while not it.atEnd():
        f = it.fragment()
        if f.position() + f.length() > body_start and f.position() < body_end:
            cf = f.charFormat(); seen = True
            ok &= cf.fontStrikeOut()
            ok &= cf.foreground().style() != Qt.BrushStyle.NoBrush and \
                  cf.foreground().color().alpha() == _DONE_ALPHA
        it += 1
    return seen and ok

from PyQt6.QtCore import Qt
ACTIONS = [
    ("bold",        lambda: note._fmt_bold(),
                    lambda bn: text_fmt(bn).fontWeight() >= QFont.Weight.DemiBold),
    ("italic",      lambda: note._fmt_italic(),       lambda bn: text_fmt(bn).fontItalic()),
    ("underline",   lambda: note._fmt_underline(),    lambda bn: text_fmt(bn).fontUnderline()),
    ("text colour", lambda: note._apply_text_color("#c62828"),
                    lambda bn: text_fmt(bn).foreground().color().name() == "#c62828"),
    ("font family", lambda: note._apply_font_family("DejaVu Sans"),
                    lambda bn: "DejaVu Sans" in (text_fmt(bn).fontFamilies() or [])),
    ("font size",   lambda: note._apply_font_size(30, te.textCursor()),
                    lambda bn: text_fmt(bn).fontPointSize() == 30),
    ("font size ▲", lambda: note._change_font_size(+4),
                    lambda bn: text_fmt(bn).fontPointSize() == _size_before + 4),
    ("inline code", lambda: note._toggle_inline_code(), lambda bn: te._is_inline_code(text_fmt(bn))),
]

for name, act, applied in ACTIONS:
    # whole note selected: every row formatted, the checked one keeps its done look
    setup(); _size_before = text_fmt(0).fontPointSize() or te.font().pointSizeF()
    select_all(); act()
    check(f"{name}: applied to the unchecked rows (select-all)", applied(0) and applied(2))
    check(f"{name}: applied to the CHECKED row too (select-all)", applied(1))
    check(f"{name}: checked row still struck + faded (select-all)", done_look(1))
    check(f"{name}: checked row's text unchanged", doc.findBlockByNumber(1).text().replace("\u00a0", " ") == f"{CHECK_DONE} mlijeko")
    # selection only inside the checked row: formats it, done look kept
    setup(); _size_before = text_fmt(1).fontPointSize() or te.font().pointSizeF()
    b = doc.findBlockByNumber(1)
    select(b.position() + 2, b.position() + len(b.text().replace("\u00a0", " "))); act()
    check(f"{name}: selection inside the checked row formats it", applied(1))
    check(f"{name}: selection inside the checked row keeps the done look", done_look(1))

# Bullet: a checked row gets what an unchecked checklist row gets (symmetry).
setup(); select_all(); note._fmt_bullet(QTextListFormat.Style.ListDisc)
listed = [doc.findBlockByNumber(i).textList() is not None for i in range(3)]
check("bullet list: applied to the unchecked rows", listed[0] and listed[2])
check("bullet list: checked row treated like the others", listed[1] == listed[0])
# …and since K-46 (user 2026-11-25: a line is a bullet OR a checklist item,
# never both) it is a plain bullet item: box gone, so the done look goes too —
# as turning ☑ off does. (Until then: "• ☑ mlijeko", still struck.)
_b1 = doc.findBlockByNumber(1)
_c = QTextCursor(doc); _c.setPosition(_b1.position() + 1)
check("bullet list: checked row becomes a plain bullet item (K-46)",
      _b1.text().replace("\u00a0", " ") == "mlijeko" and not _c.charFormat().fontStrikeOut())

# Default colour (picker "Default colour") on a coloured done item → fades the ink.
setup(); select_all(); note._apply_text_color("#c62828"); select_all(); note._apply_default_text_color()
check("default colour: checked row back to the ink", text_fmt(1).foreground().color().name()
      == QColor(te.checkbox_text_color).name())
check("default colour: checked row still struck + faded", done_look(1))

# Unchecking a formatted done item: full colour back, formatting kept, no strike.
setup(); select_all(); note._apply_text_color("#c62828"); select_all(); note._fmt_bold()
te.toggle_checkbox(doc.findBlockByNumber(1).position())
f = text_fmt(1)
check("uncheck after colour: full red again", f.foreground().color().name() == "#c62828"
      and f.foreground().color().alpha() == 255)
check("uncheck after bold: still bold", f.fontWeight() >= QFont.Weight.DemiBold)
check("uncheck: not struck any more", not f.fontStrikeOut())

# { } over a checklist does nothing now (K-33, user decision 2026-11-23).
setup(); html0 = te.toHtml(); select_all(); note._toggle_code_block()
check("code block over a checklist (select-all): nothing changes", te.toHtml() == html0)
b = doc.findBlockByNumber(1); select(b.position() + 2, b.position() + len(b.text().replace("\u00a0", " ")))
note._toggle_code_block()
check("code block inside the checked row: nothing changes", te.toHtml() == html0)


def old_code_checklist():
    """An OLDER note with a code block over the checklist, as a load builds it."""
    from sticky_notes.widgets import _CODE_MARK_BG
    for i in range(3):
        c = QTextCursor(doc.findBlockByNumber(i)); bf = c.blockFormat()
        bf.setBackground(_CODE_MARK_BG); c.setBlockFormat(bf)
    te.normalize_code_blocks(); te.normalize_checkboxes()


# An older code block over a checklist: the checked row faded inside it, and
# the fade survives a save/load round trip (normalize_code_blocks rewrites code fg).
setup(); old_code_checklist()
check("code block: all three rows are code", code(0) and code(1) and code(2))
check("code block: checked row faded", done_look(1))
html = te.toHtml()
te.setCurrentCharFormat(QTextCharFormat()); te.setHtml(html)
te.normalize_code_blocks(); te.normalize_checkboxes()
check("code block: checked row still faded after reload", done_look(1))
check("code block: unchecked row NOT faded after reload",
      text_fmt(0).foreground().color().alpha() == 255)

# Re-ink (note colour change → normalize_code_blocks) keeps the fade on a code row.
setup(); old_code_checklist()
note.color = "#2b2b30"; note._apply_color()          # dark note: code colour re-applied
check("code block: checked row still faded after a note-colour change", done_look(1))
note.color = "#fff59d"; note._apply_color()
# Code block OFF again: the checked row falls back to the (faded) ink.
setup(); old_code_checklist(); select_all(); note._toggle_code_block()
check("code block off: no row is code any more", not (code(0) or code(1) or code(2)))
check("code block off: checked row faded in the ink", done_look(1) and
      text_fmt(1).foreground().color().name() == QColor(te.checkbox_text_color).name())

# A typing-only action (no selection) in a note WITH a checked row writes
# nothing: no empty Ctrl+Z step, note not marked modified. (Re-applying the done
# look to rows that already have it used to record a no-op undo step — also in
# the old snapshot/restore mechanism.)
for name, act in [("Ctrl+B", note._fmt_bold),
                  ("size 24", lambda: note._apply_font_size(24, te.textCursor())),
                  ("red", lambda: note._apply_text_color("#c62828"))]:
    setup(); doc.clearUndoRedoStacks(); doc.setModified(False)
    c = te.textCursor(); c.setPosition(doc.findBlockByNumber(0).position() + 4); te.setTextCursor(c)
    act()
    check(f"{name} with no selection: no empty undo step", not doc.isUndoAvailable())
    check(f"{name} with no selection: note not marked modified", not doc.isModified())

# one formatting action = one undo step
setup(); before0, before1 = snapshot(0), snapshot(1); select_all(); note._fmt_bold(); doc.undo()
check("undo: ONE step restores the unchecked rows", snapshot(0) == before0)
check("undo: ONE step restores the checked row", snapshot(1) == before1)

# Toggles: 1st press on for every row, 2nd press off for every row — strike
# excepted on the checked row (it IS the done mark, it never comes off).
TOGGLES = [
    ("bold",      note._fmt_bold,      lambda f: f.fontWeight() >= QFont.Weight.DemiBold),
    ("italic",    note._fmt_italic,    lambda f: f.fontItalic()),
    ("underline", note._fmt_underline, lambda f: f.fontUnderline()),
]
for name, act, has in TOGGLES:
    setup(); select_all(); act()
    check(f"{name} toggle: 1st press turns it on everywhere",
          has(text_fmt(0)) and has(text_fmt(1)) and has(text_fmt(2)))
    select_all(); act()
    check(f"{name} toggle: 2nd press turns it OFF everywhere",
          not has(text_fmt(0)) and not has(text_fmt(1)) and not has(text_fmt(2)))
    check(f"{name} toggle: checked row still struck + faded", done_look(1))
    # only the checked row selected: on, then off (it used to count as "all on")
    setup(); b = doc.findBlockByNumber(1)
    select(b.position() + 2, b.position() + len(b.text().replace("\u00a0", " "))); act()
    check(f"{name} toggle inside the checked row: 1st press on", has(text_fmt(1)))
    select(b.position() + 2, b.position() + len(b.text().replace("\u00a0", " "))); act()
    check(f"{name} toggle inside the checked row: 2nd press off", not has(text_fmt(1)))

setup(); select_all(); note._fmt_strike()
check("strike toggle: 1st press strikes the unchecked rows", text_fmt(0).fontStrikeOut() and text_fmt(2).fontStrikeOut())
select_all(); note._fmt_strike()
check("strike toggle: 2nd press un-strikes the unchecked rows",
      not text_fmt(0).fontStrikeOut() and not text_fmt(2).fontStrikeOut())
check("strike toggle: the checked row stays struck + faded", done_look(1))

print()
print("FAILED:" if fails else "ALL PASS", *fails, sep="\n  " if fails else "")
sys.exit(1 if fails else 0)
