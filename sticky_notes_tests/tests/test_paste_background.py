"""Guard (review 2026-11 K-18): a pasted BACKGROUND is decided at paste time.

Root cause: the app marks inline code by a char background and a code block by a
block background ("nothing else sets one") — but a web paste brings its own
(a yellow highlight, a white page background, GitHub's <code> chip, a <pre>
box). The paste kept them; the first re-ink (theme flip, auto theme at night,
note colour, restart) then normalised them: highlights turned into monospace
inline code, and the flip WROTE into the document — an undo step from a theme
change. Until then black-on-white pasted text was invisible on a dark note.

Decision (user, 2026-11-22, option C): monospace text with a background is
code → inline code at once; any other background is dropped. Pasted code
blocks are normalised at once too. All in the paste's single undo step.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_pbg_")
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
from PyQt6.QtGui import QTextCursor, QTextCharFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CODE_FONT_FAMILY, _CODE_MARK_BG

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app._code_blocks = True


def theme(name):
    app._theme = name
    app._apply_theme_live(name)


def paste(html, prefix=""):
    """Fresh note in the light theme, optional typed prefix, then the paste."""
    theme("light")
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    te.setCurrentCharFormat(QTextCharFormat())
    if prefix:
        te.insertPlainText(prefix)
    md = QMimeData(); md.setHtml(html)
    te.insertFromMimeData(md)
    QApplication.processEvents()
    return n, te


def fmt_of(te, word):
    """Char format in the middle of `word`."""
    i = te.toPlainText().index(word) + len(word) // 2
    c = QTextCursor(te.document()); c.setPosition(i)
    c.setPosition(i + 1, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat()


def has_bg(f):
    return f.background().style() != Qt.BrushStyle.NoBrush


def is_inline_code(f):
    return (has_bg(f) and f.background().color().rgba() == _CODE_MARK_BG.rgba()
            and f.fontFamilies() == [CODE_FONT_FAMILY])


def flip_keeps_doc(n, te, label):
    html = te.toHtml()
    theme("dark"); QApplication.processEvents()
    same_dark = te.toHtml() == html
    theme("light"); QApplication.processEvents()
    check(f"{label}: theme flip writes nothing into the document",
          same_dark and te.toHtml() == html)


# ── a plain highlight is NOT code: background dropped, font untouched ─────────
for label, html in [
        ("yellow highlight", 'tekst <span style="background-color:#ffff00">zuto</span> kraj'),
        ("white page background", '<span style="background-color:#ffffff;color:#000000">bijelo</span>')]:
    n, te = paste(html)
    word = "zuto" if "zuto" in html else "bijelo"
    f = fmt_of(te, word)
    check(f"{label}: no background after paste", not has_bg(f))
    check(f"{label}: not turned into monospace", f.fontFamilies() != [CODE_FONT_FAMILY])
    flip_keeps_doc(n, te, label)
    n.hide()

# ── monospace with a background IS code: inline code at once ──────────────────
for label, html, word in [
        ("StackOverflow <code>", 'tekst <code style="background-color:#e3e6e8">x = 1</code> kraj', "x = 1"),
        ("GitHub <code> (font list, generic monospace last)",
         'tekst <code style="background-color:rgba(175,184,193,0.2);'
         'font-family:ui-monospace,SFMono-Regular,Menlo,monospace">git log</code> kraj', "git log"),
        ("Liberation Mono with a background",
         '<span style="font-family:Liberation Mono;background:#dddddd">mono lo</span>', "mono lo")]:
    n, te = paste(html)
    check(f"{label}: inline code right after paste", is_inline_code(fmt_of(te, word)))
    flip_keeps_doc(n, te, label)
    n.hide()

# ── a pasted <pre> box is a code block in the app's own form at once ──────────
n, te = paste('<pre style="background-color:#f6f8fa"><span style="color:#24292e">kod s weba</span></pre>')
b = te.document().findBlock(te.toPlainText().index("kod"))
check("<pre>: code block right after paste", te._is_code_block(b))
check("<pre>: block background is the app's code marker, not the page's",
      b.blockFormat().background().color().rgba() == _CODE_MARK_BG.rgba())
flip_keeps_doc(n, te, "<pre>")
n.hide()

# ── a 2-line <pre> (user report 2026-11-23): every line a code block, and NO
# inline-code chips inside it. Measured on a bare QTextEdit: Qt paints the
# <pre> background onto every CHARACTER too, and pasted into an empty line of
# a non-empty note the first line merges into that line and loses the box. ──
PRE2 = '<pre style="background-color:#f6f8fa;padding:8px">def pozdrav():\n    print("bok")</pre>'


def no_chips(te):
    b = te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            if has_bg(it.fragment().charFormat()):
                return False
            it += 1
        b = b.next()
    return True


for label, html, prefix in [
        ("2-line <pre> into an empty note", PRE2, ""),
        ("2-line <pre> into an empty line under text", PRE2, "tekst\n"),
        ("Firefox-wrapped <pre> under text",
         '<html><body>\n<!--StartFragment-->' + PRE2 + '<!--EndFragment-->\n</body></html>', "tekst\n")]:
    n, te = paste(html, prefix=prefix)
    doc = te.document()
    b1 = doc.findBlock(te.toPlainText().index("def"))
    b2 = doc.findBlock(te.toPlainText().index("print"))
    check(f"{label}: the first line is a code block", te._is_code_block(b1))
    check(f"{label}: the second line is a code block", te._is_code_block(b2))
    check(f"{label}: no inline-code chips inside the code", no_chips(te))
    if prefix:
        check(f"{label}: the text line above stays plain",
              not te._is_code_block(doc.begin()) and doc.begin().text().replace("\u00a0", " ") == "tekst")
    n.hide()

# a <pre> pasted at the END of a line WITH text joins that line — the text is
# not turned into code (only an empty line takes the box)
n, te = paste(PRE2, prefix="tekst ")
check("<pre> after text on the same line: that line is not made a code block",
      not te._is_code_block(te.document().begin()))
n.hide()

# ── a PARAGRAPH background (a web callout box, not <pre>) is not code either
# (re-comb 2026-11-23, K-28): the block-level twin of the highlight rule above —
# a block background marks a code block in this app, so it was pasted as one
# and the next re-ink gave it monospace. ──────────────────────────────────────
def code_blocks(te):
    out = []; b = te.document().begin()
    while b.isValid():
        if te._is_code_block(b):
            out.append(b.text().replace("\u00a0", " "))
        b = b.next()
    return out


NOTE = '<p style="background-color:#fff3bf">Napomena s pozadinom</p><p>obican</p>'
TWO = ('<p style="background-color:#fff3bf">Napomena</p>'
       '<div style="background-color:#eeeeee">drugi okvir</div>')
for label, html, prefix in [
        ("callout <p> into an empty note", NOTE, ""),
        ("callout <p> into an empty line under text", NOTE, "naslov\n"),
        ("<p> + <div> with backgrounds after text on the line", TWO, "naslov "),
        ("<p> + <div> with backgrounds into an empty line", TWO, "naslov\n")]:
    n, te = paste(html, prefix=prefix)
    check(f"{label}: no code block", code_blocks(te) == [], code_blocks(te))
    check(f"{label}: not monospace", fmt_of(te, "Napomena").fontFamilies() != [CODE_FONT_FAMILY])
    flip_keeps_doc(n, te, label)
    n.hide()

# a <pre> with a BLANK line inside stays one box (the blank line has no text
# to judge — its own format decides)
n, te = paste('<pre style="background-color:#f6f8fa">a = 1\n\nb = 2</pre>', prefix="naslov\n")
check("<pre> with a blank line: every line incl. the blank one is code",
      code_blocks(te) == ["a = 1", "", "b = 2"], code_blocks(te))
n.hide()

# the app's own code block, copied and pasted, stays a code block
theme("light")
src = app.create_new_note(); ste = src.text_edit; src.show(); QApplication.processEvents(); ste.setFocus()
ste.insertPlainText("x"); src._toggle_code_block(); ste.insertPlainText("print(1)")
QTest.keyClick(ste, Qt.Key.Key_Return); ste.insertPlainText("print(2)")
c = ste.textCursor(); c.select(QTextCursor.SelectionType.Document); ste.setTextCursor(c)
copied = ste.createMimeDataFromSelection(); src.hide()
n, te = paste("", prefix="naslov ")
te.insertFromMimeData(copied); QApplication.processEvents()
check("a code block copied from a note, pasted after text: its later lines paste as code",
      "print(2)" in code_blocks(te), code_blocks(te))
check("…and the text line it joined stays text", not te._is_code_block(te.document().begin()))
n.hide()
# K-30 (re-comb 2026-11-23): into an EMPTY line its first line was not code —
# the copy's <!--StartFragment--> sits INSIDE the first <p>, so Qt drops that
# block's format (measured: NoBrush for block 1, the box for block 2).
for label, prefix in (("into an empty line under text", "naslov\n"), ("into an empty note", "")):
    n, te = paste("", prefix=prefix)
    te.insertFromMimeData(copied); QApplication.processEvents()
    check(f"a code block copied from a note, pasted {label}: EVERY line is code",
          code_blocks(te) == ["xprint(1)", "print(2)"], code_blocks(te))
    n.hide()
# …and ONLY the code lines copied out of a note with text above them (GNOME
# 2026-11-24: "the first line drops out again, in the code's light colour"):
# a selection that starts at a block's start but not the document's leaves
# that block's format out of Qt's copy altogether — no box in the HTML at all.
def code_source():
    s = app.create_new_note(); t = s.text_edit; s.show(); QApplication.processEvents(); t.setFocus()
    QTest.keyClicks(t, "naslov"); QTest.keyClick(t, Qt.Key.Key_Return)
    t.toggle_code_block(); QTest.keyClicks(t, "print(1)"); QTest.keyClick(t, Qt.Key.Key_Return)
    QTest.keyClicks(t, "print(2)"); QApplication.processEvents()
    return s, t


for label, backwards in (("forwards", False), ("backwards", True)):
    src, ste = code_source(); d = ste.document()
    a, z = d.findBlockByNumber(1).position(), d.findBlockByNumber(2)
    z = z.position() + z.length() - 1
    if backwards:
        a, z = z, a
    c = QTextCursor(d); c.setPosition(a); c.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
    ste.setTextCursor(c); only_code = ste.createMimeDataFromSelection(); src.hide()
    check(f"only the code lines copied ({label}): plain text unchanged",
          only_code.text().replace("\u00a0", " ") == "print(1)\nprint(2)", repr(only_code.text().replace("\u00a0", " ")))
    check(f"…the copy still offers ODF (LibreOffice)",
          only_code.hasFormat("application/vnd.oasis.opendocument.text"), only_code.formats())
    n, te = paste("", prefix="gore\n")
    te.insertFromMimeData(only_code); QApplication.processEvents()
    check(f"only the code lines copied ({label}), pasted into an empty line: EVERY line is code",
          code_blocks(te) == ["print(1)", "print(2)"], code_blocks(te))
    n.hide()
# …one word copied out of a code line stays a word (Qt pastes one line plain)
src = app.create_new_note(); ste = src.text_edit; src.show(); QApplication.processEvents(); ste.setFocus()
ste.insertPlainText("x"); src._toggle_code_block(); ste.insertPlainText("print(1)")
c = ste.textCursor(); c.setPosition(1); c.setPosition(6, QTextCursor.MoveMode.KeepAnchor); ste.setTextCursor(c)
word = ste.createMimeDataFromSelection(); src.hide()
n, te = paste("", prefix="naslov\n")
te.insertFromMimeData(word); QApplication.processEvents()
check("one word copied out of a code line, pasted into an empty line: not a code block",
      code_blocks(te) == [], code_blocks(te))
n.hide()
# …and ordinary text copied from a note stays text
src = app.create_new_note(); ste = src.text_edit; src.show(); QApplication.processEvents(); ste.setFocus()
ste.insertPlainText("prvi\ndrugi")
c = ste.textCursor(); c.select(QTextCursor.SelectionType.Document); ste.setTextCursor(c)
plain_copy = ste.createMimeDataFromSelection(); src.hide()
n, te = paste("", prefix="naslov\n")
te.insertFromMimeData(plain_copy); QApplication.processEvents()
check("plain text copied from a note, pasted into an empty line: no code", code_blocks(te) == [], code_blocks(te))
n.hide()

# a plain word pasted INTO a code line leaves the line a code block
n, te = paste("", prefix="")
te.insertPlainText("kod"); n._toggle_code_block()
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
md = QMimeData(); md.setHtml("<b>rijec</b>"); te.insertFromMimeData(md); QApplication.processEvents()
check("a word pasted into a code line: the line stays a code block",
      te._is_code_block(te.document().begin()), code_blocks(te))
n.hide()

# ── the whole paste (incl. the normalisation) is ONE undo step ────────────────
n, te = paste('tekst <span style="background-color:#ffff00">zuto</span> i '
              '<code style="background-color:#e3e6e8">x = 1</code>', prefix="prije ")
te.document().undo(); QApplication.processEvents()
check("one Ctrl+Z removes the whole paste", te.toPlainText() == "prije ")
n.hide()

# ── a pasted code box gets LINES OF ITS OWN (review 2026-11 K-36, user report
# 2026-11-24: a whole middle line selected and a <pre> pasted over it → its
# first line became INLINE code, the box began on the second). Qt merges the
# paste's first line into the text before the caret and its last line into
# the text after; only an empty line (K-30 & co.) or the very first line of
# the note escaped. Text left on the line stays plain, above / below the box.
FF_PRE = ('<html><body>\n<!--StartFragment-->' + PRE2 + '<!--EndFragment-->\n</body></html>')


def lines(te):
    out, b = [], te.document().begin()
    while b.isValid():
        f = QTextCursor(b); f.setPosition(b.position() + (1 if b.length() > 1 else 0))
        kind = "code" if te._is_code_block(b) else (
            "inline" if has_bg(f.charFormat()) else "text")
        out.append((b.text().replace("\u00a0", " "), kind))
        b = b.next()
    return out


def paste_over(label, text, bn, sel, want):
    theme("light")
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    te.setPlainText(text)
    c = QTextCursor(te.document().findBlockByNumber(bn))
    if sel == "line":
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
    elif sel == "word":
        c.movePosition(QTextCursor.MoveOperation.EndOfWord, QTextCursor.MoveMode.KeepAnchor)
    elif sel == "end":
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
    te.setTextCursor(c)
    md = QMimeData(); md.setHtml(FF_PRE); te.insertFromMimeData(md)
    QApplication.processEvents()
    got = lines(te)
    check(label, got == want, got)
    te.document().undo(); QApplication.processEvents()
    check(f"{label}: one Ctrl+Z brings the text back", te.toPlainText() == text,
          repr(te.toPlainText()))
    n.hide()


CODE = [("def pozdrav():", "code"), ('    print("bok")', "code")]
T3 = "prvi red\nsrednji red\nzadnji red"
paste_over("whole FIRST line selected, <pre> pasted", T3, 0, "line",
           CODE + [("srednji red", "text"), ("zadnji red", "text")])
paste_over("whole MIDDLE line selected, <pre> pasted", T3, 1, "line",
           [("prvi red", "text")] + CODE + [("zadnji red", "text")])
paste_over("first word of the FIRST line selected", T3, 0, "word",
           CODE + [(" red", "text"), ("srednji red", "text"), ("zadnji red", "text")])
paste_over("first word of a MIDDLE line selected", T3, 1, "word",
           [("prvi red", "text")] + CODE + [(" red", "text"), ("zadnji red", "text")])
paste_over("caret at the end of a line with text", "tekst\ndalje", 0, "end",
           [("tekst", "text")] + CODE + [("dalje", "text")])
paste_over("empty middle line (unchanged)", "prvi\n\nzadnji", 1, None,
           [("prvi", "text")] + CODE + [("zadnji", "text")])

# ── K-38 (user decision 2026-11-24, option A): code pasted into a LIST item goes
# onto its own lines OUTSIDE the list — the item keeps its text above it; an
# EMPTY item gives way to the code (the list ends there, as Enter on an empty
# item); text after the caret stays an item below. Before: the first code line
# merged into the item, and into an empty bullet item the code became a list.
from PyQt6.QtGui import QTextListFormat


def rows(te):
    out, b = [], te.document().begin()
    while b.isValid():
        kind = "code" if te._is_code_block(b) else "text"
        if b.textList() is not None:
            kind += "+list"
        out.append((b.text().replace("\u00a0", " "), kind))
        b = b.next()
    return out


def paste_in_list(label, kind, texts, caret, want):
    """texts: the items; caret: (item number, offset in its TEXT)."""
    theme("light")
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    for i, t in enumerate(texts):
        if i:
            QTest.keyClick(te, Qt.Key.Key_Return)
        if i == 0:
            if kind == "bullet":
                te.textCursor().createList(QTextListFormat.Style.ListDisc)
            else:
                te.insertPlainText("x"); te.toggle_checklist()
                QTest.keyClick(te, Qt.Key.Key_Backspace)     # "☐ " — empty item
        te.insertPlainText(t)
    QApplication.processEvents()
    before = te.toPlainText()
    b = te.document().findBlockByNumber(caret[0])
    skip = 2 if kind == "check" else 0
    c = QTextCursor(b); c.setPosition(b.position() + skip + caret[1]); te.setTextCursor(c)
    md = QMimeData(); md.setHtml(FF_PRE); te.insertFromMimeData(md)
    QApplication.processEvents()
    check(label, rows(te) == want, rows(te))
    te.document().undo(); QApplication.processEvents()
    check(f"{label}: one Ctrl+Z brings the list back", te.toPlainText() == before,
          repr(te.toPlainText()))
    n.hide()


C2 = [("def pozdrav():", "code"), ('    print("bok")', "code")]
paste_in_list("code into a bullet item, caret at its end", "bullet", ["stavka"], (0, 6),
              [("stavka", "text+list")] + C2)
paste_in_list("code into an EMPTY bullet item", "bullet", ["prvi", ""], (1, 0),
              [("prvi", "text+list")] + C2)
paste_in_list("code into a bullet item, caret mid-text", "bullet", ["stavka"], (0, 4),
              [("stav", "text+list")] + C2 + [("ka", "text+list")])
paste_in_list("code into a checklist item, caret at its end", "check", ["stavka"], (0, 6),
              [("☐ stavka", "text")] + C2)
paste_in_list("code into an EMPTY checklist item", "check", ["prvi", ""], (1, 0),
              [("☐ prvi", "text")] + C2)
paste_in_list("code into a checklist item, caret mid-text", "check", ["stavka"], (0, 4),
              [("☐ stav", "text")] + C2 + [("☐ ka", "text")])
paste_in_list("code into a checklist item, caret at its text start", "check", ["kruh"], (0, 0),
              C2 + [("☐ kruh", "text")])

# ── K-39 (user decision 2026-11-24): checklist rows pasted INTO a code block —
# "☐ mlijeko" became a checklist row inside the box (a clickable, tiny dark box,
# K-5; K-33 keeps lists out of code). A box at a pasted line's start becomes
# Markdown's "[ ]" / "[x]": the item and its state stay readable as text. ──
src = app.create_new_note(); ste = src.text_edit; src.show(); QApplication.processEvents(); ste.setFocus()
QTest.keyClicks(ste, "kruh"); ste.toggle_checklist(); QTest.keyClick(ste, Qt.Key.Key_Return)
QTest.keyClicks(ste, "mlijeko"); QApplication.processEvents()
ste.toggle_checkbox(ste.document().lastBlock().position())        # ☑ mlijeko
c = ste.textCursor(); c.select(QTextCursor.SelectionType.Document); ste.setTextCursor(c)
rows_copy = ste.createMimeDataFromSelection(); src.hide()
check("setup: the copy has a ☐ row and a ☑ row",
      rows_copy.text().replace("\u00a0", " ") == "☐ kruh\n☑ mlijeko", repr(rows_copy.text().replace("\u00a0", " ")))
for label, typed in (("at the end of a code line", "kod"), ("into an empty code line", "")):
    n, te = paste("", prefix="")
    te.insertPlainText(typed); n._toggle_code_block()      # "" → { } on an empty note
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
    te.insertFromMimeData(rows_copy); QApplication.processEvents()
    want = [typed + "[ ] kruh", "[x] mlijeko"]
    check(f"checklist rows pasted {label}: '[ ]' / '[x]' in the code", code_blocks(te) == want,
          (code_blocks(te), te.toPlainText()))
    n.hide()
# Ctrl+Shift+V (plain paste) into code does the same
n, te = paste("", prefix="")
te.insertPlainText("kod"); n._toggle_code_block()
QApplication.clipboard().setMimeData(rows_copy)
te.paste_as_plain_text(); QApplication.processEvents()
check("Ctrl+Shift+V of checklist rows into code: '[ ]' / '[x]'",
      code_blocks(te) == ["kod[ ] kruh", "[x] mlijeko"], code_blocks(te))
n.hide()
# a box in the MIDDLE of a pasted line is just a character
n, te = paste("", prefix="")
te.insertPlainText("kod"); n._toggle_code_block()
md = QMimeData(); md.setText("print('☐ ok')"); te.insertFromMimeData(md); QApplication.processEvents()
check("a ☐ inside a pasted code line stays as typed", code_blocks(te) == ["kodprint('☐ ok')"],
      code_blocks(te))
n.hide()

# a web CALLOUT (not code, K-28) pasted over a line is just text, as before
theme("light")
n = app.create_new_note(); te = n.text_edit; n.show(); QApplication.processEvents()
te.setPlainText(T3)
c = QTextCursor(te.document().findBlockByNumber(1))
c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c)
md = QMimeData(); md.setHtml('<p style="background:#fff3bf">Napomena: obicna recenica.</p>')
te.insertFromMimeData(md); QApplication.processEvents()
check("a callout pasted over a middle line: plain text in its place",
      lines(te) == [("prvi red", "text"), ("Napomena: obicna recenica.", "text"),
                    ("zadnji red", "text")], lines(te))
n.hide()

# ── text without a background is left alone ───────────────────────────────────
n, te = paste('tekst <b>debelo</b> <code>bez pozadine</code>')
check("bold text untouched", fmt_of(te, "debelo").fontWeight() >= 600
      and not has_bg(fmt_of(te, "debelo")))
check("<code> without a background stays plain monospace (no chip)",
      not has_bg(fmt_of(te, "bez pozadine")))
n.hide()

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
