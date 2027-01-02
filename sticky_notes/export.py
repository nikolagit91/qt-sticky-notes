"""Per-note export to plain text, OpenDocument (.odt), and PDF.

Plain text needs a little work: Qt's toPlainText() drops list markers — bullets
are document structure, not characters — so we walk the blocks and re-add the
markers ourselves to keep lists readable, preserving the note's 5 list styles
(disc / square / decimal / lower-alpha / lower-roman).

ODF and PDF go through Qt's own writers; see to_odt / to_pdf for the per-format
quirks (notably the pixel-vs-point default-font fix).
"""

import math
import re

from PyQt6.QtCore import Qt, QRectF, QPoint, QUrl
from PyQt6.QtGui import QTextListFormat, QPixmap, QPainter, QColor, QRegion, QTextCursor

from .widgets import CHECK_EMPTY, CHECK_DONE, CHECK_HREF


def _roman(n: int) -> str:
    if n <= 0:
        return str(n)
    vals = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"),
            (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"),
            (5, "v"), (4, "iv"), (1, "i")]
    out = []
    for v, s in vals:
        while n >= v:
            out.append(s)
            n -= v
    return "".join(out)


def _alpha(n: int) -> str:
    """1 → a, 26 → z, 27 → aa, 28 → ab … — the letters Qt draws on screen
    (K-131: `% 26` gave „a.” again for the 27th item)."""
    out = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        out = chr(ord("a") + r) + out
    return out


def _marker(style, index: int) -> str:
    """Bullet/number marker for a list item (index is 0-based within its list)."""
    S = QTextListFormat.Style
    if style == S.ListDecimal:
        return f"{index + 1}. "
    if style == S.ListLowerAlpha:
        return f"{_alpha(index + 1)}. "
    if style == S.ListUpperAlpha:
        return f"{_alpha(index + 1).upper()}. "
    if style == S.ListLowerRoman:
        return f"{_roman(index + 1)}. "
    if style == S.ListUpperRoman:
        return f"{_roman(index + 1).upper()}. "
    if style == S.ListSquare:
        return "▪ "
    if style == S.ListCircle:
        return "○ "
    return "● "   # ListDisc and any fallback


def _link_target(href: str) -> str:
    """What a link points to, as a reader would type it: a path for a local
    file/folder, the address otherwise."""
    return QUrl(href).toLocalFile() if href.startswith("file:") else href


_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")


def _same_address(text: str, target: str) -> bool:
    """Is the link text already its own address (a typed/pasted URL, or
    „www.…” linked as http://www.…)? Then TXT must not repeat it."""
    def bare(s):
        s = s.strip().rstrip("/")
        # The scheme at the START only: "www.…/url?q=https://…" has one inside,
        # and its text and address came out different (review 2026-12 O-98).
        scheme = _SCHEME.match(s)
        return s[scheme.end():] if scheme else s.removeprefix("mailto:")
    return bare(text) == bare(target)


def _block_text(block) -> str:
    """The block's text with every link followed by „ (address)" — plain text
    has no links, so a link to a folder came out as just its name and a link
    with its own text („click here") lost its address (K-75). One link split
    into several fragments (part of it bold) gets its address once."""
    out, run_text, run_href = [], "", ""

    def flush():
        if run_href:
            target = _link_target(run_href)
            if not _same_address(run_text, target):
                out.append(f" ({target})")

    it = block.begin()
    while not it.atEnd():
        frag = it.fragment()
        it += 1
        f = frag.charFormat()
        href = f.anchorHref() if f.isAnchor() and f.anchorHref() != CHECK_HREF else ""
        if href != run_href:
            flush()
            run_text, run_href = "", href
        run_text += frag.text()
        out.append(frag.text())
    flush()
    return "".join(out)


# Half of an emoji (broken HTML, "&#55357;"): no file can hold it.
_LONE_SURROGATE = re.compile("[\ud800-\udfff]")


def to_plain_text(document) -> str:
    """Plain text with list markers and nested-list indentation preserved.
    Half an emoji becomes "\ufffd", as in notes.json (K-124): writing it failed
    and left the file that was being replaced empty (review 2026-12 K-191)."""
    lines = []
    block = document.firstBlock()
    while block.isValid():
        # Web text brings no-break spaces; Qt's own toPlainText writes a space.
        text = _block_text(block).replace("\u00a0", " ")
        try:
            lst = block.textList()
        except Exception:
            lst = None
        if lst is not None:
            fmt = lst.format()
            indent = max(0, fmt.indent() - 1)
            marker = _marker(fmt.style(), lst.itemNumber(block))
            prefix = "    " * indent + marker
        else:
            # A checklist level (or an indented plain line) is the block's
            # indent: indented like a bullet sub-list (review 2026-11 K-67).
            prefix = "    " * max(0, block.blockFormat().indent())
            # Render checklist boxes as ASCII so .txt stays readable everywhere.
            if text[:1] in (CHECK_EMPTY, CHECK_DONE):
                prefix += "[x] " if text[0] == CHECK_DONE else "[ ] "
                text = text[2:] if (len(text) > 1 and text[1] == " ") else text[1:]
        # A line break INSIDE the line (Shift+Enter in a list item, a pasted
        # <br>: U+2028) is a real new line — written raw, some editors showed
        # none (K-71) — continuing under the item's text, as on screen (K-76).
        first, *more = text.split("\u2028")
        lines.append(prefix + first)
        lines.extend((" " * len(prefix) + m) if m else "" for m in more)  # K-78
        block = block.next()
    return _LONE_SURROGATE.sub("\ufffd", "\n".join(lines).rstrip() + "\n")


def suggest_filename(plain_text: str) -> str:
    """Derive a safe base filename (no extension) from the note's first line."""
    first = ""
    for line in plain_text.splitlines():
        line = line.strip()
        if line[:1] in (CHECK_EMPTY, CHECK_DONE):      # not "☐ kupiti.pdf" (K-73)
            line = line[1:].strip()
        if line:
            first = line
            break
    if not first:
        return "note"
    # Strip characters unsafe in filenames on Linux and most other filesystems.
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", first)
    safe = re.sub(r"\s+", " ", safe).strip()
    safe = safe[:40].strip()
    return safe or "note"


def _copy_document(document):
    """A private copy of the note's document to prepare for export.

    K-127 (review 2026-12): Qt 6.4.2 `QTextDocument::clone()` segfaults when the
    document is exactly ONE empty block that is a list item (a new note with only
    a bullet) — the whole app went down on Export PDF/ODT. Two empty items, a
    space in the item or an empty line before it do not crash. For that one shape
    the copy is built from HTML instead (there is no text to lose; the list stays).
    Every other document is cloned as before (HTML is not a perfectly faithful
    copy). On a Qt upgrade see docs/QT_ZAOBILAZNICE.md.

    K-241: clone() also leaves an EMPTY first line plain — no bullet, no code box.
    The note is saved from this copy too, so its first bullet was gone after a
    restart. The line gets its formats and its place in the list back here."""
    first = document.begin()
    if document.blockCount() == 1 and first.length() == 1 and first.textList() is not None:
        from PyQt6.QtGui import QTextDocument
        doc = QTextDocument()
        doc.setDefaultFont(document.defaultFont())
        doc.setHtml(document.toHtml())
        return doc
    copy = document.clone()
    if first.length() == 1:
        line, items = QTextCursor(copy), first.textList()
        fmt = first.blockFormat()
        fmt.setObjectIndex(-1)         # its list: the copy has its own, below
        line.setBlockFormat(fmt)
        line.setBlockCharFormat(first.charFormat())
        if items is not None and items.count() > 1:
            copy.findBlockByNumber(items.item(1).blockNumber()).textList().add(copy.begin())
        elif items is not None:
            line.createList(items.format())
    return copy


def to_odt(document, path: str) -> None:
    """Write the note to an OpenDocument (.odt) file via Qt's native ODF writer.

    Opens natively in LibreOffice and also in Word, fully editable, with all
    formatting preserved (bold/italic, colours, fonts, sizes, lists).

    The note's text edit uses a PIXEL default font (QSS "font-size: 16px"), which
    Qt would otherwise serialise as an invalid "-1pt" size for any text that
    inherits it. So we clone the document and convert the default font to points
    first (16px → 12pt at 96 DPI), matching the on-screen size. Same root cause
    as the PDF size bug, different cure (ODF has no device resolution to lean on).
    """
    from PyQt6.QtGui import QTextDocumentWriter, QFont

    doc = _copy_document(document)
    df = QFont(document.defaultFont())
    if df.pointSize() <= 0 and df.pixelSize() > 0:
        df.setPointSizeF(df.pixelSize() * 72.0 / 96.0)
    doc.setDefaultFont(df)
    # ODT is white paper = the light-note look: text with no colour of its own
    # gets the light-note ink, as on screen (else it is written colourless →
    # black, indistinguishable from a picked black).
    from .theme import DARK_INK, note_ink
    _ink_uncoloured(doc, DARK_INK.text)
    # Code box / inline chip backgrounds are transparent MARKERS on screen; ODF
    # has no alpha and wrote them solid black (inline code = dark text on a
    # black box). Real fills for white paper, as the PDF does for its page.
    _drop_empty_brushes(doc)
    _restore_code_fills(doc, note_ink(QColor("#ffffff")))
    _odt_join_code_lines(doc)
    _odt_code_blocks(doc)
    _print_hang(doc, _BOX_FONT)
    _odt_indents(doc)
    _odt_font_families(doc)
    _odt_checkboxes(doc)
    _drop_non_links(doc)
    _flatten_alpha(doc)
    _odt_half_emoji(doc)

    writer = QTextDocumentWriter(path)
    writer.setFormat(b"ODF")           # force ODF regardless of the file extension
    if not writer.write(doc):
        raise RuntimeError(f"Could not write {path}")
    _odt_finish(path, doc)


def _draw_text(doc, painter, clip, text_color=None) -> None:
    """Paint `doc` inside `clip` like QTextDocument.drawContents, but with text
    that has no colour of its own drawn in `text_color` (the note's ink). On
    screen that colour comes from the editor's stylesheet; a cloned document has
    none, so drawContents used the default palette's BLACK — black on the dark
    page of a dark note's PDF (user report 2026-11-19)."""
    from PyQt6.QtGui import QAbstractTextDocumentLayout, QPalette
    ctx = QAbstractTextDocumentLayout.PaintContext()
    ctx.clip = clip
    if text_color:
        ctx.palette.setColor(QPalette.ColorRole.Text, QColor(text_color))
    painter.save()
    painter.setClipRect(clip)
    doc.documentLayout().draw(painter, ctx)
    painter.restore()


def _ink_uncoloured(doc, ink: str) -> None:
    """On a CLONE: give text with no colour of its own the explicit `ink`, so a
    format that has no "default text colour" (ODT) shows it as the note does.
    Links and checklist boxes (anchors) keep their own colour."""
    from PyQt6.QtGui import QTextCursor, QTextCharFormat
    runs = []
    blk = doc.begin()
    while blk.isValid():
        it = blk.begin()
        while not it.atEnd():
            frag = it.fragment()
            it += 1
            f = frag.charFormat()
            if not f.isAnchor() and f.foreground().style() == Qt.BrushStyle.NoBrush:
                runs.append((frag.position(), frag.position() + frag.length()))
        blk = blk.next()
    fmt = QTextCharFormat()
    fmt.setForeground(QColor(ink))
    for a, z in runs:
        c = QTextCursor(doc)
        c.setPosition(a)
        c.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
        c.mergeCharFormat(fmt)


def _display_palette(doc, dark: bool) -> None:
    """On a CLONE: rewrite colours as DRAWN on a light/dark note (widgets.
    drawn_colour — on a dark note: dark-note palette twins, link colours, the
    checklist ink, a done item's stronger fade). The live document stores the
    light-note look and the editor's highlighter draws the rest; a cloned
    document has no highlighter, so the PDF of a dark note needs this."""
    if not dark:
        return
    from PyQt6.QtGui import QTextCursor, QTextCharFormat
    from .widgets import drawn_colour, _OWN_STRIKE_MARK
    runs = []
    blk = doc.begin()
    while blk.isValid():
        it = blk.begin()
        while not it.atEnd():
            frag = it.fragment()
            it += 1
            col = drawn_colour(frag.charFormat(), blk.text(), True)
            if col is not None:
                runs.append((frag.position(), frag.position() + frag.length(), col,
                             frag.charFormat().hasProperty(_OWN_STRIKE_MARK)))
        blk = blk.next()
    for a, z, col, own_strike in runs:
        c = QTextCursor(doc)
        c.setPosition(a)
        c.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
        nf = QTextCharFormat()
        nf.setForeground(col)
        if own_strike:
            nf.setUnderlineColor(col)     # Qt draws the strike in it (K-51)
        c.mergeCharFormat(nf)


# A font with plain monochrome ☐ ☑ — what the note itself falls back to (fc-match).
_BOX_FONT = "DejaVu Sans"


def _print_hang(doc, box_family: str = None) -> None:
    """On a CLONE: re-measure each checklist row's hanging indent for the box
    as PRINTED. The editor lays the box out 1.15× (its highlighter) and hangs
    the row by that width; a clone has no highlighter, so the printed box is
    smaller and the row's further lines sat a few px right of its text (PDF
    and ODT, measured 2026-11-29). `box_family`: the font the box is written
    in (ODT, _odt_checkboxes). The box itself stays where it was."""
    from PyQt6.QtGui import QTextCursor, QTextCharFormat, QTextBlockFormat, QFontMetricsF
    df = doc.defaultFont()
    b = doc.begin()
    while b.isValid():
        t = b.text()
        bf = b.blockFormat()
        if t[:1] in (CHECK_EMPTY, CHECK_DONE) and bf.textIndent() < 0:
            box = QTextCharFormat(b.begin().fragment().charFormat())
            if box_family:
                box.setFontFamilies([box_family])
            w = QFontMetricsF(box.font().resolve(df)).horizontalAdvance(t[0])
            if t[1:2] in (" ", "\u00a0"):
                c = QTextCursor(b)
                c.setPosition(b.position() + 2)        # format of the char before: the space
                w += QFontMetricsF(c.charFormat().font().resolve(df)).horizontalAdvance(t[1])
            nbf = QTextBlockFormat(bf)
            nbf.setLeftMargin(bf.leftMargin() + bf.textIndent() + w)   # box column + width
            nbf.setTextIndent(-w)
            QTextCursor(b).setBlockFormat(nbf)
        b = b.next()


def _odt_checkboxes(doc) -> None:
    """On a CLONE for ODT: make checklist boxes plain monochrome glyphs.
    - ☑ (U+2611) also has an emoji form, and the text font lacks it, so
      LibreOffice drew a colour emoji (blue tile, white tick). U+FE0E did not
      stop it; an explicit font that has the glyph did (rendered). Qt 6.4's
      ODF writer writes only the OLD font-family property, so set both.
    - The box is an anchor to the app-internal x-sticky-check, and the space
      after it carries an empty href — both went out as hyperlinks. Plain text.
    - The space after the box is a NO-BREAK space (a long first word stays with
      the box); LibreOffice shades one grey on screen — a grey strip at the
      row's start, running into an inline-code chip below (user report
      2026-12-08, K-143). It becomes the box's letter spacing, the same width:
      no character to shade, and the word still can't wrap away from the box.
    """
    from PyQt6.QtGui import QTextCursor, QTextFormat, QFont, QFontMetricsF
    df = doc.defaultFont()
    rows, blk = [], doc.begin()
    while blk.isValid():
        if blk.text()[:1] in (CHECK_EMPTY, CHECK_DONE):
            rows.append(blk.position())
        blk = blk.next()
    for pos in reversed(rows):            # a deleted space shifts what follows
        t = doc.findBlock(pos).text()
        c = QTextCursor(doc)
        c.setPosition(pos)
        c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
        f = c.charFormat()
        f.clearProperty(QTextFormat.Property.IsAnchor)
        f.clearProperty(QTextFormat.Property.AnchorHref)
        f.setFontFamilies([_BOX_FONT])
        f.setProperty(QTextFormat.Property.OldFontFamily, _BOX_FONT)
        if t[1:2] in (" ", "\u00a0"):
            s = QTextCursor(doc)
            s.setPosition(pos + 2)            # format of the char before: the space
            w = QFontMetricsF(s.charFormat().font().resolve(df)).horizontalAdvance(t[1])
            f.setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)
            f.setFontLetterSpacing(w)         # = the space _print_hang measured
            s.setPosition(pos + 1)
            s.setPosition(pos + 2, QTextCursor.MoveMode.KeepAnchor)
            s.removeSelectedText()
        c.setCharFormat(f)


def _drop_non_links(doc) -> None:
    """On a CLONE for ODT and PDF: anchors that are not real links stop being
    anchors. Both writers turn every one into a hyperlink: the checklist boxes
    (anchors to the app-internal x-sticky-check — a click in a PDF viewer tried
    to open it, K-144) and text that merely CARRIES an empty link address —
    typed after a box, or a link cleared that way (recolor_links) — a link to
    nothing (K-141 ODT, K-144 PDF). Collected first, then written (a write can
    unite fragments — K-136)."""
    from PyQt6.QtGui import QTextCursor, QTextFormat
    href = QTextFormat.Property.AnchorHref
    spans, blk = [], doc.firstBlock()
    while blk.isValid():
        it = blk.begin()
        while not it.atEnd():
            frag = it.fragment(); f = frag.charFormat()
            if f.hasProperty(href) and f.anchorHref() in ("", CHECK_HREF):
                spans.append((frag.position(), frag.length()))
            it += 1
        blk = blk.next()
    for pos, length in spans:
        c = QTextCursor(doc)
        c.setPosition(pos)
        c.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
        f = c.charFormat()                    # the fragment's own format (one span)
        f.clearProperty(QTextFormat.Property.IsAnchor)
        f.clearProperty(href)
        c.setCharFormat(f)


def _flatten_alpha(doc, paper: str = "#ffffff") -> None:
    """ODF has no alpha: a translucent colour would be written at FULL strength
    — a done checklist item's faded text, and a translucent background (inline
    code chip overlay) as solid black. Pre-blend each onto the page colour (the
    chip onto the block's own box when it sits in a code block) in the cloned
    document so it reads as on screen."""
    from PyQt6.QtGui import QTextCursor, QTextCharFormat, QTextBlockFormat
    page = QColor(paper)

    def blend(col, under):
        a = col.alphaF()
        return QColor(round(col.red() * a + under.red() * (1 - a)),
                      round(col.green() * a + under.green() * (1 - a)),
                      round(col.blue() * a + under.blue() * (1 - a)))

    blk = doc.firstBlock()
    while blk.isValid():
        under = page
        bbr = blk.blockFormat().background()
        if bbr.style() != Qt.BrushStyle.NoBrush:
            if bbr.color().alpha() < 255:
                bf = QTextBlockFormat(blk.blockFormat())
                bf.setBackground(blend(bbr.color(), page))
                QTextCursor(blk).setBlockFormat(bf)
            under = blk.blockFormat().background().color()
        # Collected first, then written: a write can make a fragment equal to its
        # neighbour, Qt unites them and the iterator is left on a freed node (K-136).
        spans, it = [], blk.begin()
        while not it.atEnd():
            frag = it.fragment()
            cf = QTextCharFormat()
            br = frag.charFormat().foreground()
            if br.style() != Qt.BrushStyle.NoBrush and br.color().alpha() < 255:
                cf.setForeground(blend(br.color(), under))
            bg = frag.charFormat().background()
            if bg.style() != Qt.BrushStyle.NoBrush and bg.color().alpha() < 255:
                cf.setBackground(blend(bg.color(), under))
            if cf.properties():
                spans.append((frag.position(), frag.length(), cf))
            it += 1
        for pos, length, cf in spans:
            cur = QTextCursor(doc)
            cur.setPosition(pos)
            cur.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
            cur.mergeCharFormat(cf)
        blk = blk.next()


def _restore_code_fills(doc, ink, block_fill: bool = True) -> None:
    """Give a CLONED document opaque code fills for printing. On screen a code
    block's background and an inline chip's char background are transparent
    markers (the visible box/chip is painted by the editor's paintEvent, which
    drawContents does not run), so without this they'd vanish in the PDF.
    Inline code inside a code block sits on the box, so it gets the box-derived
    overlay (ink.code_inline_bg) rather than the paper tint. `block_fill=False`
    leaves code blocks' markers alone (the PDF paints their boxes itself)."""
    from PyQt6.QtGui import QTextCursor, QTextBlockFormat, QTextCharFormat
    code_bg, inline_bg = ink.code_bg, ink.inline_bg
    blk = doc.firstBlock()
    while blk.isValid():
        in_code = blk.blockFormat().background().style() != Qt.BrushStyle.NoBrush
        if in_code and block_fill:
            bf = QTextBlockFormat(blk.blockFormat())
            bf.setBackground(code_bg)
            cur = QTextCursor(doc); cur.setPosition(blk.position())
            cur.setBlockFormat(bf)
        # Block code's own chars never carry a char background, so any here is inline.
        chip_bg = ink.code_inline_bg if in_code else inline_bg
        # Collected first, then written (K-136 — see _flatten_alpha).
        spans, it = [], blk.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid() and frag.charFormat().background().style() != Qt.BrushStyle.NoBrush:
                spans.append((frag.position(), frag.length()))
            it += 1
        cf = QTextCharFormat(); cf.setBackground(chip_bg)
        for pos, length in spans:
            cur = QTextCursor(doc)
            cur.setPosition(pos)
            cur.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
            cur.mergeCharFormat(cf)
        blk = blk.next()


def _code_regions(doc):
    """(first, last) block pairs of each run of consecutive code blocks (a code
    block carries a background brush — the editor's transparent marker)."""
    from .widgets import table_cell
    regions, blk, start, prev = [], doc.firstBlock(), None, None
    while blk.isValid():
        code = blk.blockFormat().background().style() != Qt.BrushStyle.NoBrush
        if code and start is not None and table_cell(blk) != table_cell(start):
            regions.append((start, prev)); start = None     # a cell's code ends with it (K-211)
        if code and start is None:
            start = blk
        elif not code and start is not None:
            regions.append((start, prev)); start = None
        prev = blk
        blk = blk.next()
    if start is not None:
        regions.append((start, prev))
    return regions


def _paint_code_boxes(doc, painter, colour) -> None:
    """Paint each code block's rounded box as the editor does on screen
    (NoteTextEdit._code_region_rect): CODE_BLOCK_MARGIN wider than the text
    column on each side — so it lines up with normal text and the code sits
    inset — and CODE_BLOCK_PAD_Y past the first/last line box. A cloned
    document can't do this with a block background: Qt starts that AFTER the
    block's margin, so the box was shifted right with its text flush against
    the edge (user report 2026-11-21)."""
    from PyQt6.QtCore import QRectF
    from .widgets import (CODE_BLOCK_MARGIN, CODE_BLOCK_PAD_Y, CODE_BLOCK_RADIUS,
                          code_box_in_cell)
    width = doc.pageSize().width() if doc.pageSize().width() > 0 else doc.textWidth()
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colour))
    for first, last in _code_regions(doc):
        fl, ll = first.layout(), last.layout()
        if fl.lineCount() == 0 or ll.lineCount() == 0:
            continue
        in_cell = code_box_in_cell(first, last)
        if in_cell is not None:
            painter.drawRoundedRect(in_cell, CODE_BLOCK_RADIUS, CODE_BLOCK_RADIUS)
            continue
        l0, ln = fl.lineAt(0), ll.lineAt(ll.lineCount() - 1)
        left = fl.position().x() + l0.x() - CODE_BLOCK_MARGIN
        top = fl.position().y() + l0.y() - CODE_BLOCK_PAD_Y
        bottom = ll.position().y() + ln.y() + ln.height() + CODE_BLOCK_PAD_Y
        painter.drawRoundedRect(QRectF(left, top, width - 2 * left, bottom - top),
                                CODE_BLOCK_RADIUS, CODE_BLOCK_RADIUS)
    painter.restore()


def _drop_empty_brushes(doc) -> None:
    """Clear background brushes that are explicitly EMPTY (NoBrush). Text typed
    after switching inline code off carries one; Qt's ODF writer writes it as a
    BLACK background (user report 2026-11-21)."""
    from PyQt6.QtGui import QTextCursor
    spans, blk = [], doc.firstBlock()
    while blk.isValid():
        bf = blk.blockFormat()
        if bf.hasProperty(bf.Property.BackgroundBrush) and bf.background().style() == Qt.BrushStyle.NoBrush:
            bf.clearBackground()
            QTextCursor(blk).setBlockFormat(bf)
        it = blk.begin()
        while not it.atEnd():
            frag = it.fragment(); f = frag.charFormat()
            if f.hasProperty(f.Property.BackgroundBrush) and f.background().style() == Qt.BrushStyle.NoBrush:
                spans.append((frag.position(), frag.length(), f))
            it += 1
        blk = blk.next()
    for pos, length, f in spans:                # collected first: rewriting re-fragments
        f.clearBackground()
        cur = QTextCursor(doc); cur.setPosition(pos)
        cur.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
        cur.setCharFormat(f)


def _odt_join_code_lines(doc) -> None:
    """Make each run of code lines ONE paragraph, its lines joined by line
    breaks (U+2028). In ODT every code line was its own paragraph, and
    LibreOffice fills each paragraph separately, anti-aliasing the shared edge
    into a LIGHTER LINE between code lines (user report 2026-11-21, measured
    46→64/57). Giving them an equal border+padding (LibreOffice then joins the
    borders) did NOT cure it in the user's own note — one paragraph = one fill
    does. The merged paragraph keeps the first line's format and the last
    line's bottom margin. Runs that touch a list are left alone (joining would
    drop the list membership)."""
    from PyQt6.QtGui import QTextCursor
    for first, last in reversed(_code_regions(doc)):
        if first == last:
            continue
        blocks, blk = [], first
        while True:
            blocks.append(blk)
            if blk == last:
                break
            blk = blk.next()
        if any(b.textList() is not None for b in blocks):
            continue
        bottom = last.blockFormat().bottomMargin()
        start = first.position()
        for b in reversed(blocks[:-1]):          # back to front: positions stay valid
            sep = b.position() + b.length() - 1  # the paragraph separator
            cur = QTextCursor(doc); cur.setPosition(sep)
            cur.setPosition(sep + 1, QTextCursor.MoveMode.KeepAnchor)
            cur.insertText("\u2028")
        merged = doc.findBlock(start)
        bf = merged.blockFormat(); bf.setBottomMargin(bottom)
        QTextCursor(merged).setBlockFormat(bf)


def _odt_code_blocks(doc) -> None:
    """ODT can't paint the editor's box, only a paragraph fill — which starts
    AFTER the paragraph margin. So drop the code block's L/R margin (the fill
    then lines up with normal text); the text inset and the box's top/bottom
    padding are added to the written file by _odt_code_padding, so take the
    padding out of the top/bottom margin here to keep the same spacing."""
    from PyQt6.QtGui import QTextCursor
    from .widgets import CODE_BLOCK_PAD_Y
    blk = doc.firstBlock()
    while blk.isValid():
        bf = blk.blockFormat()
        if bf.background().style() != Qt.BrushStyle.NoBrush:
            bf.setLeftMargin(0); bf.setRightMargin(0)
            if bf.topMargin() > 0:
                bf.setTopMargin(max(0.0, bf.topMargin() - CODE_BLOCK_PAD_Y))
            if bf.bottomMargin() > 0:
                bf.setBottomMargin(max(0.0, bf.bottomMargin() - CODE_BLOCK_PAD_Y))
            QTextCursor(blk).setBlockFormat(bf)
        blk = blk.next()


def _odt_indents(doc) -> None:
    """On a CLONE for ODT: fold a line's indent LEVEL into its left margin, as
    the note lays it out (level × the document's indent width). Qt 6.4's ODF
    writer writes margin-left = margin + indent — the level as ONE pixel — so a
    checklist sub-item sat flush with its parent (review 2026-11 K-66). List
    lines are left alone: their level is in the list style."""
    from PyQt6.QtGui import QTextCursor
    step = doc.indentWidth()
    blk = doc.firstBlock()
    while blk.isValid():
        bf = blk.blockFormat()
        if bf.indent() > 0 and blk.textList() is None:
            bf.setLeftMargin(bf.leftMargin() + bf.indent() * step)
            bf.setIndent(0)
            QTextCursor(blk).setBlockFormat(bf)
        blk = blk.next()


def _odt_half_emoji(doc) -> None:
    """On a CLONE for ODT: half an emoji becomes "\ufffd", as in the other files.
    Qt's writer stops at one — nothing after it was written, and LibreOffice
    refused the file (review 2026-12 K-250). Fragment by fragment, as it writes."""
    halves, blk = [], doc.begin()
    while blk.isValid():
        it = blk.begin()
        while not it.atEnd():
            frag = it.fragment()
            it += 1
            pos = frag.position()
            for ch in frag.text():
                if _LONE_SURROGATE.match(ch):
                    halves.append(pos)
                pos += 2 if ch > "\uffff" else 1
        blk = blk.next()
    for pos in halves:                     # collected first, then written (K-136)
        c = QTextCursor(doc)
        c.setPosition(pos)
        c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
        c.insertText("\ufffd")               # in the format of what it replaces


def _odt_whole_tables(xml: str, doc) -> str:
    """content.xml with the lists and tables put together again from `doc`, the
    document it was written from; Qt's own lines, styles and columns stay.

    Qt 6.4's writer ends a list only when it writes the next line outside it —
    already inside the table below, or in the next cell — so it closed the wrong
    element; it opens a new cell for every LINE of a cell, leaves out the places
    merged cells cover, and puts a table inside a cell straight into the row.
    LibreOffice then showed none of the table, or not the cells pushed out of it
    (review 2026-12 K-249). A list that goes on after a line or a table is a new
    one in the file: its first item says its number, else it was 1 again (K-251).
    A note with neither comes out as Qt wrote it."""
    head, start, rest = xml.partition("<office:text>")
    body, end, tail = rest.rpartition("</office:text>")
    lines = re.findall(r"<text:p(?:\s[^>]*)?/>|<text:p(?:\s[^>]*)?>.*?</text:p>", body, re.S)
    tables = iter(re.findall(
        r"<table:table(?:\s[^>]*)?>(?:\s*<table:table-column[^>]*/>)*", body))
    cells = [t.rstrip("/> ") + ">" for t in re.findall(r"<table:table-cell[^>]*>", body)]
    in_cells, blk = {}, doc.begin()        # line number → which of `cells` is its
    while blk.isValid():
        if QTextCursor(blk).currentTable() is not None:
            in_cells[blk.blockNumber()] = len(in_cells)
        blk = blk.next()
    if len(lines) != doc.blockCount() or len(cells) != len(in_cells):
        return xml                         # not the writer this was made for
    out = []

    def write(blk, last, outer):           # the lines and tables of a cell or the note
        lists = []                         # the open ones, outermost first

        def close():
            lists.pop()
            out.append("</text:list>" + ("</text:list-item>" if lists else ""))

        while blk.isValid() and blk.position() <= last:
            table, number = QTextCursor(blk).currentTable(), blk.blockNumber()
            if table is not None and table.objectIndex() != outer:   # one in here
                while lists:
                    close()
                write_table(table)
                blk = doc.findBlock(table.lastPosition() + 1)
                continue
            own, at, blk = blk.textList(), blk, blk.next()
            if own is None:
                while lists:
                    close()
                out.append(lines[number])
                continue
            level, me = max(1, own.format().indent()), own.objectIndex()
            while lists and lists[-1] != me and len(lists) >= level:
                close()
            goes_on = ""
            if len(lists) < level and own.itemNumber(at):
                goes_on = f' text:start-value="{own.itemNumber(at) + 1}"'
            while len(lists) < level:
                deepest = len(lists) == level - 1
                out.append(("<text:list-item>" if lists else "") + (
                    f'<text:list text:style-name="L{own.formatIndex()}">' if deepest else "<text:list>"))
                lists.append(me)
            out.append(f"<text:list-item{goes_on}>{lines[number]}</text:list-item>")
        while lists:
            close()

    def write_table(table):
        out.append(next(tables))
        for row in range(table.rows()):
            out.append("<table:table-row>")
            for col in range(table.columns()):
                cell = table.cellAt(row, col)
                if (cell.row(), cell.column()) != (row, col):
                    out.append("<table:covered-table-cell/>")
                    continue
                out.append(cells[in_cells[cell.firstCursorPosition().blockNumber()]])
                write(cell.firstCursorPosition().block(),
                      cell.lastCursorPosition().position(), table.objectIndex())
                out.append("</table:table-cell>")
            out.append("</table:table-row>")
        out.append("</table:table>")

    write(doc.begin(), doc.lastBlock().position(), doc.rootFrame().objectIndex())
    return head + start + "".join(out) + end + tail


def _odt_finish(path: str, doc) -> None:
    """Put right in the written ODT what Qt's ODF writer can't: its tables
    (_odt_whole_tables) and the code paragraphs' padding (it has none, so this
    edits content.xml). The padding insets EVERY line of the box — a first-line
    indent left a soft-wrapped tail and the joined lines (_odt_join_code_lines)
    flush against the edge — and gives the box vertical padding like the note.
    Also drops the stray <text:tab/> Qt 6.4's writer puts before every
    <text:line-break/> (U+2028: joined code lines, and Shift+Enter)."""
    import io, zipfile
    from .widgets import CODE_BLOCK_MARGIN, CODE_BLOCK_PAD_Y
    pt = lambda px: f"{px * 72.0 / 96.0:g}pt"
    extra = (f' fo:padding-left="{pt(CODE_BLOCK_MARGIN)}" fo:padding-right="{pt(CODE_BLOCK_MARGIN)}"'
             f' fo:padding-top="{pt(CODE_BLOCK_PAD_Y)}" fo:padding-bottom="{pt(CODE_BLOCK_PAD_Y)}"')

    def pad(m):                         # <… fo:background-color="#c" …/> → + padding
        return f'{m.group(1)}{extra}{m.group(2)}'

    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    done = io.BytesIO()
    with zipfile.ZipFile(done, "w") as out:   # same entries/order: mimetype stays first, stored
        for info, data in items:
            if info.filename == "content.xml":
                xml = re.sub(r'(<style:paragraph-properties\b[^>]*?fo:background-color="[^"]+"[^>]*?)\s*(/?>)',
                             pad, _odt_whole_tables(data.decode("utf-8"), doc))
                data = re.sub(r'<text:tab/>\s*(<text:line-break/>)', r'\1', xml).encode("utf-8")
            out.writestr(info, data)
    # Into the file itself, as the other formats: a file moved over it broke a
    # symlink, opened a private file to others and failed where only the file
    # can be written (review 2026-12 O-130).
    with open(path, "wb") as f:
        f.write(done.getvalue())


def _odt_font_families(doc) -> None:
    """Qt 6.4's ODF writer writes only the OLD font-family property (0x2000);
    fonts set with setFontFamilies (code, a picked font) came out in the default
    "Sans". Mirror the first family into the old property."""
    from PyQt6.QtGui import QTextCursor, QTextCharFormat, QTextFormat
    old = QTextFormat.Property.OldFontFamily
    spans, blk = [], doc.firstBlock()
    while blk.isValid():
        it = blk.begin()
        while not it.atEnd():
            frag = it.fragment(); f = frag.charFormat()
            fams = f.fontFamilies()
            if fams and not f.hasProperty(old):
                spans.append((frag.position(), frag.length(), fams[0]))
            it += 1
        blk = blk.next()
    for pos, length, fam in spans:
        cf = QTextCharFormat(); cf.setProperty(old, fam)
        cur = QTextCursor(doc); cur.setPosition(pos)
        cur.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
        cur.mergeCharFormat(cf)


def to_pdf(document, path: str, page_color: str = None) -> None:
    """Render the note's document to a PDF at `path`.

    Fills each page edge-to-edge with the note's colour (the sticky-note look),
    then lays the text inside the margins. Uses QPdfWriter (QtGui — no
    QtPrintSupport dependency) with manual pagination, which is what lets us
    paint a full-page background and add page numbers; QTextDocument.print()
    can do neither.

    Rendered at 96 DPI on purpose: the note's text edit is styled with a PIXEL
    font size (QSS "font-size: 16px"), so text inheriting the document's default
    font is pixel-sized. At QPdfWriter's default 1200 DPI those pixels become
    ~1pt (microscopic: 16 × 72 / 1200 = 0.96pt). 96 DPI maps 16px → 12pt, matching
    the screen, while explicit point sizes stay correct (points are DPI-independent).

    Page numbers appear only when the note spans more than one page — a lone
    sticky note shouldn't be stamped with "1". The document is cloned so the live
    on-screen note is never disturbed.
    """
    from PyQt6.QtGui import QPdfWriter, QPageSize, QPageLayout, QPainter, QColor, QFont
    from PyQt6.QtCore import QMarginsF, QRectF, QSizeF, Qt

    writer = QPdfWriter(path)
    writer.setResolution(96)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)

    doc = _copy_document(document)
    doc.setDefaultFont(document.defaultFont())
    _print_hang(doc)

    # On screen a code block's background is a transparent marker (the visible
    # rounded box is painted by the editor's paintEvent, which drawContents does
    # not run). The PDF paints the same boxes itself (_paint_code_boxes); inline
    # chips get an opaque fill. Derived from the page colour.
    ink_text = None                     # uncoloured text: Qt's default black
    code_box = None
    if page_color:
        from .theme import note_ink
        ink = note_ink(QColor(page_color))
        ink_text = ink.text             # …or, on a note page, the note's ink
        code_box = ink.code_bg
        _restore_code_fills(doc, ink, block_fill=False)
        # The page is the note's colour: on a dark one draw palette colours as
        # their dark twins, as the editor does (its highlighter isn't in a clone).
        _display_palette(doc, ink.dark)
    _drop_non_links(doc)                # boxes and empty hrefs: no PDF links (K-144)

    painter = QPainter()
    if not painter.begin(writer):
        raise RuntimeError(f"Could not open {path} for writing")
    try:
        res    = writer.resolution()
        layout = writer.pageLayout()
        full   = layout.fullRectPixels(res)     # whole page (device px)
        paint  = layout.paintRectPixels(res)    # area inside margins
        off_x, off_y = paint.x(), paint.y()     # painter (0,0) == page (off_x, off_y)
        vp = QRectF(painter.viewport())         # content area, origin (0,0)

        pad      = 14                           # extra text inset inside the margins
        footer_h = 22                           # reserved strip for the page number
        inner_w  = vp.width() - 2 * pad

        # Does the note fit on one page (so no footer is needed)?
        doc.setPageSize(QSizeF(inner_w, vp.height() - 2 * pad))
        multipage = doc.pageCount() > 1
        if multipage:
            text_h = vp.height() - 2 * pad - footer_h
            doc.setPageSize(QSizeF(inner_w, text_h))
            pages = doc.pageCount()
        else:
            text_h = vp.height() - 2 * pad
            pages = 1

        for pg in range(pages):
            if pg > 0:
                writer.newPage()

            if page_color:                      # full-bleed note colour
                painter.fillRect(
                    QRectF(-off_x, -off_y, full.width(), full.height()),
                    QColor(page_color))

            painter.save()                      # text slice for this page
            painter.translate(pad, pad - pg * text_h)
            clip = QRectF(0, pg * text_h, inner_w, text_h)
            if code_box is not None:
                # A box overhangs its lines by CODE_BLOCK_PAD_Y: let it reach
                # into the page padding at the very top and bottom (inner page
                # breaks still cut it, like the text).
                bclip = clip.adjusted(0, -pad if pg == 0 else 0,
                                      0, pad if pg == pages - 1 else 0)
                painter.save(); painter.setClipRect(bclip)
                _paint_code_boxes(doc, painter, code_box)
                painter.restore()
            painter.setClipRect(clip)
            _draw_text(doc, painter, clip, ink_text)
            painter.restore()

            if multipage:                       # subtle centred page number
                painter.save()
                f = QFont(); f.setPointSize(9)
                painter.setFont(f)
                painter.setPen(QColor("#9a9a9a"))
                painter.drawText(
                    QRectF(0, vp.height() - footer_h, vp.width(), footer_h),
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                    str(pg + 1))
                painter.restore()
    finally:
        painter.end()


PNG_SCALE = 3   # render at 3x the note's on-screen size, so the image stays crisp when zoomed
PNG_MAX_PX = 32000   # device-pixel height cap: a very long note drops to a lower scale
PNG_MAX_AREA = 80_000_000   # …and the area (4 bytes each): a maximized one took 750 MB (O-154)


def render_note_png(note, path: str, scale: int = PNG_SCALE) -> None:
    """Save a clean card image of `note` as PNG: the note's colour as a solid,
    rounded rectangle with the note's live text composited on top (no header or
    toolbar). The note's opacity setting is ignored — the paper is fully opaque.

    The WHOLE note, not just the part scrolled into view (K-70): the text edit is
    rendered in viewport-high strips, scrolled to each in turn, so everything the
    editor paints itself (code boxes, inline chips, the dark-note highlighter)
    comes out exactly as on screen. Each strip draws only rows not drawn yet —
    redrawing an antialiased edge would blend it twice. The selection and the
    caret are left out, and hover overlays (K-74); scroll, cursor, interaction
    flags and the overlays are restored after.

    Rendered at `scale`x the on-screen size onto a high-DPI pixmap so glyphs are
    rasterised at full resolution (crisp when zoomed), not upscaled afterwards.
    Raises IOError if the file can't be written."""
    te = note.text_edit
    bar = te.verticalScrollBar()
    vp = te.viewport().geometry()             # viewport rect inside the text edit
    w, h = te.width(), te.height() + bar.maximum()
    scale = max(1, min(scale, PNG_MAX_PX // max(1, h),
                       math.isqrt(PNG_MAX_AREA // max(1, w * h))))

    canvas = QPixmap(w * scale, h * scale)
    canvas.setDevicePixelRatio(scale)         # paint in logical coords, store at scale x
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    paper = QColor(note.color)
    paper.setAlpha(255)                       # solid, regardless of note opacity
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(paper)
    painter.drawRoundedRect(QRectF(0, 0, w, h), 10.0, 10.0)

    from PyQt6.QtWidgets import QWidget
    # Hover overlays living in the viewport (the code block's Copy button, the
    # drag-reorder line) are UI, not the note — keep them out of the image (K-74).
    overlays = [ov for ov in te.viewport().findChildren(
                    QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly) if ov.isVisible()]
    scroll = bar.value()
    cursor = QTextCursor(te.textCursor())
    flags = te.textInteractionFlags()
    # The code boxes and chips follow the note's background opacity on screen;
    # on the image's SOLID paper that only faded them (K-77) — draw them solid.
    alpha = te.paper_alpha
    blocked = te.blockSignals(True)           # a temporary cursor is not a user move
    try:
        for ov in overlays:
            ov.hide()
        te.paper_alpha = 255
        bare = QTextCursor(cursor); bare.clearSelection()
        te.setTextCursor(bare)                                  # no selection drawn
        te.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)  # no caret
        drawn, v = 0, 0                       # canvas rows done; current scroll
        while True:
            bar.setValue(v)
            top = max(0, drawn - v)           # first not-yet-drawn row, text-edit coords
            # DrawChildren (not the window background) keeps the text_edit's
            # transparent backdrop from painting over the paper — only the text.
            te.render(painter, QPoint(0, v + top), QRegion(0, top, w, te.height() - top),
                      te.RenderFlag.DrawChildren)
            drawn = v + vp.bottom() + 1
            if v >= bar.maximum():
                break
            v = min(v + vp.height(), bar.maximum())
    finally:
        te.paper_alpha = alpha
        te.setTextInteractionFlags(flags)
        te.setTextCursor(cursor)
        bar.setValue(scroll)
        for ov in overlays:
            ov.show()
        te.blockSignals(blocked)
        painter.end()

    if not canvas.save(path, "PNG"):
        raise IOError(f"Could not write PNG to {path}")
