"""Reusable note sub-widgets: the text editor and the draggable header."""

import html
import math
import os
import re
import subprocess
import time
from contextlib import contextmanager

from PyQt6.QtWidgets import QTextEdit, QFrame, QWidget, QApplication, QPushButton, QMessageBox
from PyQt6.QtCore import Qt, QUrl, QPoint, QRect, QRectF, QSize, pyqtSignal, QTimer, QMimeData, QEvent
from PyQt6.QtGui import (
    QTextBlockFormat, QTextCharFormat, QTextFormat, QColor, QDesktopServices,
    QTextCursor, QPainter, QPen, QPixmap, QAction, QKeySequence, QBrush, QIcon,
    QTextListFormat, QTextFrame, QTextFrameFormat, QFontMetrics, QFontMetricsF,
    QDragLeaveEvent, QSyntaxHighlighter,
    QFontDatabase, QFontInfo, QTextDocument, QKeyEvent,
)

from .config import outside_env
from .i18n import tr
from .safe_doc import NOTHING_THERE, SafeDocument
from .icons import _make_lock_icon, _SVG_COPY, _HAS_SVG
from .theme import LINK_COLORS, link_color, display_colour, note_ink, store_colour, DARK_INK, LIGHT_INK

# A table cell with a code line first: Qt reads that line's background (the
# code marker) into the cell, writes it out as the cell's, and the next read
# gives it to EVERY line in the cell — plain lines became code (review 2026-12
# K-209). Saved and read without it. Only Qt's own spelling of the marker.
_CELL_MARKER_RE = re.compile(r'(<td\b[^>]*?) bgcolor="transparent"')


def without_cell_code_marker(html: str) -> str:
    return _CELL_MARKER_RE.sub(r"\1", html)


# A line put between a list item and a table while the HTML is written, and taken
# out of it again (_items_above_list_tables, review 2026-12 K-248).
_TABLE_GAP = "\ue000table\ue000"
_TABLE_GAP_RE = re.compile(r"\n?<p\b[^>]*>(?:<span\b[^>]*>)?" + _TABLE_GAP + r"(?:</span>)?</p>")


def table_cell(block):
    """The table cell a line stands in, as something to compare; None outside."""
    c = QTextCursor(block)
    t = c.currentTable()
    return (t.firstPosition(), t.cellAt(c).row(), t.cellAt(c).column()) if t else None


def code_box_in_cell(first, last):
    """The code box (document coordinates) for the lines first..last of a table
    cell, None outside a table: as wide as the cell, not the note — it covered
    the cells beside it (review 2026-12 K-211). Used on screen and in the PDF.
    At the cell's top and bottom Qt drops the lines' margins, so there the box
    only grows into the cell's own padding."""
    c = QTextCursor(first)
    t = c.currentTable()
    if t is None or not first.layout().lineCount() or not last.layout().lineCount():
        return None
    fmt, cell = t.format(), t.cellAt(c)
    edge = min(CODE_BLOCK_PAD_Y,
               fmt.cellPadding() + (0 if fmt.border() else fmt.cellSpacing() / 2))
    up = edge if cell.firstCursorPosition().block() == first else CODE_BLOCK_PAD_Y
    down = edge if cell.lastCursorPosition().block() == last else CODE_BLOCK_PAD_Y
    # The line's own position is the cell's; only the layout knows the page's.
    place = first.document().documentLayout().blockBoundingRect
    p1, p2 = place(first).topLeft(), place(last).topLeft()
    l1, l2 = first.layout().lineAt(0), last.layout().lineAt(last.layout().lineCount() - 1)
    top = p1.y() + l1.y() - up
    return QRectF(p1.x() + l1.x() - CODE_BLOCK_MARGIN, top,
                  l1.width() + 2 * CODE_BLOCK_MARGIN, p2.y() + l2.y() + l2.height() + down - top)


# Matches http(s):// URLs and bare www. URLs in pasted plain text.
_URL_RE = re.compile(r'(https?://[^\s]+|www\.[^\s]+)')
# Light-note web-link colour — the colour the document STORES; on a dark note
# the editor draws the dark-note variant from theme.LINK_COLORS (drawn_colour).
_LINK_COLOR_WEB    = LINK_COLORS["web"][0]      # http/https — familiar blue
_TRAIL_PUNCT = ').,;:!?]}\'"'
_PAIRS = {")": "(", "]": "[", "}": "{"}   # a closer at a URL's end stays when its opener is inside

# Inline checklist: the box is a single clickable glyph at the start of a line,
# implemented as an anchor so the existing anchor-click path detects the click.
# Its href is a private sentinel the click handler treats as "toggle" (never
# opened as a URL), and which link-editing ignores so the box otherwise behaves
# like a normal character. Checked items get struck through and dimmed.
CHECK_EMPTY = "\u2610"          # ☐
CHECK_DONE  = "\u2611"          # ☑
CHECK_HREF  = "x-sticky-check"
# The space after the box is a NO-BREAK space: a plain one was a break
# opportunity, so a long word that didn't fit moved whole to the next line and
# left the box alone on the first (user report 2026-11-29). Copies carry a plain
# space (Qt's toPlainText maps it); notes saved with a plain one convert on load.
CHECK_SPACE = "\u00a0"
# List indentation: bullet lists get their offset from the QTextList
# (level × LIST_INDENT_WIDTH), checklists are plain lines nudged in by a base
# left margin. Tuned so the two sit close together instead of "bullet way in,
# checkbox flush at the edge".
LIST_INDENT_WIDTH = 22          # was Qt's default 40 — brings bullets in
CHECK_LEFT_MARGIN = 10          # base inset for checklist lines (was flush at 0)
# The ☐ glyph is only cap-height tall (13×12 px beside a 12 px "H"), so it is
# DRAWN this much bigger than its line's text — display only (_InkHighlighter),
# the stored format keeps the text's size (user request 2026-11-23; 1.25 read
# as too big on GNOME).
CHECK_BOX_DRAW_SCALE = 1.15
# …and drawn this much LOWER (% of its height, QTextCharFormat.baselineOffset):
# the glyph stands on the baseline and its top is 2 px above the capitals, so
# the text looked low in the box (user 2026-11-23, picked option C of
# recomb/box_offset_xcb.png). The row's height doesn't change.
CHECK_BOX_BASELINE_SHIFT = -12
LIST_MARKER_GAP = 3             # min px between the note's edge and a list marker (K-12)
_CHECK_DONE_COLOR = "#9aa0a6"   # LEGACY done grey (items ticked before 2026-10-15)
# A done item keeps its own colour, faded: rgba round-trips through the saved
# HTML, so unticking can restore the colour exactly (a fixed grey destroyed it).
# A little stronger on dark notes, where a faded colour loses contrast fastest:
# the document STORES _DONE_ALPHA (light-note look), the dark one is only drawn
# (drawn_colour).
_DONE_ALPHA      = 120
_DONE_ALPHA_DARK = 165
# The done strike and the user's OWN (Ctrl+S) look the same, and unticking
# removed both (K-51). Ticking tags a run the user had already struck with an
# underline colour — the only char property that survives the saved HTML
# without changing the text (text-decoration-color, measured). Qt 6.4.2 draws
# the STRIKE in that colour too (measured), so it must always equal the colour
# the text is drawn in: _set_done_look, the dark-note highlighter and the dark
# PDF (export._display_palette) keep it so.
_OWN_STRIKE_MARK = QTextFormat.Property.TextUnderlineColor
_DRAG_LINE_COLOR  = "#2f6fed"   # insertion line during a checklist drag (UI accent)

CODE_FONT_FAMILY = "Monospace"   # code-block glyphs; system resolves it
CODE_BLOCK_RADIUS = 6            # rounded-corner radius of a code block's box (px)
CODE_BLOCK_MARGIN = 9            # text inset (block L/R margin) so glyphs aren't flush with the box
CODE_BLOCK_PAD_Y  = 8            # box grows this far past the code LINE box, top and bottom
CODE_BLOCK_GAP    = 3            # clear space left between the box and the lines outside it
CODE_INLINE_PAD_X = 1            # inline chip extends this far past the glyph INK (not the
                                 # advance box) on each side, so every chip shows the SAME
                                 # padding whatever glyphs sit at its edges (their side
                                 # bearings vary 0–1px)
CODE_INLINE_RADIUS = 4           # rounded-corner radius of an inline-code chip (px)
# Code (block AND inline) is MARKED by a TRANSPARENT background brush (a real
# brush, so the _is_* checks still detect it) instead of a visible fill: Qt paints
# backgrounds as plain rectangles with no corner radius, so the visible box/chip
# is drawn by paintEvent as a rounded rect instead. Transparent, not NoBrush.
_CODE_MARK_BG = QColor(0, 0, 0, 0)


class _DragOverlay(QWidget):
    """Transparent overlay over the editor viewport, shown only while a checklist
    line is being dragged. Paints a semi-transparent 'ghost' of the plucked row
    that follows the cursor, plus a horizontal insertion line marking where the
    row will drop. Mouse-transparent so the editor keeps receiving move/release."""

    def __init__(self, viewport):
        super().__init__(viewport)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._ghost = None       # QPixmap of the dragged row
        self._ghost_y = 0        # top Y (viewport coords) to paint the ghost
        self._line_y = None      # insertion line Y, or None to hide
        self._line_color = QColor(_DRAG_LINE_COLOR)
        self._halo_color = QColor(255, 255, 255, 150)
        self.hide()

    def start(self, pixmap: QPixmap, ghost_y: int, line_color: QColor, halo_color: QColor):
        self._ghost = pixmap
        self._ghost_y = ghost_y
        self._line_color = line_color
        self._halo_color = halo_color
        self._line_y = None
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.update()

    def update_drag(self, ghost_y: int, line_y):
        self._ghost_y = ghost_y
        self._line_y = line_y
        self.update()

    def finish(self):
        self._ghost = None
        self._line_y = None
        self.hide()

    def paintEvent(self, event):
        if self._ghost is None and self._line_y is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._ghost is not None:
            gy = int(self._ghost_y)
            w, h = self._ghost.width(), self._ghost.height()
            # soft shadow so the row reads as 'lifted' off the list
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 45))
            p.drawRoundedRect(QRect(5, gy + 3, w, h), 5, 5)
            p.setOpacity(0.8)
            p.drawPixmap(4, gy, self._ghost)
            p.setOpacity(1.0)
        if self._line_y is not None:
            y = int(self._line_y)
            x1, x2 = 12, self.width() - 12
            # A faint opposite-tone halo under the line keeps it legible even on
            # mid-tone backgrounds; the main line is chosen to contrast the note.
            halo = QPen(self._halo_color, 4)
            halo.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(halo)
            p.drawLine(x1, y, x2, y)
            main = QPen(self._line_color, 2)
            main.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(main)
            p.drawLine(x1, y, x2, y)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._line_color)
            p.drawEllipse(QRect(6, y - 4, 8, 8))


# Schemes a note may hand to xdg-open. Everything else is refused: pasted web
# HTML can carry any href it likes (javascript:, data:, …) behind innocuous link
# text, and this app has no use for those. Keep the list to what notes actually
# hold — web pages, local files/folders, e-mail addresses.
_SAFE_SCHEMES = ("http://", "https://", "file://", "mailto:")

# Copied lines that START inside a bullet/numbered item: Qt's copy puts an empty
# block before the first item (it carries the item's list), so a paste on an
# empty line left that line empty above the items. The paste removes it (K-140).
_LIST_LEAD_MIME = "application/x-sticky-notes-list-lead"
# Copied code: the note's own HTML, for a paste in a note (_code_for_others).
_OWN_HTML_MIME = "application/x-sticky-notes-html"
_HTML_LINE_RE = re.compile(r"(<(p|pre)\b[^>]*>).*?</\2>", re.DOTALL)

# The end of a Firefox copy's text/_moz_htmlcontext when what was selected lies
# in one list, or in one of its items: the tag of that list, and the item.
_LIST_AROUND = re.compile(r"(<(ul|ol)\b[^<]*>)(<li\b[^<]*></li>)?</\2>", re.IGNORECASE)
_BARE_ITEMS = re.compile(r"\s*(<meta\b[^>]*>\s*)*<li\b", re.IGNORECASE)

# What stands for a picture in a text (NoteTextEdit.drop_pictures).
_OBJECT_CHAR = "\ufffc"

# One emoji: a keycap, or a symbol with its modifiers (look, skin, joiner, flag
# tags). Not the checklist boxes (U+2610, U+2611) — one would sit mid-line. No
# character is both a symbol and a modifier: a long row would be tried in 2^n ways.
_EMOJI_RE = re.compile(
    "(?:[0-9#*]\ufe0f?\u20e3|"
    "[\u00a9\u00ae\u203c\u2049\u2122\u2139\u2194-\u21aa\u231a-\u23ff\u24c2\u25aa-\u25fe"
    "\u2600-\u260f\u2612-\u27bf\u2934\u2935\u2b05-\u2b55\u3030\u303d\u3297\u3299\U0001f000-\U0001f3fa\U0001f400-\U0001faff]"
    "[\ufe0f\u200d\U0001f3fb-\U0001f3ff\U000e0020-\U000e007f]*)+")


def _picture_emoji(fmt) -> str:
    """The emoji a picture stands for, or "". Web pages draw emoji as pictures
    described by the emoji itself: <img alt="😀"> (review 2026-12 K-198)."""
    alt = fmt.property(QTextFormat.Property.ImageAltText)
    return alt if isinstance(alt, str) and len(alt) <= 16 and _EMOJI_RE.fullmatch(alt) else ""


def _open_url(href: str):
    """Open a URL / file path in the user's default app, detached and with its
    output silenced — so GTK startup chatter from the browser or file manager
    (e.g. the harmless 'atk-bridge' notice) never lands in our terminal. Falls
    back to Qt's opener if xdg-open isn't available.

    Refuses anything outside _SAFE_SCHEMES, and refuses .desktop files: on GNOME
    xdg-open LAUNCHES a desktop entry rather than showing it, so a link pasted
    from a web page could run a program the user never chose. The link text is
    attacker-controlled and can read like anything, which is why the decision
    can't be left to how the link looks."""
    low = href.strip().lower()
    if not low.startswith(_SAFE_SCHEMES):
        print(f"[link] refusing to open unsupported scheme: {href[:60]}")
        return
    # Checked on the DECODED path as well: xdg-open decodes the URL, so
    # `x%2Edesktop` / `x.desk%74op` would still open x.desktop (K-137).
    path = QUrl(href.strip()).path(QUrl.ComponentFormattingOption.FullyDecoded).lower()
    if low.split("?")[0].split("#")[0].endswith(".desktop") or path.endswith(".desktop"):
        print(f"[link] refusing to open a desktop entry: {href[:60]}")
        return
    try:
        subprocess.Popen(
            ["xdg-open", href],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=outside_env(),
        )
    except Exception:
        QDesktopServices.openUrl(QUrl(href))


def drawn_colour(fmt, block_text: str, dark: bool):
    """The colour a char is DRAWN in on a light/dark note, or None when that is
    its stored colour. The document stores the light-note look (theme.
    store_colour); on a dark note links, the explicit checklist ink and palette
    colours show their dark-note variant, and a done item's fade the stronger
    dark-note alpha. Shared by the editor's highlighter and the PDF export."""
    if not dark or fmt.foreground().style() == Qt.BrushStyle.NoBrush:
        return None
    old = fmt.foreground().color()
    href = fmt.anchorHref() if fmt.isAnchor() else ""
    col = QColor(display_colour(old.name(), True, link=bool(href) and href != CHECK_HREF))
    col.setAlpha(old.alpha())
    if old.alpha() < 255 and block_text[:1] == CHECK_DONE:
        col.setAlpha(_DONE_ALPHA_DARK)
    return None if col.rgba() == old.rgba() else col


class _InkHighlighter(QSyntaxHighlighter):
    """Draws the dark-note look (drawn_colour) — DISPLAY only. A highlighter
    format lives in the block layout, not the document: no undo step, not
    saved, not copied, not exported to ODT. Writing the dark look INTO the
    document leaked into all of those (measured 2026-11-15/19): Ctrl+Z after
    the auto theme reverted links/boxes, copies pasted near-white."""

    def __init__(self, document):
        super().__init__(document)
        self.dark = False

    def highlightBlock(self, text):
        box_row = text[:1] in (CHECK_EMPTY, CHECK_DONE)
        if not (self.dark or box_row):
            return
        block = self.currentBlock()
        off = block.position()
        it = block.begin()
        while self.dark and not it.atEnd():
            frag = it.fragment()
            it += 1
            col = drawn_colour(frag.charFormat(), text, True)
            if col is not None:
                nf = QTextCharFormat()
                nf.setForeground(col)
                if frag.charFormat().hasProperty(_OWN_STRIKE_MARK):
                    nf.setUnderlineColor(col)     # the strike is drawn in it (K-51)
                self.setFormat(frag.position() - off, frag.length(), nf)
        if box_row:
            # setFormat REPLACES the range's display format, so the box's dark
            # colour (if any) goes into the same format as its drawn size.
            nf = self.box_display_format(block)
            col = drawn_colour(block.begin().fragment().charFormat(), text, True) if self.dark else None
            if col is not None:
                nf.setForeground(col)
            self.setFormat(0, 1, nf)

    def box_display_format(self, block) -> QTextCharFormat:
        """The box's DRAWN size, baseline and font (no colour) — what
        highlightBlock lays it out with, and what a checklist row's hanging
        indent is measured from (NoteTextEdit._box_hang)."""
        text = block.text()
        # Size and font come from the item's TEXT (its first letter), so
        # restyling the text carries the box along like a bullet marker;
        # an empty item uses the box's own format.
        box = block.begin().fragment().charFormat()
        skip = NoteTextEdit._box_len(text)
        src, first = box, block.position() + skip
        it = block.begin()
        while len(text) > skip and not it.atEnd():
            frag = it.fragment()
            it += 1
            if frag.position() <= first < frag.position() + frag.length():
                src = frag.charFormat()
                break
        nf = QTextCharFormat()
        nf.setFontPointSize(self._point_size(src) * CHECK_BOX_DRAW_SCALE)
        if CHECK_BOX_BASELINE_SHIFT:
            nf.setBaselineOffset(CHECK_BOX_BASELINE_SHIFT)
        # …but never a MONOSPACE font: in one the ☐ is squeezed into the
        # narrow cell, 10×11 px against 16×15 (measured) — inline code on
        # the first word (K-31), a note re-fonted to Monospace (K-34). The
        # box keeps its own font then, or else the note's.
        pick = src if src.fontFamilies() else box
        if NoteTextEdit._is_monospace(pick):
            pick = box if (box.fontFamilies()
                           and not NoteTextEdit._is_monospace(box)) else None
        if pick is None:
            nf.setFontFamilies([self.document().defaultFont().family()])
        elif pick.fontFamilies():
            nf.setFontFamilies(pick.fontFamilies())
        return nf

    def _point_size(self, fmt) -> float:
        """The box's own size: its point size, a web pixel size in points, or
        the note's default font."""
        if fmt.fontPointSize() > 0:
            return fmt.fontPointSize()
        px = fmt.font().pixelSize()
        if px > 0:
            return px * 72.0 / 96.0
        pt = self.document().defaultFont().pointSizeF()
        return pt if pt > 0 else 13.0


class NoteTextEdit(QTextEdit):
    """QTextEdit with bullet-exit on Enter and formatting shortcuts (Ctrl+B/I/U/S)."""

    # Emitted when Enter drops the caret out of a bullet list in place (the caret
    # position is unchanged, so cursorPositionChanged doesn't fire) — lets the
    # toolbar refresh the bullet button instead of leaving it stuck highlighted.
    list_exited = pyqtSignal()
    # Ctrl+Z / Ctrl+Y (key or menu) ran: the note re-reads its toolbar (K-134).
    undo_redone = pyqtSignal()

    def __init__(self):
        super().__init__()
        # ClickFocus, not the QTextEdit default (WheelFocus, which carries the
        # TabFocus bit): a note is a passive desktop widget, and TabFocus made Qt
        # auto-focus the editor whenever the WM merely ACTIVATED the note window
        # (at login, or when another app closed) — a blinking caret with no user
        # intent. Click (or an explicit setFocus for a brand-new note) still edits.
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        # Populated by StickyNote after construction: Qt.Key → callable
        self._fmt_shortcuts = {}
        # Ctrl+Y: the caret's place after each change, by Qt's number of that state
        # in the undo history (_remember_edit_caret).
        self._edit_carets = {}
        # The first line's own format, by the same number (_note_first_line).
        self._first_formats = {}
        self._changed = False    # something changed since the last key / press
        self._press_pos = None   # left-press start, to tell a click from a drag
        self._sel_origin = None  # where a mouse selection began (a link is one piece, K-152)
        self._dbl_word = None    # (Qt's word, the word cut at a link) of the last double-click
        # The checklist's explicit ink, STORED in the light-note look; on a dark
        # note _InkHighlighter draws it in the dark-note ink.
        self.checkbox_text_color = DARK_INK.text
        self._ink_hl = _InkHighlighter(self.document())   # dark-note look, display only
        self.code_bg_color = QColor(0, 0, 0, 18)   # note's code-block bg; set by StickyNote
        self.code_fg_color = QColor("#e8e8e8")   # note's code-block text; set by StickyNote
        self.paper_alpha = 255   # note bg opacity (0–255); code box follows it; set by StickyNote
        self.code_revert_family = None   # note's family for un-coding; set by StickyNote
        # One-shot: toggle_code_block sets this when it makes a code block on an
        # empty doc ("click { } then type" flow), so the empty-doc cleanup keeps
        # the block. Cleared as soon as the cleanup sees it — a later delete-all
        # then falls through to a clean plain block. See note._on_text_changed.
        self._pending_empty_code = False
        self.inline_bg_color = QColor(0, 0, 0, 20)   # inline-code char bg; set by StickyNote
        self.code_inline_bg_color = QColor(255, 255, 255, 46)   # inline code inside a code block; set by StickyNote
        self._copy_btn = None       # lazily-created hover "Copy" overlay
        self._copy_flash = None     # single-shot timer that undoes the "copied" flash
        self._copy_region = None    # (first, last) block numbers under the pointer
        self._dbl_ms = 0.0               # last double-click time (for triple-click detection)
        self._dbl_pos = QPoint()
        self._drag_block = None  # block number being drag-reordered (from its box)
        self._locked_drag = False  # press inside a selection touching a checked row
        self._dragging = False
        self._drag_span = None   # (first, last) block range dragged (subtree)
        self._drag_overlay = None
        self._ghost_grab_dy = 0  # cursor offset within the grabbed row
        self.note_bg_color = "#fff59d"  # note background; set by StickyNote
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        # Scrolling would leave the copy button at a stale spot; hide it instead
        # of tracking (it reappears on the next hover over a code block).
        self.verticalScrollBar().valueChanged.connect(self._hide_copy_btn)
        # Keep the typing font glued to the caret's context so monospace never
        # "bleeds" out of a code block (or the note font into one). See
        # _sync_typing_font_to_caret.
        self.cursorPositionChanged.connect(self._sync_typing_font_to_caret)
        # …and the code ink glued to a code block's typing format (K-128).
        self.currentCharFormatChanged.connect(self._keep_code_ink)
        # The caret never stands on a checklist row's "☐ " (like a bullet
        # marker, it is not text): see _keep_caret_off_box.
        self._clamping_caret = False
        self.cursorPositionChanged.connect(self._keep_caret_off_box)
        # Promote orphaned sub-items (indented lines left with no parent above
        # them) after a deletion — e.g. deleting a parent row, checked or not.
        # Deferred so the document is settled first; guarded so its own reformat
        # (which reports removed == added) never re-triggers it.
        self._promoting = False
        self._reflowing_code = False
        self._rehanging = False      # _deferred_check_hang is writing
        self._hang_spans = []        # changed spans waiting for it (cursor pairs)
        self._prev_block_count = self.document().blockCount()
        self.document().contentsChange.connect(self._on_contents_change)
        self.document().undoCommandAdded.connect(self._on_undo_step_added)

    def _on_contents_change(self, pos, removed, added):
        self._changed = True
        # A NET text removal can orphan a sub-item (its parent went), and so can
        # a line ADDED between a parent and its sub-item — Enter at the
        # sub-item's start, a paste (review 2026-11 K-60, second tester run). A
        # manual indent reports removed == added with the line count unchanged
        # (a format reflow), so it won't trip this.
        bc = self.document().blockCount()
        if ((removed > added or bc != self._prev_block_count)
                and not self._promoting):
            QTimer.singleShot(0, self._promote_orphans_after_edit)
        # A line added or removed (block count changed) can move a code region's
        # start/end — re-assert the edge margins so a neighbour never overlaps the
        # box (e.g. Enter then Backspace on the last code line). Deferred + guarded
        # so the margin reflow (which keeps the block count) can't re-trigger it.
        if bc != self._prev_block_count and not self._reflowing_code:
            self._prev_block_count = bc
            QTimer.singleShot(0, self._deferred_code_reflow)
        # A checklist box is drawn from its row's FIRST letter, live; the row's
        # hanging indent has to follow it (review 2026-11 K-87). The changed
        # span is kept in cursors (they move with later edits); one deferred
        # pass per event-loop turn looks at those rows only.
        if not self._rehanging:
            doc = self.document()
            end = doc.characterCount() - 1
            lo = QTextCursor(doc); lo.setPosition(min(pos, end))
            lo.setKeepPositionOnInsert(True)      # text typed AT lo stays inside
            hi = QTextCursor(doc); hi.setPosition(min(pos + added, end))
            self._hang_spans.append((lo, hi))
            if len(self._hang_spans) == 1:
                QTimer.singleShot(0, self._deferred_check_hang)
        # Code boxes and inline chips are painted wider than the text, so Qt's
        # per-line edit repaint can leave their side/corner pixels stale when an
        # edit shifts or resizes them. A full viewport repaint keeps them correct.
        if not self._reflowing_code:
            self.viewport().update()
        # The Copy button's place and block numbers are the hover's: an edit
        # (a line typed above the code, Ctrl+Z) left them stale, and a click
        # copied the wrong lines (K-158). Hidden as on a scroll; the next
        # pointer move over the code brings it back.
        self._hide_copy_btn()

    def _deferred_code_reflow(self):
        if self._reflowing_code:
            return
        # Joins the edit that changed the line count (K-58: it was a Ctrl+Z of
        # its own). Not after Ctrl+Z / Ctrl+Y (redo steps waiting): that step
        # brought its margins back, and a write would cut the redo history.
        if self.document().isRedoAvailable():   # (not the count — see above)
            self.viewport().update()
            return
        self._reflowing_code = True
        try:
            self._reflow_code_spacing(join=True)
        finally:
            self._reflowing_code = False
        # A code box is painted wider than the text (out to the note edges), so
        # Qt's per-line edit repaint leaves the box's side/corner pixels stale
        # when a region splits or shifts (e.g. Ctrl+Enter mid-block). Force a full
        # viewport repaint so every box redraws in full.
        self.viewport().update()

    def _deferred_check_hang(self):
        """Re-measure the changed checklist rows' hanging indent after an edit and
        write the ones that no longer match the box as drawn — deleting, cutting
        or typing in front of a big first letter, Ctrl+Backspace, "More fonts…"
        with a size: none of them runs the margin sweep, and the box shrank or
        grew while the indent stayed (further lines far right of the text;
        review 2026-11 K-87). Joins the edit's undo step, so one Ctrl+Z takes
        back the letter and the indent together. Not after Ctrl+Z / Ctrl+Y (the
        step brought its own indent back; a write would cut the redo history) —
        same rule as _deferred_code_reflow. Writes only what differs: plain
        typing adds nothing to the history."""
        spans, self._hang_spans = self._hang_spans, []
        if not spans or self._rehanging or self.document().isRedoAvailable():
            return
        doc = self.document()
        fixes = []
        b = doc.findBlock(min(lo.position() for lo, _ in spans))
        last = doc.findBlock(max(hi.position() for _, hi in spans)).blockNumber()
        while b.isValid() and b.blockNumber() <= last:
            if self._is_check_line(b.text()) and not self._is_code_block(b):
                hang = self._box_hang(b)
                bf = b.blockFormat()
                if (abs(bf.leftMargin() - (CHECK_LEFT_MARGIN + hang)) > 1e-6
                        or abs(bf.textIndent() + hang) > 1e-6):
                    fixes.append((b.position(), hang))
            b = b.next()
        if not fixes:
            return
        self._rehanging = True
        edit = QTextCursor(doc)
        edit.joinPreviousEditBlock()
        try:
            for pos, hang in fixes:
                c = QTextCursor(doc)
                c.setPosition(pos)
                mbf = QTextBlockFormat()
                mbf.setLeftMargin(CHECK_LEFT_MARGIN + hang)
                mbf.setTextIndent(-hang)
                c.mergeBlockFormat(mbf)
        finally:
            edit.endEditBlock()
            self._rehanging = False

    def _promote_orphans_after_edit(self):
        """The deferred promotion after a deletion JOINS that deletion's undo
        step: on its own it was a second Ctrl+Z, opened at position 0 — the
        first Ctrl+Z only re-indented the child and threw the caret to the
        note's start (review 2026-11 K-24). Not after an undo/redo (redo steps
        waiting) at all: that step restored a state of the history — joining
        would rewrite an older step, a step of its own cut the redo history
        and moved a row the user didn't touch (K-60). isRedoAvailable, not
        availableRedoSteps: after undoing TYPED text the count says 0 while
        redo is there (measured)."""
        if self.document().isRedoAvailable():
            return
        self._promote_orphans(join=True)

    def _orphans(self):
        """The indented checklist lines _parent_of finds no parent for: no line of
        the unbroken run above has a smaller indent. In one pass from the top —
        asked line by line, each walked back over all its siblings, and a delete
        among 1300 sub-items took 4 s (review 2026-12 O-152)."""
        out, low = [], None                 # low: the smallest indent of the run so far
        for bn in range(self.document().blockCount()):
            ind = self._check_indent(bn)
            if ind is None or self._table_edge_above(bn):
                low = None
            if ind is None:
                continue
            if ind > 0 and (low is None or low >= ind):
                out.append(bn)
            low = ind if low is None else min(low, ind)
        return out

    def _promote_orphans(self, join: bool = False):
        """Shift orphaned checklist sub-items — indented lines with no parent line
        above them (e.g. after their parent was deleted) — left one level, together
        with their own subtrees, until every indented item has a parent. Snapshot
        per pass so sibling orphans move together (a shifted sibling never becomes
        another's parent). Preserves relative nesting; a no-op when there are no
        orphans. join: merge into the previous undo step (see
        _promote_orphans_after_edit)."""
        if self._promoting:
            return
        doc = self.document()
        self._promoting = True
        cur = QTextCursor(doc)
        if join:
            cur.joinPreviousEditBlock()
        else:
            cur.beginEditBlock()
        try:
            for _ in range(7):                       # indent is clamped to 0..6
                orphans = self._orphans()
                if not orphans:
                    break
                to_shift = set()
                for bn in orphans:
                    to_shift.add(bn)
                    to_shift.update(self._descendants(bn))
                for bn in sorted(to_shift):
                    b = doc.findBlockByNumber(bn)
                    dc = QTextCursor(doc)
                    dc.setPosition(b.position())
                    bf = dc.blockFormat()
                    if bf.indent() > 0:
                        bf.setIndent(bf.indent() - 1)
                        dc.setBlockFormat(bf)
            self._reconcile_checklist()
        finally:
            cur.endEditBlock()
            self._promoting = False

    def keyPressEvent(self, event):
        self._remember_edit_caret()
        undo = event.matches(QKeySequence.StandardKey.Undo)
        redo = event.matches(QKeySequence.StandardKey.Redo)
        # Not a letter (K-185), from a key either: automatic typing (xdotool,
        # XTest, a keymap) bypasses the input method (review 2026-12 K-193).
        if _OBJECT_CHAR in event.text():
            text = event.text().replace(_OBJECT_CHAR, "")
            if not text:
                event.accept()
                return
            event = QKeyEvent(event.type(), event.key(), event.modifiers(), text,
                              event.isAutoRepeat(), event.count())
        # A link is one piece (K-152): whatever this key does to a selection
        # that holds part of one — type, delete, cut, copy — it does to all of it.
        self._snap_selection_to_links()
        # Ctrl+A in an empty code block resets the typing format with no signal
        # (O-95): look again before a letter goes in.
        self._keep_code_ink(self.currentCharFormat())
        before = self.textCursor().position()
        if (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and self._selection_spans_lines()):
            # Two lines become two others: the line count, which starts the
            # reflow after any other such edit, can stay the same (K-199).
            QTimer.singleShot(0, self._deferred_code_reflow)
        if self._typing_first_letter(event):
            # What's typed here becomes the row's first letter — the box is
            # drawn from it, so _deferred_check_hang re-measures the indent and
            # JOINS this step. A plain typed character is no edit block of its
            # own in Qt, so the join had nothing to join: the indent became a
            # Ctrl+Z of its own and the first Ctrl+Z left the letter (K-87;
            # Delete, paste and IME input are blocks already — measured).
            step = self._undo_anchor()
            step.beginEditBlock()
            try:
                self._key_press(event)
            finally:
                step.endEditBlock()
        else:
            self._key_press(event)
        # An edit can bring a checklist row to a caret that didn't move — Delete
        # on an empty line pulls the row below up, and the caret sat left of its
        # box (user report 2026-11-23). cursorPositionChanged doesn't fire then.
        self._keep_caret_off_box()
        # Nor for code that Delete pulls to the caret (O-110). After a caret key Qt
        # resets the typing format later than that signal: the first letter then
        # came out in another font than the rest (review 2026-12 K-260).
        self._sync_typing_font_to_caret()
        if undo or redo:
            self._after_undo_redo(redo)
        # Not on a bare Shift/Ctrl/Alt press: it moves nothing, but grew a mouse
        # selection ending at a row's start over the box before the Delete of
        # Shift+Delete or a capital letter arrived (2026-11-25).
        if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier
                and event.key() not in (Qt.Key.Key_Shift, Qt.Key.Key_Control,
                                        Qt.Key.Key_Alt, Qt.Key.Key_Meta,
                                        Qt.Key.Key_AltGr)):
            self._keep_selection_end_off_box()
        # Shift+arrows: the moving end jumps over a link the way it moves.
        self._snap_selection_to_links(moved=self.textCursor().position() - before)

    def _remember_edit_caret(self):
        """Before the user can move the caret (a key, a press) it still stands
        where the last change left it: note the place for Ctrl+Y. Qt puts the
        caret after the LAST thing it redid, and most of our actions end with a
        change of a line's format (margins, list, code box) — after one of those
        it goes to the start of the NEXT line, and what was typed then landed
        there (review 2026-12 K-203). availableUndoSteps is the state's place in
        the history: the same again after Ctrl+Z and Ctrl+Y."""
        self._note_first_line()
        if self._changed:
            self._changed = False
            self._edit_carets[self.document().availableUndoSteps()] = self.textCursor().position()

    def _on_undo_step_added(self):
        """A new state in the history: note the caret's place now too. Two
        toolbar actions in a row (☑ then bullets) have no key or press between
        them, so the state between had no place, and Ctrl+Y put the caret in
        the next line — or, with an old place at that number (a change taken
        back), further still (K-208). A key or press later notes the place
        again, where the action finally left it."""
        self._edit_carets[self.document().availableUndoSteps()] = self.textCursor().position()
        self._note_first_line()

    def _note_first_line(self):
        """Qt does not record the first line's own format for Ctrl+Z (K-134), and
        a list's number is drawn in it: note it for this state of the history,
        and _after_undo_redo puts it back (review 2026-12 O-120)."""
        doc = self.document()
        self._first_formats[doc.availableUndoSteps()] = doc.begin().charFormat()

    def _menu_undo_redo(self, redo: bool):
        """Undo / Redo in the right-click menu: the same as the keys."""
        self._remember_edit_caret()
        if redo:
            self.redo()
        else:
            self.undo()
        self._after_undo_redo(redo)

    def _after_undo_redo(self, redo: bool):
        """Ctrl+Z/Ctrl+Y that leave the caret put (a format-only step: { } on an
        empty line) send no cursorPositionChanged, so nothing glued to the caret
        ran: the { } button and the colour "A" stayed lit, and the first letter
        came out monospace (K-134, review 2026-12) — on the FIRST line Qt 6.4.2
        does not record the block char format in the undo stack at all, so the
        empty line still offered the code font. Re-glue the typing font and the
        code ink, and let the note re-read its toolbar. Only here, not on every
        typing-format change: the toolbar refresh adopts the caret's family as
        the note's, which must not run mid-action (it undid a font pick).
        After Ctrl+Y the caret first goes where the action had left it (K-203)."""
        place = self._edit_carets.get(self.document().availableUndoSteps())
        if redo and self._changed and place is not None:
            c = self.textCursor()
            c.setPosition(min(place, self.document().characterCount() - 1))
            self.setTextCursor(c)
        first = self.document().begin()
        own = self._first_formats.get(self.document().availableUndoSteps())
        if own is not None and own != first.charFormat():
            self._set_own_format(first, own)      # not a step itself (O-120)
        self._changed = False       # that state's place is known already
        self._sync_typing_font_to_caret()
        self._keep_code_ink(self.currentCharFormat())
        self.undo_redone.emit()

    def _typing_first_letter(self, event) -> bool:
        """A typed character with the caret (no selection) at a checklist row's
        text start — it becomes the row's first letter."""
        if self.isReadOnly() or not (event.text() and event.text().isprintable()):
            return False
        cur = self.textCursor()
        b = cur.block()
        t = b.text()
        return (not cur.hasSelection() and self._is_check_line(t)
                and cur.position() == b.position() + self._box_len(t))

    def _key_press(self, event):
        # Ctrl+Shift+V pastes PLAIN unformatted text; plain Ctrl+V keeps the
        # source formatting (the standard QTextEdit paste). The right-click menu
        # offers both too.
        mods = event.modifiers()
        if (mods & Qt.KeyboardModifier.ControlModifier
                and mods & Qt.KeyboardModifier.ShiftModifier
                and not (mods & Qt.KeyboardModifier.AltModifier)
                and event.key() == Qt.Key.Key_V and not self.isReadOnly()):
            self.paste_as_plain_text()
            return

        # Formatting shortcuts — handled here so the selection is guaranteed
        # intact when the callback fires. A locked note is read-only but still
        # mouse-selectable, so swallow them there (else Ctrl+B bolded a locked
        # note and saved it — review 2026-11 K-1).
        if event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            cb = self._fmt_shortcuts.get(event.key())
            if cb:
                if not self.isReadOnly():
                    cb()
                return

        # Left / Home on a checklist row never put the caret on the box (the
        # caret never stands on "☐ ", see _keep_caret_off_box).
        if self._caret_keys_off_box(event):
            return

        # A locked note is read-only, but a click still places the caret and keys
        # still arrive here. Qt's own handling respects read-only (copy works,
        # nothing is edited); every branch below EDITS — Enter split a locked
        # line and the note was saved like that (review 2026-11 K-16).
        if self.isReadOnly():
            super().keyPressEvent(event)
            return

        # A checked (☑) row is locked: typing/cutting into it is swallowed and any
        # delete that reaches it removes the whole row. Before the checklist keys
        # so Backspace/Delete on a checked row never fall through to them.
        if self._handle_locked_check_keys(event):
            return

        # Checklist editing keys: indent (Tab), reorder (Alt+↑/↓), and the
        # unchecked-marker guard. Only act on checklist lines.
        if self._handle_checklist_keys(event):
            return
        if self._handle_bullet_tab(event):
            return
        if self._delete_joins_check_row(event):
            return

        # Enter over a selection: the selection goes first (as Delete would),
        # then Enter acts on the caret it leaves — one Ctrl+Z. Qt replaced the
        # selection inside the list branch picked by the selection's END line:
        # a selection from a ☐ row's end to a bullet line's start made the ☐ row
        # a bullet item too (review 2026-11 K-62).
        if (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and not (event.modifiers() & (Qt.KeyboardModifier.ShiftModifier
                                              | Qt.KeyboardModifier.ControlModifier))
                and self.textCursor().hasSelection()):
            step = self._undo_anchor()
            step.beginEditBlock()
            c = self.textCursor()
            c.removeSelectedText()
            self.setTextCursor(c)
            self._key_press(event)
            self._apply_check_margins()
            step.endEditBlock()
            return

        # A link is one piece in a ☐ item too (K-154): its Enter and Shift+Enter
        # below come BEFORE _handle_link_edit, so they step out of a link here —
        # Enter mid-link split it into two items, Shift+Enter put a line break
        # inside it, and one right after it made the break part of the link
        # (the Backspace that took the break back took the whole link).
        if (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and not self.textCursor().hasSelection()
                and self._is_check_line(self.textCursor().block().text())):
            self._step_out_of_link(self.textCursor())

        # Shift+Enter in a ☐ item: a line break INSIDE the item, as Qt does in a
        # bullet item (U+2028). It fell to the plain-line Enter below (a checklist
        # row is no Qt list) and started a new PLAIN line, so the Enter after it
        # gave no box (user decision 2026-11-29, O-6). A ☑ row swallowed it above.
        if (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
                and not event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and self._line_break_in_check_item()):
            return

        # Checklist: Enter continues the list (new item) or, on an empty item,
        # removes the box and drops back to a plain line. Handled before the
        # link/bullet logic so a checklist line never falls through to them.
        if (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)):
            if self._handle_checklist_enter():
                return

        # Keep links non-editable: Backspace/Delete remove a whole link, and
        # typing never edits inside or extends one (it lands just after it).
        if self._handle_link_edit(event):
            return

        # Backspace on an EMPTY code line: normally this merges into the line
        # above, but that misbehaves in two cases — on the first line it's a
        # no-op (nothing before it), and above an empty non-code line the code
        # background "lifts" up onto that line instead of vanishing. In both,
        # un-code this line in place instead (a keyboard undo of the { } toggle)
        # so the overlay disappears on the first press. When the line above is
        # itself a code line we DON'T intervene — merging up (removing the blank
        # row, staying code) is the wanted behaviour; likewise a non-empty line
        # above absorbs the merge and drops the code cleanly.
        if (event.key() == Qt.Key.Key_Backspace
                and not self.textCursor().hasSelection()):
            blk = self.textCursor().block()
            if (self._is_code_block(blk) and blk.text() == ""
                    and self.textCursor().positionInBlock() == 0):
                prev = blk.previous()
                if (not prev.isValid() or self._table_edge_above(blk.blockNumber())   # O-114
                        or (not self._is_code_block(prev) and prev.text() == "")):
                    self.toggle_code_block()
                    return

        # Backspace at the start of a list item takes it out of the list (Qt's own
        # rule) — done here so the marker margin (_list_marker_margin) goes with it
        # in the same undo step; Qt keeps the block format, so the text stayed
        # pushed right with no marker.
        if (event.key() == Qt.Key.Key_Backspace
                and not self.textCursor().hasSelection()):
            cur = self.textCursor()
            lst = cur.currentList()
            if lst is not None and cur.atBlockStart():
                step = self._begin_user_step()   # Ctrl+Z keeps the caret here
                lst.remove(cur.block())
                self._apply_check_margins()
                step.endEditBlock()
                return
            # Backspace at the start of an INDENTED plain line steps it out one
            # level (Qt's own rule — the 2nd Backspace after a bullet or a box
            # came off), done here so Ctrl+Z keeps the caret on this line.
            if (lst is None and cur.atBlockStart() and cur.blockFormat().indent() > 0
                    and not self._is_code_block(cur.block())):
                step = self._begin_user_step()
                bf = cur.blockFormat()
                bf.setIndent(bf.indent() - 1)
                cur.setBlockFormat(bf)
                self._apply_check_margins()
                step.endEditBlock()
                return

        # Select all + Delete / Backspace / Cut empties the note COMPLETELY. Qt
        # keeps the first block's format, so the first item's bullet survived —
        # and an empty bullet counts as content (K-11), so the empty-note reset
        # never ran (user report 2026-11-23). Take the list off in the same edit
        # block; the note's reset then runs and joins it (one Ctrl+Z).
        sel = self.textCursor()
        if (sel.hasSelection() and sel.selectionStart() == 0
                and sel.selectionEnd() >= self.document().characterCount() - 1
                and (event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete)
                     or event.matches(QKeySequence.StandardKey.Cut))):
            sel.beginEditBlock()
            super().keyPressEvent(event)
            c = self.textCursor()
            lst = c.currentList()
            if lst is not None and self.document().isEmpty():
                lst.remove(c.block())
                bf = c.blockFormat()
                bf.setIndent(0)
                c.setBlockFormat(bf)
            self._apply_check_margins()
            sel.endEditBlock()
            return

        # Deleting / cutting a selection that spans lines can take a list's biggest
        # item with it — the run's shared marker room (K-15) has to shrink in the
        # SAME undo step, or the rest of the list stayed pushed right.
        sel = self.textCursor()
        if (sel.hasSelection()
                and (event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete)
                     or event.matches(QKeySequence.StandardKey.Cut))
                and self.document().findBlock(sel.selectionStart())
                    != self.document().findBlock(sel.selectionEnd())):
            sel.beginEditBlock()
            super().keyPressEvent(event)
            self._apply_check_margins()
            sel.endEditBlock()
            return

        # Ctrl+Enter exits a code block: drop a fresh PLAIN line AFTER THE WHOLE
        # block (not the current line) and move there. Exiting from a middle line
        # used to split the block in two with a cramped plain line wedged between —
        # confusing; "leave the code block" is the clearer intent.
        if (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and (event.modifiers() & Qt.KeyboardModifier.ControlModifier)):
            cursor = self.textCursor()
            if self._is_code_block(cursor.block()):
                cf = QTextCharFormat(); cf.setFontFamilies([self._note_family()])
                _, last = self.code_region_at(cursor.block())
                cursor.setPosition(self.document().findBlockByNumber(last).position())
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
                cursor.insertBlock(QTextBlockFormat(), cf)   # plain block, note font
                self.setTextCursor(cursor)
                self._reflow_code_spacing()   # code region now ends here → reserve bottom space
                self.viewport().update()
                return

        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            cursor = self.textCursor()
            if self._is_code_block(cursor.block()):
                # Continue the code block: copy its background + monospace so the
                # new line stays code (blank code lines are allowed). Drop any
                # inline-code marker so the new line isn't an inline chip.
                fmt = QTextBlockFormat(cursor.blockFormat())
                cf = QTextCharFormat(cursor.charFormat())
                cf.setBackground(QBrush()); cf.setFontFamilies([CODE_FONT_FAMILY])
                cursor.beginEditBlock()       # with the reflow: one Ctrl+Z (K-22)
                cursor.insertBlock(fmt, cf)
                self._reflow_code_spacing()   # new interior line → drop stray edge margins
                cursor.endEditBlock()
                self.setTextCursor(cursor)
                return
            lst = cursor.currentList()
            if lst and cursor.block().text() == "":
                # Empty bullet + Enter → exit list cleanly (no fake event)
                step = self._begin_user_step()   # Ctrl+Z keeps the caret here
                lst.remove(cursor.block())
                block_fmt = cursor.blockFormat()
                block_fmt.setIndent(0)
                cursor.setBlockFormat(block_fmt)
                self._apply_check_margins()       # plain line: drop the marker margin
                step.endEditBlock()
                self.setTextCursor(cursor)
                self.list_exited.emit()   # caret didn't move → refresh toolbar
                return
            if not lst:
                # Not in a list — insert clean block directly so residual list
                # state can never convert a plain Enter into a bullet. Drop any
                # inline-code marker (and its monospace) so the new line is plain.
                block_fmt = QTextBlockFormat()
                block_fmt.setIndent(0)
                cf = self._without_inline_code(cursor.charFormat())
                cursor.insertBlock(block_fmt, cf)
                self.setTextCursor(cursor)
                return
            # New list item: Qt gives it the caret's format, so its marker may be
            # bigger than the copied margin allows — refit in the same undo step.
            cursor.beginEditBlock()
            super().keyPressEvent(event)
            # …inline code included: the new item starts plain, as on a plain
            # line (K-26) — its typing AND its block format, which the marker
            # is drawn from (a Monospace disc sat further left, K-32).
            typing = self.currentCharFormat()
            if self._is_inline_code(typing):
                plain = self._without_inline_code(typing)
                self.textCursor().setBlockCharFormat(plain)
                self.setCurrentCharFormat(plain)
            self._apply_check_margins()
            cursor.endEditBlock()
            return

        if self._word_delete_at_table_edge(event) or self._word_delete_at_link(event):
            return

        # Qt's own deletes — and typing over a selection — are NOT edit blocks,
        # and joinPreviousEditBlock joins only a block: the passes that follow
        # them (the empty-note reset K-11, the code reflow, the orphan promotion)
        # were a Ctrl+Z of their own — "A", Backspace, Ctrl+Z left the note
        # empty; Backspace on a code line took two (review 2026-11 K-58, K-59,
        # measured). In a block they join. Qt doesn't merge consecutive deletes
        # anyway (measured), so no undo step gets coarser.
        typing_over = self.textCursor().hasSelection() and self._inserts_text(event)
        if event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete) or typing_over:
            spans = self._selection_spans_lines()
            step = self._undo_anchor()
            step.beginEditBlock()
            if typing_over:
                self._replace_selection_for_typing()   # never a link's format (K-152)
            super().keyPressEvent(event)
            if spans:   # a list's biggest item may be gone: refit its room (K-147)
                self._apply_check_margins()
            step.endEditBlock()
            return
        super().keyPressEvent(event)

    # ── Links are atomic / non-editable ─────────────────────────────────────────
    def _href_right(self, pos: int) -> str:
        """href of the character occupying [pos, pos+1) (i.e. to the right of the
        cursor position), or '' if that character isn't part of a link.

        The mark between two lines or cells never is: asked for its format, Qt
        answers with the next line's FIRST LETTER — a line starting with a link
        read as if the caret before it stood inside the link (review 2026-12
        K-226)."""
        doc = self.document()
        if (pos < 0 or pos >= doc.characterCount() - 1
                or doc.characterAt(pos) in ("\u2029", "\ufdd0", "\ufdd1")):
            return ""
        c = QTextCursor(doc)
        c.setPosition(pos)
        c.movePosition(QTextCursor.MoveOperation.NextCharacter,
                       QTextCursor.MoveMode.KeepAnchor)
        f = c.charFormat()
        if f.isAnchor():
            href = f.anchorHref()
            # Treat the checkbox box as a plain char for editing purposes — it is
            # not a link to step out of or delete as a run.
            return "" if href == CHECK_HREF else href
        return ""

    @staticmethod
    def _line_end(block) -> int:
        """The position after the line's last character, as QT counts: an emoji
        is two positions there but one character in len(block.text()) — a line
        with one ended too early (review 2026-12 K-202)."""
        return block.position() + block.length() - 1

    def _link_run(self, pos: int):
        """If the character to the right of pos is a link, return (start, end) of
        the whole contiguous run sharing that href; otherwise None.

        CLAMPED TO THE BLOCK: a link never spans paragraphs, and walking raw
        document positions stepped onto the neighbouring paragraph separator
        (whose char format still carries the href). Deleting such a run removed
        the separator, merging the line into the one above — which destroyed the
        list item and made its bullet disappear. Only a link on the very first
        block was safe, since position 0 can't step back."""
        href = self._href_right(pos)
        if not href:
            return None
        block = self.document().findBlock(pos)
        b_start = block.position()
        b_end = self._line_end(block)            # excludes the paragraph separator
        start = pos
        while start > b_start and self._href_right(start - 1) == href:
            start -= 1
        end = min(pos + 1, b_end)
        while end < b_end and self._href_right(end) == href:
            end += 1
        return (start, end)

    def _link_run_around(self, pos: int):
        """(start, end) of the link `pos` lies strictly INSIDE (a link char on
        both sides, the same link), else None — a link's edge is not inside."""
        left = self._href_right(pos - 1)
        if left and left == self._href_right(pos):
            return self._link_run(pos)
        return None

    def _snap_selection_to_links(self, moved=0, origin=None):
        """A link is ONE piece (K-152, user decision 2026-12-09): a selection
        never holds part of one, so nothing done to a selection — typing, the
        input method, Delete, Ctrl+X/C, paste, a format — can split a link or
        put text inside it. An end that lies inside a link goes to its edge:

        - the anchor outward (away from the caret): the link is in;
        - the caret the way it `moved` (keyboard: Shift+Left from a link's end
          leaves the link out again, instead of snapping back onto its end),
          or outward when it didn't move (a selection set in code);
        - a mouse drag (`origin` = where the press began) spreads both ends
          outward from the press, so the selection doesn't flicker while the
          pointer moves inside the link.

        Checklist boxes are not links here (_href_right)."""
        cur = self.textCursor()
        if not cur.hasSelection():
            return
        a, p = cur.anchor(), cur.position()
        if origin is not None:
            lo, hi = min(origin, p), max(origin, p)
            run = self._link_run_around(lo)
            if run:
                lo = run[0]
            run = self._link_run_around(hi)
            if run:
                hi = run[1]
            na, np_ = (lo, hi) if origin <= p else (hi, lo)
            if origin == p:
                na = np_ = p
        else:
            na, np_ = a, p
            run = self._link_run_around(a)
            if run:
                na = run[0] if p > a else run[1]
            run = self._link_run_around(p)
            if run:
                forward = moved > 0 or (moved == 0 and p > na)
                np_ = run[1] if forward else run[0]
        if (na, np_) == (a, p):
            return
        c = QTextCursor(cur)
        c.setPosition(na)
        if np_ != na:
            c.setPosition(np_, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(c)

    def selected_ranges(self, cur=None):
        """[(start, end, closed)] — the pieces of text a selection really covers.
        A table's column is a RECTANGLE: only its cells, while selectionStart..
        selectionEnd runs through the cells beside it. And no piece holds the
        mark between two cells: a selection of that one "character" is BOTH
        cells to Qt, so a format written on it went over them whole — links and
        bold gone (review 2026-12 K-221). `closed`: the line break or mark after
        `end` is selected too. Without a table: the selection as it is."""
        cur = cur or self.textCursor()
        doc = self.document()
        parts = [(cur.selectionStart(), cur.selectionEnd(), False)]
        if cur.hasComplexSelection():
            t = cur.currentTable()
            row, rows, col, cols = cur.selectedTableCells()
            parts = []
            for r in range(row, row + rows):
                for c in range(col, col + cols):
                    cell = t.cellAt(r, c)
                    # A merged cell counts where it begins, as in Qt's own actions.
                    if (cell.row(), cell.column()) == (r, c):
                        parts.append((cell.firstCursorPosition().position(),
                                      cell.lastCursorPosition().position(), True))
            if not parts:            # only the inside of a merged cell
                p = cur.position()
                parts = [(p, p, False)]
        out = []
        for start, end, closed in parts:
            b = doc.findBlock(start).next()
            while b.isValid() and b.position() <= end:
                if self._table_edge_above(b.blockNumber()):
                    out.append((start, b.position() - 1, True))
                    start = b.position()
                b = b.next()
            out.append((start, end, closed))
        return out

    def _first_item_selected(self, cur) -> bool:
        """True if the note's first line is a list item whose number is selected
        too: the selection runs past the line or is the whole note. No line break
        stands in front of it, so Qt never counts it in (review 2026-12 O-120);
        Ctrl+Z needs help there as well (_note_first_line)."""
        first = self.document().begin()
        end = first.length() - (first == self.document().lastBlock())
        return (cur.hasSelection() and cur.selectionStart() == 0
                and first.textList() is not None and cur.selectionEnd() >= end)

    def merge_format(self, cur, fmt):
        """cur.mergeCharFormat that reaches the first line's list number as it
        does the others: B, I, S and the font left "1." as it was (O-121)."""
        if not self._first_item_selected(cur):
            cur.mergeCharFormat(fmt)
            return
        cur.beginEditBlock()
        cur.mergeCharFormat(fmt)
        first = self.document().begin()
        own = first.charFormat()
        own.merge(fmt)
        self._set_own_format(first, own)
        cur.endEditBlock()

    def _own_format_lines(self, cur, ranges):
        """The lines whose OWN format — a list's number is drawn in it, an empty
        line typed in it — is in the selection `ranges` (selected_ranges): those
        it runs into, not the one it starts in, unless that is a cell's or the
        first below a table (review 2026-12 K-256). Not a line that starts with a
        link or a checklist box (_link_or_box), and the note's first line only
        if _first_item_selected."""
        doc, out = self.document(), []
        first, first_too = doc.begin(), self._first_item_selected(cur)
        for start, end, _ in ranges:
            b = doc.findBlock(start)
            whole = b.position() == start and (cur.hasComplexSelection() or start > cur.selectionStart())
            while b.isValid() and b.position() <= end:
                if ((b != first or first_too)
                        and not (b.length() > 1 and self._link_or_box(b.position()))
                        and (b.position() > start or whole and start < end
                             or b.length() == 1 or b == first)):
                    out.append(b)
                b = b.next()
        return out

    def _set_own_format(self, b, fmt):
        """Write a line's own format. On the note's first line Qt drops the
        layout and, when nothing else changes there, never makes a new one: the
        line went blank (O-120, measured in plain Qt 6.4.2). Ask for one."""
        QTextCursor(b).setBlockCharFormat(fmt)
        if b == self.document().begin():
            self.document().markContentsDirty(0, b.length())

    def first_selected(self, cursor) -> int:
        """Position of the first selected character of a row's TEXT — the one that
        says what a selection looks like: to the toolbar, to <> and to what is
        typed over it. A checklist box is not the text — it is never struck or
        underlined (O-100) — nor is a line break or a cell's mark: Qt answers for
        them with the NEXT character, another box or the cell beside, which is
        not even selected (review 2026-12 K-244, K-246, K-247). Only those
        selected → the start of the selection, past its box."""
        doc = self.document()
        s = cursor.selectionStart()
        block = doc.findBlock(s)
        text = self._text_start(block)
        if s < text < cursor.selectionEnd():
            s = text
        if s < self._line_end(block):
            return s
        for start, end, _ in self.selected_ranges(cursor):
            block = doc.findBlock(start)
            while block.isValid() and block.position() < end:
                pos = max(start, self._text_start(block))
                if pos < min(end, self._line_end(block)):
                    return pos
                block = block.next()
        return s

    def _link_or_box(self, pos: int) -> bool:
        """True if the char right of pos is a link OR a checklist box — the chars
        the colour/underline actions must skip. _href_right alone reports the box
        as a plain char (right for EDITING), which let a selection's colour and
        underline land on the boxes; the box is a neutral ink glyph (_box_format).
        The mark in front of a line that starts with either counts too: it holds
        that line's own format, and so the colour of its list marker."""
        if pos < 0 or pos >= self.document().characterCount() - 1:
            return False
        c = QTextCursor(self.document())
        c.setPosition(pos)
        c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
        f = c.charFormat()
        return f.isAnchor() and bool(f.anchorHref())

    def merge_format_preserving_links(self, fmt):
        """Merge `fmt` across the selection but SKIP characters inside a link, so
        a link keeps the two cues that say "this is a link" — its colour and its
        underline — and skip checklist boxes, which stay neutral ink glyphs.
        Used for the colour/underline actions only; bold, italic and
        size stay free to apply everywhere. With no selection this is just the
        normal typing-format merge."""
        cur = self.textCursor()
        if not cur.hasSelection():
            self.mergeCurrentCharFormat(fmt)
            return
        doc = self.document()
        ranges = self.selected_ranges(cur)
        edit = self._undo_anchor()
        edit.beginEditBlock()
        for pos, end, _ in ranges:
            while pos < end:
                is_link = self._link_or_box(pos)
                run_end = pos + 1
                while run_end < end and self._link_or_box(run_end) == is_link:
                    run_end += 1
                if not is_link:
                    seg = QTextCursor(doc)
                    seg.setPosition(pos)
                    seg.setPosition(run_end, QTextCursor.MoveMode.KeepAnchor)
                    seg.mergeCharFormat(fmt)
                pos = run_end
        for b in self._own_format_lines(cur, ranges):
            own = b.charFormat()
            own.merge(fmt)
            self._set_own_format(b, own)
        edit.endEditBlock()

    def unstrike_boxes(self):
        """Take a strike off the boxes (and their spaces) of the selected checklist
        rows: S strikes the text, as underline and colour skip the box (O-100,
        review 2026-12). Writes only what is struck."""
        fmt = QTextCharFormat()
        fmt.setFontStrikeOut(False)
        for block in self._selected_blocks():
            for pos in range(block.position(), self._text_start(block)):
                c = QTextCursor(self.document())
                c.setPosition(pos)
                c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
                if c.charFormat().fontStrikeOut():
                    c.mergeCharFormat(fmt)

    def clear_foreground_preserving_links(self):
        """Take the user's text colour OFF the selection (or the typing format), so
        the text follows the note's ink again — like text that was never
        coloured. Links and checklist boxes are skipped (as in
        merge_format_preserving_links). Inside a code block "no colour" would be
        the dark note ink on the dark box, so there the code text colour is put
        back instead. merge can't clear a property, so each char is rebuilt from
        its own format (as _strip_code_fg does)."""
        def plain(fmt, block):
            nf = QTextCharFormat(fmt)
            if self._is_code_block(block):
                nf.setForeground(self.code_fg_color)
            else:
                nf.clearForeground()
            return nf

        cur = self.textCursor()
        if not cur.hasSelection():
            self.setCurrentCharFormat(plain(self.currentCharFormat(), cur.block()))
            return
        doc = self.document()
        ranges = self.selected_ranges(cur)
        edit = self._undo_anchor()
        edit.beginEditBlock()
        for i in (i for start, end, _ in ranges for i in range(start, end)):
            if self._link_or_box(i):
                continue
            c = QTextCursor(doc)
            c.setPosition(i)
            c.setPosition(i + 1, QTextCursor.MoveMode.KeepAnchor)
            if c.selectedText() == " ":
                continue   # block separator — the next line's own format, below
            c.setCharFormat(plain(c.charFormat(), c.block()))
        for b in self._own_format_lines(cur, ranges):      # numbers, empty lines (K-257)
            self._set_own_format(b, plain(b.charFormat(), b))
        edit.endEditBlock()

    def _unlinked(self, fmt):
        """`fmt` as plain text typed next to a link: not a link, no underline,
        and no link colour — or text typed after a link (and the next line after
        Enter) comes out in link blue/violet/amber. CLEAR rather than set: the
        text then falls back to the note's default ink, which follows
        auto-contrast. Only a LINK colour, though: a colour the user just picked
        here sits in this same format and must survive."""
        fmt = QTextCharFormat(fmt)
        fmt.setAnchor(False)
        fmt.setAnchorHref("")
        fmt.setFontUnderline(False)
        if fmt.foreground().color().name().lower() in self._LINK_COLOR_SET:
            fmt.clearForeground()
        return fmt

    def unlink_typing_format(self):
        """At a link with no selection the next letter comes out as plain text
        (typing steps out of the link, _handle_link_edit). Make the typing
        format say so first, so an Underline toggle applies to THAT text instead
        of being undone at the link's edge (K-135)."""
        cur = self.textCursor()
        if not cur.hasSelection() and cur.charFormat().isAnchor():
            cur.setCharFormat(self._unlinked(cur.charFormat()))
            self.setTextCursor(cur)

    def _delete_run(self, run):
        start, end = run
        c = self.textCursor()
        c.setPosition(start)
        c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        c.removeSelectedText()
        self.setTextCursor(c)

    def _handle_link_edit(self, event) -> bool:
        """Returns True if the event was fully handled (caller should stop)."""
        cursor = self.textCursor()
        if cursor.hasSelection():
            return False   # a selected link is replaced/deleted wholesale — fine
        key = event.key()
        pos = cursor.position()

        if key == Qt.Key.Key_Backspace:
            run = self._link_run(pos - 1)       # link just to the left
            if run:
                self._delete_run(run)
                return True
            return False
        if key == Qt.Key.Key_Delete:
            run = self._link_run(pos)           # link just to the right
            if run:
                self._delete_run(run)
                return True
            return False

        # Inserting keys (a printable char, or Enter): must not land inside a
        # link or extend it.
        inserts = (key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                   or (event.text() != "" and event.text().isprintable()
                       and key not in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab)))
        if inserts:
            self._step_out_of_link(cursor)
        return False   # let the default handler do the actual insertion

    def _step_out_of_link(self, cursor):
        """Before text is inserted at the caret (no selection): never into or
        onto a link — strictly inside one, move to its end; at its edge, type
        with the link's format turned off. For keys (_handle_link_edit) and the
        input method (inputMethodEvent — K-145) alike."""
        pos = cursor.position()
        left = self._href_right(pos - 1)
        right = self._href_right(pos)
        moved = False
        if left and left == right:          # strictly inside → step out to the end
            run = self._link_run(pos)
            if run:
                # A typing format picked here (Underline — K-135) is no
                # longer a link format; moving would drop it, so carry it.
                chosen = cursor.charFormat()
                cursor.setPosition(run[1])
                if not chosen.isAnchor():
                    cursor.setCharFormat(chosen)
                moved = True
        fmt = cursor.charFormat()
        if fmt.isAnchor():                  # never extend a link at its edge
            cursor.setCharFormat(self._unlinked(fmt))
            moved = True
        if moved:
            self.setTextCursor(cursor)

    # ── Paste / links ──────────────────────────────────────────────────────────
    def canInsertFromMimeData(self, source):
        if source.hasUrls():
            return True
        return super().canInsertFromMimeData(source)

    @staticmethod
    def _take_in_merged_cells(cur) -> bool:
        """Cells selected in a table that cut through a merged one: widen `cur`
        until every merged cell is in it whole, as spreadsheets do. Qt copies a
        table with a cell missing — and its Markdown writer then never ends, the
        app hung (review 2026-12 K-224); Ctrl+X took that cell's text, and the
        copy didn't have it. False: nothing was cut through."""
        if not cur.hasComplexSelection():
            return False
        t = cur.currentTable()
        row, rows, col, cols = cur.selectedTableCells()
        was = box = (row, col, row + rows, col + cols)
        while True:
            top, left, bottom, right = box
            cells = [t.cellAt(r, c) for r in range(top, bottom) for c in range(left, right)]
            box = (min(c.row() for c in cells), min(c.column() for c in cells),
                   max(c.row() + c.rowSpan() for c in cells),
                   max(c.column() + c.columnSpan() for c in cells))
            if box == (top, left, bottom, right):
                break
        if box == was:
            return False
        cur.setPosition(t.cellAt(box[0], box[1]).firstCursorPosition().position())
        cur.setPosition(t.cellAt(box[2] - 1, box[3] - 1).lastCursorPosition().position(),
                        QTextCursor.MoveMode.KeepAnchor)
        return True

    def createMimeDataFromSelection(self):
        md, cur = self._selection_mime(), self.textCursor()
        self._take_in_merged_cells(cur)
        b, last = self.document().findBlock(cur.selectionStart()), cur.selectionEnd()
        from_code = self._is_code_block(b)
        while b.isValid() and b.position() <= last:
            if self._is_code_block(b):
                return self._code_for_others(md, from_code)
            b = b.next()
        return md

    @staticmethod
    def _code_for_others(md, from_code: bool):
        """The note paints the box behind code itself; its background in the
        document is a transparent marker, so code pasted in another program was
        light letters on white paper (review 2026-12 K-252). The HTML gets the
        box's colour — on the letters too: a program that takes a part of a line
        as text drops the line's. The same one as in an ODT. The HTML as it was
        goes along for a paste in a note (_own_copy). `from_code`: the copy
        starts in code — Qt leaves that line's own format, the marker, out."""
        box = f"background-color:{note_ink(QColor('#ffffff')).code_bg.name()};"

        def fill(line):
            if not ("background-color:transparent;" in line[1]
                    or from_code and "<!--StartFragment-->" in line[0]):
                return line[0]
            tags = re.sub(r"<[^>]*>", lambda tag: tag[0].replace("background-color:transparent;", box), line[0])
            return re.sub(r'<span style="(?![^"]*background-color:)', rf"\g<0>{box}", tags)

        own, out = md.html(), QMimeData()
        for fmt in md.formats():             # in the same order: Qt's paste looks at it
            if fmt == "text/html":
                out.setHtml(_HTML_LINE_RE.sub(fill, own))
            elif fmt == "text/plain":
                out.setText(md.text())
            else:
                out.setData(fmt, md.data(fmt))
        out.setData(_OWN_HTML_MIME, own.encode("utf-16-le", "surrogatepass"))
        return out

    @staticmethod
    def _own_copy(source):
        """What was copied in a note, before _code_for_others."""
        if not source.hasFormat(_OWN_HTML_MIME):
            return source
        out = QMimeData()
        for fmt in source.formats():
            if fmt == "text/html":
                out.setHtml(bytes(source.data(_OWN_HTML_MIME)).decode("utf-16-le", "replace"))
            elif fmt == "text/plain":
                out.setText(source.text())
            elif fmt != _OWN_HTML_MIME:
                out.setData(fmt, source.data(fmt))
        return out

    def _selection_mime(self):
        """Copied code keeps its FIRST line's box (review 2026-11 K-30, GNOME
        2026-11-24). Qt's copy leaves the first block's format out unless the
        selection starts at the document's start — copying only the code lines
        of a note with text above them pasted the first one without its box
        (in the code's light colour). The HTML is rebuilt from a document whose
        first block has the box again; plain text and ODF stay Qt's."""
        cur = self.textCursor()
        if self._take_in_merged_cells(cur):
            part = cur.selection()
            md = QMimeData()
            md.setText(part.toPlainText())
            md.setHtml(part.toHtml())
            md.setData("text/markdown", part.toMarkdown().encode("utf-8", "replace"))   # half an emoji (K-253)
        else:
            md = super().createMimeDataFromSelection()
        doc = self.document()
        first = doc.findBlock(cur.selectionStart())
        if (cur.hasSelection() and first.textList() is not None
                and not self._is_code_block(first)):
            return self._list_selection_mime(cur, md)
        if not (cur.hasSelection() and self._is_code_block(first)
                and doc.findBlock(cur.selectionEnd()) != first):
            # One code line copies as text (K-30's word rule); the rest is Qt's
            # own copy — unless it would lose a list next to a table (O-106), the
            # table itself (K-248), or the look or level of an item further down
            # (review 2026-12 K-238).
            lines = range(first.blockNumber(), doc.findBlock(cur.selectionEnd()).blockNumber() + 1)
            wrong = self._skipped_empty_items(doc) + self._items_above_list_tables(doc) + sum(
                self._interrupted_lists(doc), []) + [
                number for number, _ in self._item_formats_to_save(doc)] if cur.hasSelection() else []
            if not any(n in lines for n in wrong):
                return md
        tmp = QTextDocument()
        tmp.setDefaultFont(doc.defaultFont())
        QTextCursor(tmp).insertFragment(cur.selection())
        QTextCursor(tmp.begin()).setBlockFormat(first.blockFormat())
        self._make_own_lists(tmp, self._interrupted_lists(tmp))   # as when saved (K-205)
        self._drop_skipped_items(tmp, self._skipped_empty_items(tmp))   # (K-210)
        for number, fmt in self._item_formats_to_save(tmp):       # (K-201)
            QTextCursor(tmp.findBlockByNumber(number)).setBlockCharFormat(fmt)
        whole = QTextCursor(tmp)
        whole.select(QTextCursor.SelectionType.Document)
        out = QMimeData()
        for fmt in md.formats():          # QTextEditMimeData fills these lazily
            if fmt != "text/html":
                out.setData(fmt, md.data(fmt))
        out.setHtml(self._html_with_whole_tables(tmp, lambda: whole.selection().toHtml()))
        return out

    def _list_selection_mime(self, cur, md):
        """A selection starting in a bulleted / numbered item (K-140, user
        decision 2026-12-08). Qt copies ANY part of an item as the whole item,
        after an empty block: plain text "\\ndva", and a paste on an empty line
        left it empty with the item on a new line below.
          * Inside ONE item: only the text, with its formatting — like a ☐ row.
          * Over several lines: the items come along; the plain text loses the
            leading new line, and a marker tells the paste to drop the empty
            line (the HTML keeps an empty block first: it carries the 1st
            item's list)."""
        doc = self.document()
        s, e = cur.selectionStart(), cur.selectionEnd()
        if doc.findBlock(e) == doc.findBlock(s):
            tmp = QTextDocument()
            tmp.setDefaultFont(doc.defaultFont())
            t = QTextCursor(tmp)
            it = doc.findBlock(s).begin()
            while not it.atEnd():                # reads only — writes go to tmp
                f = it.fragment()
                a, b = max(s, f.position()), min(e, f.position() + f.length())
                if a < b:
                    k = QTextCursor(doc)
                    k.setPosition(a)
                    k.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
                    t.insertText(k.selectedText(), f.charFormat())
                it += 1
            whole = QTextCursor(tmp)
            whole.select(QTextCursor.SelectionType.Document)
            out = QMimeData()
            out.setHtml(whole.selection().toHtml())
            out.setText(tmp.toPlainText())
            return out
        # The HTML is rebuilt from a document of its own (K-142): from the
        # note's very start Qt adds no empty block and puts its "copied part
        # starts here" marker INSIDE the first item — the paste dropped
        # everything before it, the list too, and every bullet vanished. The
        # whole document's HTML has no marker; the empty block is added here.
        tmp = QTextDocument()
        tmp.setDefaultFont(doc.defaultFont())
        QTextCursor(tmp).insertFragment(cur.selection())
        if tmp.begin().textList() is not None:
            QTextCursor(tmp).insertBlock(tmp.begin().blockFormat(), tmp.begin().charFormat())
            lead = tmp.begin()
            lead.textList().remove(lead)
            QTextCursor(lead).setBlockFormat(QTextBlockFormat())
        # Order matters: Qt's paste takes text/markdown when it is the FIRST
        # format — then this HTML was ignored (and Markdown drops a last empty
        # line). Plain text and HTML go first, as in Qt's own copy.
        out = QMimeData()
        text = md.text()
        out.setText(text[1:] if text.startswith("\n") else text)
        self._make_own_lists(tmp, self._interrupted_lists(tmp))   # as when saved (K-205)
        self._drop_skipped_items(tmp, self._skipped_empty_items(tmp))   # (K-210, O-106)
        for number, fmt in self._item_formats_to_save(tmp):       # (K-201)
            QTextCursor(tmp.findBlockByNumber(number)).setBlockCharFormat(fmt)
        out.setHtml(self._html_with_whole_tables(tmp, tmp.toHtml))
        for fmt in md.formats():          # QTextEditMimeData fills these lazily
            if fmt not in ("text/plain", "text/html"):
                out.setData(fmt, md.data(fmt))
        out.setData(_LIST_LEAD_MIME, b"1")
        return out

    def _insert_code_text(self, cursor, text):
        """Paste plain text into a code block keeping EVERY resulting line code.
        Each new line gets the SAME block contract toggle_code_block makes: the
        TRANSPARENT marker background (so paintEvent draws the rounded box — an
        opaque background makes Qt fill a square edge-to-edge rectangle over it),
        the L/R text-inset margins, and the light code foreground. The normal
        paste path resets the char format and gives newline-split blocks a default
        block format, which drops the pasted lines out of the code block."""
        cf = QTextCharFormat()
        cf.setFontFamilies([CODE_FONT_FAMILY])
        cf.setForeground(self.code_fg_color)
        bf = QTextBlockFormat()
        bf.setBackground(_CODE_MARK_BG)          # transparent marker; box drawn in paintEvent
        bf.setLeftMargin(CODE_BLOCK_MARGIN)      # inset text off the box edges
        bf.setRightMargin(CODE_BLOCK_MARGIN)
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        # A checklist box at a line's start would make that line a checklist row
        # INSIDE the code (K-33): it becomes Markdown's "[ ]" / "[x]", so the
        # item and its state stay readable as text (review 2026-11 K-39).
        lines = ["[ ]" + ln[1:] if ln[:1] == CHECK_EMPTY else
                 "[x]" + ln[1:] if ln[:1] == CHECK_DONE else ln for ln in lines]
        cursor.beginEditBlock()
        for i, line in enumerate(lines):
            if i:
                cursor.insertBlock(bf, cf)   # each further line is its own code block
            cursor.insertText(line, cf)
        cursor.endEditBlock()
        self._reflow_code_spacing()          # region grew → fix top/bottom edge spacing
        self.viewport().update()             # repaint the box in full

    def loadResource(self, kind, url):
        """Qt asks here before it reads a file the note's HTML points to
        (K-180): it reads none — a note has no pictures."""
        return NOTHING_THERE

    def drop_pictures(self, start: int = 0, end: int = None):
        """Take every picture out, after a paste (the pasted lines) and on load:
        a note has none (user decision 2026-12-18), but any HTML can bring one.
        Not drawing it is not enough — an export and a copy work on documents of
        their own, where Qt reads its file (review 2026-12 K-180).

        A picture is one U+FFFC character. One that is no picture goes too — the
        stand-in for a picture in plain text: Qt's toHtml() leaves out the WHOLE
        run of text around it, so it was gone after a restart (K-185).
        A picture of an emoji becomes that emoji (K-198).
        A picture can also be a background. Only a table cell's is saved with the
        note (measured); its format is the one of the cell's first line."""
        back = QTextFormat.Property.BackgroundImageUrl
        spans, lines, block = [], [], self.document().findBlock(start)
        while block.isValid() and (end is None or block.position() <= end):
            text = block.text()
            if _OBJECT_CHAR in text:
                pos = block.position()
                for ch in text:
                    if ch == _OBJECT_CHAR:
                        spans.append(pos)
                    pos += 2 if ord(ch) > 0xFFFF else 1     # Qt counts UTF-16
            if block.charFormat().hasProperty(back):
                lines.append(block.position())
            block = block.next()
        c = QTextCursor(self.document())
        for pos in lines:                      # collected first (K-136)
            c.setPosition(pos)
            f = c.blockCharFormat()
            f.clearProperty(back)
            c.setBlockCharFormat(f)
        for pos in reversed(spans):
            c.setPosition(pos)
            c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
            f = c.charFormat()
            emoji = _picture_emoji(f)
            if emoji:
                for prop in (QTextFormat.Property.ObjectType, QTextFormat.Property.ImageName,
                             QTextFormat.Property.ImageTitle, QTextFormat.Property.ImageAltText,
                             QTextFormat.Property.ImageWidth, QTextFormat.Property.ImageHeight):
                    f.clearProperty(prop)
                c.insertText(emoji, f)          # in the picture's place
            else:
                c.removeSelectedText()

    def join_split_links(self, start: int = 0, end: int = None):
        """Make a link with an id one link again, after a paste (the pasted text)
        and on load. Qt's HTML reader puts an id (every link in a Wikipedia text
        has one) on the first letter alone and takes the "is a link" mark off
        the rest, which keeps only the address: it stayed in Qt's blue, and
        toHtml() saves an address only with the mark — after a restart the link
        was its first letter (review 2026-12 K-197).

        The ids go: nothing in a note jumps to one. A note saved by an older
        build gets its link back too: the rest of it is the text right after
        that first letter, underlined and in Qt's #0000ff."""
        names = QTextFormat.Property.AnchorName
        doc = self.document()
        spans, block = [], doc.findBlock(start)
        while block.isValid() and (end is None or block.position() < end):
            lost = ""                       # the address the next piece has lost
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                it += 1
                f = frag.charFormat()
                href = f.anchorHref()
                if f.hasProperty(names):
                    lost = href
                elif href or not (lost and f.fontUnderline()
                                  and f.foreground().color().name() == "#0000ff"):
                    lost = ""
                href = href or lost
                if f.hasProperty(names) or f.isAnchor() != bool(href):
                    f.clearProperty(names)
                    f.setAnchor(bool(href))
                    f.setAnchorHref(href)
                    spans.append((frag.position(), frag.position() + frag.length(), f))
            block = block.next()
        c = QTextCursor(doc)
        for a, z, f in spans:               # collected first (K-136)
            c.setPosition(a)
            c.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
            c.setCharFormat(f)

    @staticmethod
    def _pasted_bare(source):
        """Pasted HTML that is not really text: "" for nothing but pictures ("Copy
        image" in a browser — such a paste would only delete the selection), the
        emoji for nothing but emoji, as text or as pictures, the plain text for
        HTML Qt reads as nothing. None = anything else.

        Such HTML (a lone space copied from a page, an empty paragraph) replaces
        no selection: the selected text stayed, without its links and look, which
        the reset before the paste had just taken off (review 2026-12 K-227).

        Emoji alone come without the page's format: at its 12 pt they shrank the
        checklist box and whatever was typed next (review 2026-12 O-104). Not a
        link, not lines of their own, and not a copy from a note (Qt's HTML):
        that one's look is the user's."""
        html = source.html()
        pictures = "<img" in html.lower()
        if not pictures and len(source.text().strip()) > 64:       # too long: not parsed again
            return None
        doc = SafeDocument()
        doc.setHtml(html)
        text, plain, b = "", doc.blockCount() == 1 and "qrichtext" not in html, doc.begin()
        plain = plain and b.textList() is None
        while b.isValid():
            it = b.begin()
            while not it.atEnd():
                f = it.fragment().charFormat()
                text += it.fragment().text().replace(_OBJECT_CHAR, _picture_emoji(f))
                plain = plain and not f.anchorHref()
                it += 1
            b = b.next()
        if not text.strip():
            if pictures:
                return ""
            return source.text() if doc.characterCount() <= 1 else None
        return text.strip() if plain and _EMOJI_RE.fullmatch("".join(text.split())) else None

    @staticmethod
    def _with_its_list(source):
        """Firefox leaves the <ul> / <ol> out of a copy when only (a part of) one
        list is selected: "<li>a</li><li>b</li>", or "a<ul>…</ul>" for an item with
        its sub-list. Qt reads such items as plain lines. The tag stands in a
        format of its own; put back around them, the list is a list (review
        2026-12 K-240). The text of one item stays text, as copied in a note
        (K-140)."""
        if not source.hasHtml() or source.hasUrls():
            return source
        html, tag, item = source.html(), "<ul>", False
        around = _LIST_AROUND.search(
            bytes(source.data("text/_moz_htmlcontext")).decode("utf-16-le", "replace"))
        if around:
            tag, item = around[1], bool(around[3])
        elif not _BARE_ITEMS.match(html):        # without the context: bare items only
            return source
        if len(re.findall(r"<li\b", html, re.IGNORECASE)) + item < 2:
            return source
        out = QMimeData()
        if source.hasText():
            out.setText(source.text())
        out.setHtml(tag + ("<li>" + html + "</li>" if item else html) + f"</{tag[1:3]}>")
        out.setData(_LIST_LEAD_MIME, b"1")       # on an empty line: takes that line
        return out

    @staticmethod
    def _qt_pastes_nothing(source) -> bool:
        """For a source with neither text nor HTML: Qt's own insert finds nothing in
        it (a picture, an unknown format). It reads Markdown only when that comes
        first, and its own rich text."""
        doc = SafeDocument()
        if source.formats()[0] == "text/markdown":
            doc.setMarkdown(bytes(source.data("text/markdown")).decode("utf-8", "replace"))
        else:
            doc.setHtml(bytes(source.data("application/x-qrichtext")).decode("utf-8", "replace"))
        return doc.isEmpty()

    def insertFromMimeData(self, source):
        """Paste / drop as ONE undo step; then an item whose first letter came
        from the paste gets a marker that size, with its room (review 2026-11
        K-17 — 30pt text pasted into an empty bullet kept a 13pt marker)."""
        if not source.formats():
            return   # nothing on the clipboard: Qt's own insert crashes on it (K-225)
        source = self._with_its_list(self._own_copy(source))
        self._snap_selection_to_links()   # pasted over part of a link: all of it (K-152)
        start = self.textCursor().selectionStart()
        spans = self._selection_spans_lines()
        edit = self._undo_anchor()
        edit.beginEditBlock()
        self._insert_mime(source)
        self.drop_pictures(start, self.textCursor().position())
        self.size_markers_to_text(start, self.textCursor().position(), from_start=True)
        self._apply_check_margins()
        if spans:                         # the paste can end a code block (K-199)
            self._reflow_code_spacing()
        edit.endEditBlock()

    def _insert_mime(self, source):
        cursor = self.textCursor()
        if self.touches_locked_check(cursor):
            return   # a checked row is locked — nothing is pasted/dropped into it

        # Paste inside a code block → keep it all code (plain, monospace, on the
        # code background). Must run before the link/url/rich handling below, which
        # would otherwise strip the code format off the pasted lines. Only with some
        # text: an empty one deleted the selection — outside code it does nothing
        # (review 2026-12 K-232). The same for inline code below.
        if source.text() and self._is_code_block(
                self.document().findBlock(cursor.selectionStart())):
            self._insert_code_text(cursor, source.text())
            self.setTextCursor(cursor)
            return

        # Paste inside an inline-code span → keep the pasted text inline (mono +
        # char background), mirroring the code-block case and matching how typing
        # continues inline. Without this the plain-text path inserts it "clean"
        # and splits the span with unformatted text.
        # Not for checklist rows: they are rows of their own (K-57) — pasted
        # here they were "qkod☐ x" and boxes that didn't tick (K-61).
        # Over a selection: by its FIRST character, as a key typed over it
        # (K-151) — the character left of its moving end made a paste right
        # after a chip code when selected right to left (K-157).
        if (source.text() and self._is_inline_code(self.typed_format_at(cursor))
                and not self._pasted_check_rows(source)[0]):
            f = QTextCharFormat()
            f.setFontFamilies([CODE_FONT_FAMILY])
            f.setBackground(_CODE_MARK_BG)     # transparent marker; chip drawn in paintEvent
            b = self.document().findBlock(cursor.selectionStart())
            cursor.insertText(source.text(), f)   # replaces any selection
            # A new line took the chip as its own format too; saved in a list
            # item, Qt read it back as a code block (review 2026-12 K-200).
            while b.next().isValid() and b.next().position() <= cursor.position():
                b = b.next()
                QTextCursor(b).setBlockCharFormat(self._without_inline_code(b.charFormat()))
            self.setTextCursor(cursor)
            return

        # Never paste inside a link — step out to its end first.
        if not cursor.hasSelection():
            pos = cursor.position()
            left = self._href_right(pos - 1)
            if left and left == self._href_right(pos):
                run = self._link_run(pos)
                if run:
                    cursor.setPosition(run[1])
                    self.setTextCursor(cursor)

        base_fmt = cursor.charFormat()
        if base_fmt.isAnchor():     # don't let inserted text inherit a link
            base_fmt = QTextCharFormat(base_fmt)
            base_fmt.setAnchor(False)
            base_fmt.setAnchorHref("")
            base_fmt.setFontUnderline(False)

        # 1) Files/folders or URLs copied from the file manager / browser
        if source.hasUrls() and source.urls():
            first = True
            for url in source.urls():
                if not first:
                    cursor.insertText("\n", base_fmt)
                first = False
                if url.isLocalFile():
                    path = url.toLocalFile()
                    name = os.path.basename(path.rstrip("/")) or path
                    kind = "folder" if os.path.isdir(path) else "file"
                    self._insert_link(cursor, name, url.toString(), base_fmt, kind)
                else:
                    self._insert_link(cursor, url.toString(), url.toString(), base_fmt, "web")
            self.setTextCursor(cursor)
            return

        # 2) Plain text — no formatting in the source, so insert it CLEAN (the
        # note's default body style) instead of inheriting the cursor's current
        # emphasis. Sitting next to a bold/large word makes the cursor's format
        # bold/large, and that used to leak into the pasted text. URLs still
        # become links. (Ctrl+Shift+V routes here too, via paste_as_plain_text.)
        if source.hasText() and not source.hasHtml():
            self._check_rows_on_own_lines(cursor, source)
            start = cursor.selectionStart()
            self._insert_text_linkified(cursor, source.text(), QTextCharFormat())
            self._make_pasted_boxes_real(start, cursor.position())
            self.setTextCursor(cursor)
            return

        if source.hasHtml():
            bare = self._pasted_bare(source)
            if bare:
                plain = QMimeData()
                plain.setText(bare)
                self._insert_mime(plain)
            if bare is not None:
                return
        elif self._qt_pastes_nothing(source):
            return   # a picture, say: the reset below would strip the selection (K-228)

        # 3) Rich text / HTML / anything else — keep its own formatting, then
        # NORMALIZE it. Reset the insertion format first so the cursor's current
        # emphasis (a bold/large run it sat in) doesn't leak into pasted runs that
        # don't set that property. After inserting, convert any PIXEL font sizes
        # to points: web HTML is pixel-sized, and pixel sizes ignore later
        # point-size changes and read as 0pt in the size box — the root of the
        # "resize does nothing / only some rows react" bugs. Normalizing on entry
        # keeps the whole note point-based so everything downstream just works.
        # Colours, bold, families and the visual size are all preserved.
        self.setCurrentCharFormat(QTextCharFormat())
        cur = self.textCursor()
        start = cur.selectionStart() if cur.hasSelection() else cur.position()
        # Qt's HTML insert carries its OWN block format, which REPLACES the
        # current one — pasting a browser-copied link into a bullet line knocked
        # that line out of its QTextList, so the bullet vanished at paste time.
        # Remember the host line's list + block format and put the pasted blocks
        # back into it. (The hasUrls and plain-text paths never had this problem;
        # outside a list host_list is None and nothing is forced.)
        host_block = self.document().findBlock(start)
        host_list = QTextCursor(host_block).currentList()
        # Keep the item's line FORMAT, not the QTextList itself: when the paste
        # knocks out its last item Qt destroys the list object, leaving a dangling
        # reference — the format holds the list's number, and a line given it
        # brings the list back.
        host_item = host_block.blockFormat() if host_list is not None else None
        host_empty = not cur.hasSelection() and host_block.length() == 1
        host_code = self._is_code_block(host_block)
        host_row = self._is_list_row(host_block)
        if (not host_empty or host_row) and not host_code:
            box = self._pasted_box(source)
            if box is not None and box[1]:
                self._paste_on_own_lines(cur)
                start = cur.position()
                host_empty = True
                host_item = None      # the code stays out of the list (K-38)
        if self._check_rows_on_own_lines(cur, source):
            start = cur.position()
            host_empty = True
            host_row = False              # a plain line of its own now (K-184)
            host_item = None
        super().insertFromMimeData(source)
        if (source.hasFormat(_LIST_LEAD_MIME) and host_empty and host_item is None
                and not host_code and not host_row):
            self._drop_list_lead(start)
        end = self.textCursor().position()
        self._keep_first_heading(source, start)
        self.uncode_list_items(start, end)
        self._fix_pasted_code_box(source, start, end, host_empty, host_code)
        if host_item is not None:
            self._pasted_lines_to_items(start, end, host_item)
        self.join_split_links(start, end)     # first: the next one colours links
        self._normalize_pasted_formatting(start, end)
        self._restyle_pasted_boxes(start, end)
        self._make_pasted_boxes_real(start, end)
        # Pasted code (a <pre> box, an inline chip) gets the app's own code form
        # NOW, inside the paste's undo step — left to the next re-ink, a theme
        # flip did it and so wrote into the document (review 2026-11 K-18).
        self.normalize_code_blocks()
        self.normalize_inline_code()

    def _keep_first_heading(self, source, start):
        """Qt joins a paste's first line to the line at the caret and drops what
        kind of line it was: a heading there came in bold but small (review
        2026-12 O-111). Its level goes back on that line; the size of the pasted
        text is made from it, and it is taken off (_normalize_pasted_formatting)."""
        if not re.search(r"<h[1-6]\b", source.html(), re.IGNORECASE):
            return                               # not parsed again for nothing
        src = SafeDocument()
        src.setHtml(source.html())
        level = src.begin().blockFormat().headingLevel()
        line = QTextCursor(self.document().findBlock(start))
        if level and not line.blockFormat().headingLevel():
            fmt = QTextBlockFormat()
            fmt.setHeadingLevel(level)
            line.mergeBlockFormat(fmt)

    def _pasted_lines_to_items(self, start, end, item):
        """Pasted into a list item (`item`: its line format): every pasted line,
        and the item's text split off below, is an item of that list, as with a
        plain-text paste (review 2026-12 O-107…O-109). Not: a table, a pasted
        list, code, a ruler — nor an empty line right above or below a table: Qt
        gives the one above no height, and its marker was drawn over the table."""
        doc = self.document()
        b, last, table = doc.findBlock(start), doc.findBlock(end), None
        while b.isValid() and b.position() <= last.position():
            # Inside the paste's edit block Qt doesn't know the new table yet
            # (currentTable() is None in its cells) — its marks in the text do.
            mark = doc.characterAt(b.position() - 1) if b.position() > start else ""
            if mark == "\ufdd0" and table is None:
                table = b.charFormat().objectIndex()
            elif mark == "\ufdd1" and b.charFormat().objectIndex() == table:
                table = None
            if table is not None:
                pass
            elif doc.characterAt(b.position()) == "\ufdd0":
                if b.textList() is not None:
                    QTextCursor(b).setBlockFormat(QTextBlockFormat())
            elif (b.textList() is None and not self._is_code_block(b)
                    and not b.blockFormat().hasProperty(
                        QTextFormat.Property.BlockTrailingHorizontalRulerWidth)
                    and not (b.length() == 1 and mark == "\ufdd1")):
                line = QTextBlockFormat(item)       # its heading level becomes a size next (K-213)
                line.setHeadingLevel(b.blockFormat().headingLevel())
                QTextCursor(b).setBlockFormat(line)
            b = b.next()

    def uncode_list_items(self, start: int = 0, end: int = None):
        """A bullet / numbered item is never a code block (K-33), but HTML can
        make it one: Qt reads a background on <li> as the line's own — a web
        page's, or inline code's in a note saved by an older build (review
        2026-12 K-200). After a paste and on load; its code becomes inline code."""
        doc = self.document()
        runs, b = [], doc.findBlock(start)
        while b.isValid() and (end is None or b.position() <= end):
            if b.textList() is not None:
                if self._is_code_block(b):
                    it = b.begin()
                    while not it.atEnd():
                        frag = it.fragment()
                        it += 1
                        if self._is_monospace(frag.charFormat()):
                            runs.append((frag.position(), frag.position() + frag.length()))
                    bf = b.blockFormat()
                    bf.clearBackground()
                    for prop in (QTextFormat.Property.BlockLeftMargin, QTextFormat.Property.BlockRightMargin,
                                 QTextFormat.Property.BlockTopMargin, QTextFormat.Property.BlockBottomMargin):
                        bf.clearProperty(prop)
                    QTextCursor(b).setBlockFormat(bf)
                if self._is_inline_code(b.charFormat()):
                    QTextCursor(b).setBlockCharFormat(self._without_inline_code(b.charFormat()))
            b = b.next()
        chip = QTextCharFormat()
        chip.setBackground(_CODE_MARK_BG)
        c = QTextCursor(doc)
        for a, z in runs:                   # collected first (K-136)
            c.setPosition(a)
            c.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
            c.mergeCharFormat(chip)

    def _drop_list_lead(self, start):
        """Copied list items pasted on an empty line: Qt's empty lead block
        merged into that line and left it empty above the items. The line
        becomes the first item instead (K-140): it takes that item's block and
        list format, then the item's text joins it."""
        host = self.document().findBlock(start)
        item = host.next()
        if host.length() != 1 or not item.isValid() or item.textList() is None:
            return
        if self._table_edge_above(item.blockNumber()):
            return          # the item is in a table's cell: nothing joins the line (K-224)
        lst = item.textList()
        c = QTextCursor(host)
        c.setBlockFormat(item.blockFormat())
        marker = item.charFormat()
        self._keep_cell(marker, host.charFormat())
        c.setBlockCharFormat(marker)
        lst.add(self.document().findBlock(start))
        c.deleteChar()                            # the item's text joins the line

    def _pasted_check_rows(self, source):
        """(does any pasted line start with a checklist box, does the first
        non-empty one) — from the HTML's lines, or the plain text's."""
        if source.hasHtml():
            src = SafeDocument()
            src.setHtml(source.html())
            lines, b = [], src.begin()
            while b.isValid():
                lines.append(b.text())
                b = b.next()
        else:
            lines = source.text().replace("\r\n", "\n").replace("\r", "\n").split("\n")
        first = next((ln for ln in lines if ln.strip()), "")
        return any(self._is_check_line(ln) for ln in lines), self._is_check_line(first)

    def _check_rows_on_own_lines(self, cursor, source) -> bool:
        """Pasted checklist rows go onto lines of their own (review 2026-11
        K-57, the K-36 rule for code): into a bullet item whenever the paste
        holds one (a line is one kind of list, never both — K-46), and anywhere
        else when the paste STARTS with one and the line isn't empty — Qt
        merged it into the line: "☐ a☐ x", "ab☐ x", "b☐ x" (a box mid-line).
        Not in a code block (there a box becomes "[ ]", K-39). True = split."""
        block = self.document().findBlock(cursor.selectionStart())
        if self._is_code_block(block):
            return False
        any_box, first_box = self._pasted_check_rows(source)
        host_empty = not cursor.hasSelection() and block.length() == 1
        if ((block.textList() is not None and any_box)
                or (first_box and (not host_empty or self._is_list_row(block)))):
            self._paste_on_own_lines(cursor)
            return True
        return False

    def _make_pasted_boxes_real(self, start: int, end: int):
        """A pasted line that starts with ☐ / ☑ is a checklist row: its box
        gets the box format — the anchor a click toggles — and a ☑ row the done
        look. Text from another app, or a checklist pasted as plain text
        (Ctrl+Shift+V), had a box that looked and acted like one (Enter, Tab)
        but didn't tick on a click (review 2026-11 K-57). Boxes that already
        are real are left alone (no extra writes)."""
        doc = self.document()
        b = doc.findBlock(start)
        while b.isValid() and b.position() <= end:
            text = b.text()
            if self._is_check_line(text) and not self._is_code_block(b):
                c = QTextCursor(doc)
                c.setPosition(b.position())
                c.setPosition(b.position() + 1, QTextCursor.MoveMode.KeepAnchor)
                fmt = c.charFormat()
                if not (fmt.isAnchor() and fmt.anchorHref() == CHECK_HREF):
                    c.setCharFormat(self._box_format(fmt))
                # A ☑ row gets its done look exactly — a copied one too: its
                # fade comes back through HTML a shade off (120 → 119, measured).
                body = b.position() + self._box_len(text)
                if text[0] == CHECK_DONE and self._lacks_done_look(b, body):
                    self._set_done_look(b, body, True)
            b = b.next()

    def _restyle_pasted_boxes(self, start: int, end: int):
        """Pasted checklist boxes get the box format back. A box is an anchor
        (CHECK_HREF, so a click toggles it) and Qt's HTML import gives every
        anchor the link look — the pasted box came in underlined (user
        2026-11-25, a cut ☑ row pasted on an empty line). Loading a note does
        the same restyle (normalize_checkboxes); a paste never did."""
        doc = self.document()
        runs = []          # collected first: a format change can merge fragments
        b = doc.findBlock(start)
        while b.isValid() and b.position() <= end:
            it = b.begin()
            while not it.atEnd():
                f = it.fragment()
                it += 1
                fmt = f.charFormat()
                if (fmt.isAnchor() and fmt.anchorHref() == CHECK_HREF
                        and start <= f.position() < end):
                    runs.append((f.position(), f.length(), fmt))
            b = b.next()
        for pos, length, fmt in runs:
            c = QTextCursor(doc)
            c.setPosition(pos)
            c.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
            c.setCharFormat(self._box_format(fmt))

    def _fix_pasted_code_box(self, source, start: int, end: int, host_empty: bool,
                             host_code: bool = False):
        """A pasted <pre> box, as Qt inserts it (measured on a bare QTextEdit,
        2026-11-23): its background lands on every CHARACTER as well as on the
        block, and — pasted into an empty line of a non-empty note — the first
        line merges into that line and loses the box. Left so, the K-18 paste
        rule read those characters as inline code: the first line became inline
        code and every line carried chips. The code block owns the background:
        give the merged first line its box back (an EMPTY host line only — a
        line with text keeps being text) and clear the character copies.

        A box is code only if its text is monospace (a <pre>, the app's own
        code): a web callout — a paragraph with a background in an ordinary
        font — became a monospace code block (review 2026-11 K-28, the block
        twin of the K-18 rule). Its background goes. A code line the paste
        went INTO (its first and last block) stays code."""
        doc = self.document()
        first = doc.findBlock(start)
        last = doc.findBlock(end)
        if host_empty and not self._is_code_block(first):
            box = self._pasted_box(source)
            if box is not None:
                c = QTextCursor(first)
                bf = c.blockFormat()
                bf.setBackground(box[0])
                c.setBlockFormat(bf)
        b = first
        while b.isValid() and b.position() <= end:
            host_part = host_code and b in (first, last)
            if self._is_code_block(b) and not host_part and not self._block_is_monospace(b):
                c = QTextCursor(b)
                bf = c.blockFormat()
                bf.clearBackground()
                c.setBlockFormat(bf)
            b = b.next()
        runs = []
        b = first
        while b.isValid() and b.position() <= end:
            if self._is_code_block(b):
                own = b.charFormat()        # an EMPTY line types with it (O-116)
                if own.background().style() != Qt.BrushStyle.NoBrush:
                    own.clearBackground()
                    QTextCursor(b).setBlockCharFormat(own)
                it = b.begin()
                while not it.atEnd():
                    frag = it.fragment()
                    it += 1
                    if frag.charFormat().background().style() != Qt.BrushStyle.NoBrush:
                        runs.append((frag.position(), frag.length()))
            b = b.next()
        for pos, length in runs:          # collected first: writing merges fragments
            c = QTextCursor(doc)
            c.setPosition(pos)
            c.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
            nf = QTextCharFormat(c.charFormat())
            nf.clearBackground()
            c.setCharFormat(nf)

    def _pasted_box(self, source):
        """The box a rich paste STARTS with — its first line's block
        background, and whether that text is monospace (code, K-28) — or None."""
        src = SafeDocument()
        src.setHtml(source.html())
        b = src.begin()
        while b.isValid() and b.text() == "":
            b = b.next()
        if b.isValid() and b.blockFormat().background().style() == Qt.BrushStyle.NoBrush:
            # A copy made in a note puts <!--StartFragment--> INSIDE its
            # first <p>, so that block's format (the code box) is dropped —
            # copied code lost its first line's box (review 2026-11 K-30).
            # Read the box without the markers; only for the very line that
            # is pasted (the markers may also hide a page's wrappers).
            raw = SafeDocument()
            raw.setHtml(source.html().replace("<!--StartFragment-->", "")
                        .replace("<!--EndFragment-->", ""))
            r = raw.begin()
            while r.isValid() and r.text() == "":
                r = r.next()
            # ≥ 2 lines only: a word copied out of a code line and pasted
            # onto an empty line stays a word, as Qt pastes one line.
            if r.isValid() and r.text() == b.text() and r.next().isValid():
                b = r
        if b.isValid() and b.textList() is not None:
            return None                     # an item is no box (uncode_list_items)
        if b.isValid() and b.blockFormat().background().style() != Qt.BrushStyle.NoBrush:
            return QBrush(b.blockFormat().background()), self._block_is_monospace(b)
        return None

    def _paste_on_own_lines(self, cursor):
        """Pasted code goes onto lines of its own (review 2026-11 K-36), and so
        do checklist rows pasted into a bullet item (K-46): Qt merges a paste's
        first line into the text before the caret — that line became INLINE
        code, the box began on the second — and its last line into the text
        after. Removes the selection, then splits off what is
        left before and after; the caret ends on an empty line between."""
        cursor.removeSelectedText()
        if self._is_list_row(cursor.block()):
            self._own_lines_in_list(cursor)
        else:
            if cursor.positionInBlock() > 0:
                cursor.insertBlock()
            if cursor.block().length() > 1:
                cursor.insertBlock()
                cursor.movePosition(QTextCursor.MoveOperation.PreviousBlock)
        self.setTextCursor(cursor)

    def _own_lines_in_list(self, cursor):
        """_paste_on_own_lines in a LIST item (user decision 2026-11-24,
        review K-38 option A): the code goes OUTSIDE the list — a code block
        and a list exclude each other (K-33). The item keeps its text above the
        code; an empty item gives way to it (the list ends there, as Enter on
        an empty item); text after the caret stays an item below. The caret
        ends on an empty plain line where the code goes."""
        block = cursor.block()
        box_end = self._check_text_start(block)            # None on a bullet item
        text_start = box_end if box_end is not None else block.position()
        pos = cursor.position()
        has_before = pos > text_start
        has_after = pos < block.position() + block.length() - 1
        if not has_before and not has_after:               # an empty item
            if box_end is not None:
                cursor.setPosition(block.position())
                cursor.setPosition(box_end, QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
        elif not has_before:                               # at its text start: code above
            cursor.setPosition(block.position())
            cursor.insertBlock()
            cursor.movePosition(QTextCursor.MoveOperation.PreviousBlock)
        else:
            if has_after:                                  # the rest: an item of its own
                cursor.insertBlock()
                if box_end is not None:
                    base = cursor.charFormat()
                    cursor.insertText(CHECK_EMPTY, self._box_format(base))
                    cursor.insertText(CHECK_SPACE, self._plain_format(base))
                cursor.movePosition(QTextCursor.MoveOperation.PreviousBlock)
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            cursor.insertBlock()
        line = cursor.block()
        if line.textList() is not None:
            line.textList().remove(line)
        cursor.setBlockFormat(QTextBlockFormat())          # no indent, no list room

    # Qt renders HTML headings (<h1>..<h6>) at a multiple of the default font via
    # a "heading level", NOT an explicit font size — so pasted headings can't be
    # resized and read as the default size in the toolbar. These are Qt's own
    # heading scales; we bake them into an explicit point size instead.
    _HEADING_SCALE = {1: 2.0, 2: 1.5, 3: 1.17, 4: 1.0, 5: 0.83, 6: 0.67}

    def _normalize_pasted_formatting(self, start: int, end: int):
        """Make pasted rich text behave like the note's own text:
        (1) rewrite PIXEL font sizes as POINT sizes (px*72/96, the CSS reference);
        (2) FLATTEN HTML headings into normal blocks that carry an EXPLICIT point
            size (default * the heading's scale) with their bold kept — so a
            pasted heading stays its size but becomes editable and resizable like
            any other text, and the size box reports it correctly.
        Each run keeps its other formatting (bold, colour, family)."""
        if end <= start:
            return
        doc = self.document()
        base = doc.defaultFont().pointSizeF()
        if base <= 0:
            base = 13.0

        def own_look(f) -> bool:
            """Sizes and colour of a pasted format → the note's own. Changed?"""
            changed = False
            # The heading's modifier first: under it Qt reports no pixel size.
            if f.hasProperty(QTextFormat.Property.FontSizeAdjustment):
                f.clearProperty(QTextFormat.Property.FontSizeAdjustment)
                changed = True
            px = f.font().pixelSize()
            if px > 0:
                f.setFontPointSize(round(px * 72.0 / 96.0))
                f.clearProperty(QTextFormat.Property.FontPixelSize)
                changed = True
            # A dark-note colour (copied from a build that stored it, or from
            # another app) is stored in its light-note look — the highlighter
            # draws the dark one on a dark note.
            if not f.isAnchor() and f.foreground().style() != Qt.BrushStyle.NoBrush:
                fg = f.foreground().color()
                real = store_colour(fg.name())
                if real != fg.name():
                    col = QColor(real)
                    col.setAlpha(fg.alpha())
                    f.setForeground(col)
                    changed = True
            return changed

        kinds = {}      # link → its kind: one question to the disk per link, not per letter (O-153)
        guard = QTextCursor(doc)
        guard.beginEditBlock()
        # 1) per character: pixel size → points, and clear Qt's heading
        #    FontSizeAdjustment. Headings (<h1>..<h6>) carry a RELATIVE size
        #    modifier (+3 for h1, …) that Qt applies when rendering, and it
        #    OVERRIDES the point size — so setFontPointSize() changed the model
        #    but the rendered heading never moved (the "resize does nothing on
        #    headings" bug). Clearing it makes headings resize like normal text.
        pos = start
        while pos < end:
            ch = QTextCursor(doc)
            ch.setPosition(pos)
            ch.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
            f = ch.charFormat()
            # The mark in front of a table's cell is no letter: selected, it is
            # BOTH cells to Qt, and `f` the next cell's first letter's. A link's
            # colour written there went over the cells and their span — the app
            # crashed (review 2026-12 K-224). Its own format is the line's.
            cell = doc.findBlock(pos + 1) if doc.characterAt(pos) in ("\ufdd0", "\ufdd1") else None
            if cell is not None:
                f = cell.charFormat()
            changed = own_look(f)
            # A char background marks INLINE CODE in this app (_is_inline_code),
            # but a web page brings its own: a highlight, a white page, a code
            # chip. Monospace text on one is code (it becomes inline code just
            # after); any other background is dropped (review 2026-11 K-18).
            if f.background().style() != Qt.BrushStyle.NoBrush and \
                    not self._is_monospace(f):
                f.clearBackground()
                changed = True
            # Pasted links arrive in the SOURCE's colour (Qt's default #0000ff,
            # or whatever the page styled them). Normalise them to this app's
            # link colours + underline so links look the same however they got
            # here. The checkbox glyph is an anchor too — leave it alone.
            href = f.anchorHref()
            if f.isAnchor() and href and href != CHECK_HREF:
                if href not in kinds:
                    kinds[href] = self.link_kind(href)
                want = link_color(kinds[href], False)   # stored light; drawn per note
                if f.foreground().color().name() != want or not f.fontUnderline():
                    f.setForeground(QColor(want))
                    f.setFontUnderline(True)
                    changed = True
            if changed and cell is not None:
                QTextCursor(cell).setBlockCharFormat(f)
            elif changed:
                ch.setCharFormat(f)
            pos += 1
        # 2) flatten headings → explicit point size, and strip the paragraph
        #    margins that web <p>/<h1> blocks carry (typed text has none). Those
        #    margins are why pasted paragraphs show big vertical gaps, and they
        #    make pasted blocks structurally unlike typed ones — clearing them
        #    keeps pasted text consistent with the rest of the note.
        _MARGINS = (QTextFormat.Property.BlockTopMargin,
                    QTextFormat.Property.BlockBottomMargin)
        #    The first line's own format can keep what was taken off its letters:
        #    emptied, the line types with it — inline code (K-234), text drawn
        #    in another size than the box shows (K-235).
        b = doc.findBlock(start)
        while b.isValid() and b.position() < end:
            if self._is_inline_code(b.charFormat()):
                QTextCursor(b).setBlockCharFormat(self._without_inline_code(b.charFormat()))
            own = b.charFormat()
            if own_look(own):
                QTextCursor(b).setBlockCharFormat(own)
            bf = b.blockFormat()
            level = bf.headingLevel()
            if level > 0:
                size = max(8, round(base * self._HEADING_SCALE.get(level, 1.0)))
                sel = QTextCursor(doc)           # the pasted text only, not the line's own
                sel.setPosition(max(b.position(), start))
                sel.setPosition(min(self._line_end(b), end), QTextCursor.MoveMode.KeepAnchor)
                cf = QTextCharFormat()
                cf.setFontPointSize(size)
                sel.mergeCharFormat(cf)          # add explicit size, keep bold etc.
                bf.setHeadingLevel(0)            # no longer a heading → normal block
            for prop in _MARGINS:
                bf.clearProperty(prop)
            QTextCursor(b).setBlockFormat(bf)
            b = b.next()
        guard.endEditBlock()

    def _block_is_monospace(self, block) -> bool:
        """Is every piece of text in the block monospace (an empty line: its
        own format)?"""
        it = block.begin()
        seen = False
        while not it.atEnd():
            frag = it.fragment()
            it += 1
            if frag.text().strip():
                seen = True
                if not self._is_monospace(frag.charFormat()):
                    return False
        return seen or self._is_monospace(block.charFormat())

    # CSS generic names Qt can't resolve to a font of its own (GitHub's <code>
    # lists ui-monospace first, and Qt then picked a proportional fallback).
    _GENERIC_MONO = frozenset(("monospace", "ui-monospace", "mono"))

    @classmethod
    def _is_monospace(cls, fmt) -> bool:
        """Is pasted text in a fixed-pitch font — any family in its list a
        generic monospace name or a fixed-pitch installed font, or the font Qt
        resolves fixed-pitch?"""
        # fontFamilies() only: the old fontFamily() SEGFAULTS on a format that
        # has no family (PyQt 6.6 / Qt 6.4, measured).
        for fam in fmt.fontFamilies() or []:
            if fam.lower() in cls._GENERIC_MONO or QFontDatabase.isFixedPitch(fam):
                return True
        return QFontInfo(fmt.font()).fixedPitch()

    @staticmethod
    def link_kind(href: str) -> str:
        """Classify a link so it gets the right colour: a local folder, a local
        file, or a web address."""
        if href.startswith("file:"):
            path = QUrl(href).toLocalFile()
            return "folder" if os.path.isdir(path) else "file"
        return "web"

    def _insert_link(self, cursor, text, href, base_fmt, kind=None):
        fmt = QTextCharFormat(base_fmt)
        fmt.setAnchor(True)
        fmt.setAnchorHref(href)
        fmt.setForeground(QColor(link_color(kind or self.link_kind(href), False)))   # stored light
        fmt.setFontUnderline(True)
        cursor.insertText(text, fmt)
        cursor.setCharFormat(base_fmt)   # don't let the link format bleed into later text

    # Every colour a link has ever been given by this app, plus Qt's own HTML
    # default — used to recognise a link colour stranded on a BLOCK char format.
    _LINK_COLOR_SET = frozenset(
        [c.lower() for pair in LINK_COLORS.values() for c in pair] + ["#0000ff"])

    @staticmethod
    def _keep_cell(fmt, own):
        """Give `fmt` what `own`, a line's format it is to replace, says about a
        table's cell. A cell's first line holds that (how many columns and rows
        the cell spans): lost, the table falls apart, and Qt writes past its
        grid (review 2026-12 K-224)."""
        for prop, value in own.properties().items():
            if QTextFormat.Property.TableCellRowSpan.value <= prop < QTextFormat.Property.ImageName.value:
                fmt.setProperty(prop, value)

    @staticmethod
    def _item_formats_to_save(doc):
        """[(line number, format)] for the list items whose own (marker) format
        must not be saved as it is. Qt writes it as the style of the <li>, and
        text that has no colour, weight or size of ITS OWN takes it from there
        when the note is read back: Enter in a red item, "default colour" on the
        new one — red again after a restart (review 2026-12 K-201). Whatever
        some text in the <li> lacks goes, the font too: pasted text has none of
        its own, and came back in the item's (K-233)."""
        P = QTextFormat.Property
        plain = QTextCharFormat()
        plain.setFont(doc.defaultFont())
        plain = plain.properties()
        out, b = [], doc.begin()
        while b.isValid():
            if b.textList() is not None:
                own = b.charFormat()
                fmt = QTextCharFormat(own)
                fmt.clearBackground()        # read back as a code block (K-200)
                texts = NoteTextEdit._text_formats(b)
                # A sub-list, and even ordinary lines after it, are written
                # INSIDE this <li> — until the next item on this level.
                level, inner = b.textList().format().indent(), b.next()
                if inner.isValid() and inner.textList() is not None:
                    while inner.isValid() and fmt.propertyCount() and not (
                            inner.textList() is not None and inner.textList().format().indent() <= level):
                        for f in NoteTextEdit._text_formats(inner) or [inner.charFormat()]:
                            # What is as in the note's own font: Qt leaves it out
                            # there, and the sub-item took its parent's size (review
                            # 2026-12 K-204), bold, italic or font (K-237) — unless
                            # its own <li> says something else: then it is written.
                            li = inner.charFormat() if inner.textList() else QTextCharFormat()
                            if not f.fontUnderline():     # left over behind a pasted link (K-239)
                                f.clearProperty(P.FontUnderline)
                            for prop, value in plain.items():
                                if f.property(prop) == value and li.property(prop) in (None, value):
                                    f.clearProperty(prop)
                            texts.append(f)
                        inner = inner.next()
                for text in texts:
                    # A line under or through the text: "none" is not written when
                    # the text has the other one, and it took this one (K-236).
                    if not text.fontUnderline():      # can be left over in plain text
                        fmt.clearProperty(P.FontUnderline)
                        fmt.clearProperty(P.TextUnderlineStyle)
                    if not text.fontStrikeOut():
                        fmt.clearProperty(P.FontStrikeOut)
                    for prop in fmt.properties():
                        if not text.hasProperty(prop):
                            fmt.clearProperty(prop)
                NoteTextEdit._keep_cell(fmt, own)
                if fmt != own:
                    out.append((b.blockNumber(), fmt))
            b = b.next()
        return out

    @staticmethod
    def _interrupted_lists(doc) -> list:
        """[[line numbers]] — parts of lists that must be saved as lists of their
        own. With another list in its middle (pasted or made there), or a table,
        a list stays ONE list; Qt writes what follows without a <ul> of its own,
        and it read back as plain lines or on another level (review 2026-12
        K-205). Only when that does happen: a part starts its numbers again.
        The line put in above a table (_html_with_whole_tables) cuts them as any
        plain line does, so it counts here too (review 2026-12 K-254)."""
        B = [doc.findBlockByNumber(i) for i in range(doc.blockCount())]
        lists = [b.textList() for b in B]
        ids = [l.objectIndex() if l else None for l in lists]
        level = [l.format().indent() if l else 0 for l in lists]
        tables = bool(doc.rootFrame().childFrames())
        gaps = NoteTextEdit._items_above_list_tables(doc)

        last, part, parts = {}, {}, []
        for i, own in enumerate(ids):
            if own is None:
                continue
            if own in last:
                cut, plain = tables and table_cell(B[last[own]]) != table_cell(B[i]), False
                for j in range(last[own] + 1, i):
                    plain = plain or ids[j] is None or j - 1 in gaps
                    cut = cut or ids[j] is not None and (plain or level[j] <= level[i])
                if cut:
                    part[own] = []
                    parts.append(part[own])
            if own in part:
                part[own].append(i)
            last[own] = i
        if not parts:
            return []
        back = SafeDocument()
        if gaps:
            from .export import _copy_document
            copy = _copy_document(doc)
            back.setHtml(NoteTextEdit._html_with_whole_tables(copy, copy.toHtml))
        else:
            back.setHtml(doc.toHtml())
        same = back.blockCount() == doc.blockCount()       # Qt adds a line after a table

        def place(b):      # the table too: above an empty item it lost a column (K-263)
            table = QTextCursor(b).currentTable()
            if table is None:
                return None
            cell = table.cellAt(QTextCursor(b))
            return table.rows(), table.columns(), cell.row(), cell.column()

        def shape(blocks):
            return [(b.textList().format().indent() if b.textList() else 0, place(b))
                    for b in blocks if same or b.text().strip()]
        read = shape(back.findBlockByNumber(i) for i in range(back.blockCount()))
        return [] if read == shape(B) else parts

    @staticmethod
    def _skipped_empty_items(doc) -> list:
        """Line numbers of the empty list items Qt leaves out of the HTML: one
        right behind a table's or a cell's mark (the first line above a table,
        the line below one, a cell's first line). A list opens (<ul>) at its
        first item: with that item left out, the whole list read back as plain
        lines (review 2026-12 K-210). Taken out of its list, on a copy, the
        next item opens it."""
        if not doc.rootFrame().childFrames():
            return []
        out, b = [], doc.begin()
        while b.isValid():
            if (b.textList() is not None and b.length() == 1
                    and doc.characterAt(max(b.position() - 1, 0)) in ("\ufdd0", "\ufdd1")):
                out.append(b.blockNumber())
            b = b.next()
        return out

    @staticmethod
    def _drop_skipped_items(doc, numbers):
        for number in numbers:
            b = doc.findBlockByNumber(number)
            if b.textList() is not None:
                b.textList().remove(b)

    @staticmethod
    def _items_above_list_tables(doc) -> list:
        """Line numbers of the list items right above a table that opens with an
        item too. Qt takes a deeper one for their sub-item and writes the whole
        table inside the <li>; read back, the table fell into two (review 2026-12
        K-248). Below a third-level item it closed the outer lists inside the
        cell for one that is no deeper as well (K-255) — so the level is not
        asked."""
        if not doc.rootFrame().childFrames():
            return []
        out, b = [], doc.begin()
        while b.isValid():
            own, below = b.textList(), b.next()
            if (own is not None and below.isValid() and below.textList() is not None
                    and table_cell(below) != table_cell(b)):
                out.append(b.blockNumber())
            b = below
        return out

    @staticmethod
    def _html_with_whole_tables(doc, to_html) -> str:
        """to_html(), with a line between each such item and its table while it is
        written: the item then ends before the table. `doc` is a copy of ours."""
        gaps = NoteTextEdit._items_above_list_tables(doc)
        for number in reversed(gaps):
            c = QTextCursor(doc.findBlockByNumber(number))
            c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            c.insertBlock(QTextBlockFormat(), QTextCharFormat())
            c.insertText(_TABLE_GAP)
        html = to_html()
        return _TABLE_GAP_RE.sub("", html) if gaps else html

    @staticmethod
    def _make_own_lists(doc, parts):
        for part in parts:
            first = doc.findBlockByNumber(part[0])
            new = QTextCursor(first).createList(first.textList().format())
            for number in part[1:]:
                new.add(doc.findBlockByNumber(number))

    @staticmethod
    def _text_formats(block) -> list:
        out, it = [], block.begin()
        while not it.atEnd():
            out.append(it.fragment().charFormat())
            it += 1
        return out

    def saved_html(self) -> str:
        """The note's HTML for the file or a duplicate: toHtml(), with the list
        items' formats, interrupted lists, items Qt leaves out and tables below a
        list put right (_item_formats_to_save, _interrupted_lists,
        _skipped_empty_items, _items_above_list_tables) on a copy, and no code
        marker on a table cell (K-209) — saving never writes into the note, nor
        into its undo history."""
        doc = self.document()
        fixes, parts = self._item_formats_to_save(doc), self._interrupted_lists(doc)
        skipped = self._skipped_empty_items(doc)
        if not fixes and not parts and not skipped and not self._items_above_list_tables(doc):
            return without_cell_code_marker(self.toHtml())
        from .export import _copy_document
        copy = _copy_document(doc)
        self._make_own_lists(copy, parts)
        self._drop_skipped_items(copy, skipped)
        for number, fmt in fixes:
            QTextCursor(copy.findBlockByNumber(number)).setBlockCharFormat(fmt)
        return without_cell_code_marker(self._html_with_whole_tables(copy, copy.toHtml))

    @staticmethod
    def _char_runs(block):
        """[(start, end, format)] of the pieces of `block` with one char format each.
        Collected before anything is written: writing a format while walking the
        fragments crashes Qt (K-136). Letter by letter, a cursor for each, opening
        a note of 100,000 characters took 0.63 s (review 2026-12 O-150)."""
        runs, it = [], block.begin()
        while not it.atEnd():
            f = it.fragment()
            it += 1
            runs.append((f.position(), f.position() + f.length(), f.charFormat()))
        return runs

    def recolor_links(self):
        """Give every link the light-note colour of its kind — what the document
        stores; on a dark note the editor DRAWS the dark variant (drawn_colour),
        so this runs at load only (old notes: Qt's #0000ff, a dark variant, a
        file that became a folder). The checkbox glyph is an anchor too, so it
        is skipped; so is code, whose links are the code colour (K-243). Writes
        only what differs, so a clean note adds no undo step.

        Also scrubs a link colour off the BLOCK char format: Qt paints a list
        item's bullet with that format, so a colour stranded there (old notes
        carry Qt's #0000ff) drew a blue bullet. Only recognised link colours are
        cleared, so a colour the user chose themselves is left alone."""
        doc = self.document()
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        b = doc.begin()
        while b.isValid():
            bcf = b.charFormat()
            if bcf.foreground().style() != Qt.BrushStyle.NoBrush and \
                    bcf.foreground().color().name().lower() in self._LINK_COLOR_SET:
                clean = QTextCharFormat(bcf)
                clean.clearForeground()     # not the ink: a stored ink is drawn as-is (K-64)
                clean.setAnchor(False)
                clean.setAnchorHref("")
                clean.setFontUnderline(False)
                QTextCursor(b).setBlockCharFormat(clean)
            if self._is_code_block(b):
                b = b.next()
                continue
            for start, end, f in self._char_runs(b):
                href = f.anchorHref()
                if not f.isAnchor() or not href or href == CHECK_HREF:
                    continue
                want = link_color(self.link_kind(href), False)
                if f.foreground().color().name() != want:
                    c = QTextCursor(doc)
                    c.setPosition(start)
                    c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                    nf = QTextCharFormat()
                    nf.setForeground(QColor(want))
                    c.mergeCharFormat(nf)
            b = b.next()
        edit.endEditBlock()

    def set_display_dark(self, dark: bool):
        """Draw the dark-note (or light-note) look — _InkHighlighter, display only:
        the document is not touched, so a theme flip is no undo step. Signals
        blocked because rehighlight emits textChanged as if edited (measured)."""
        if self._ink_hl.dark == dark:
            return
        self._ink_hl.dark = dark
        was = self.blockSignals(True)
        try:
            self._ink_hl.rehighlight()
        finally:
            self.blockSignals(was)

    def canonicalize_colours(self):
        """Store the light-note look everywhere: dark-note palette twins, the
        dark-note checklist ink and dark-note link colours (theme.store_colour),
        and a done item's fade at the stored alpha — what notes saved by older
        builds (which wrote the dark look into the document) carry. Runs at
        load, before the undo history is cleared; then recolor_links fixes
        legacy link colours by kind. Ranges are collected first, then rewritten
        (editing while walking fragments relies on Qt not merging them)."""
        doc = self.document()
        runs = []
        b = doc.begin()
        while b.isValid():
            done_row = b.text()[:1] == CHECK_DONE
            it = b.begin()
            while not it.atEnd():
                frag = it.fragment()
                it += 1
                f = frag.charFormat()
                if f.foreground().style() == Qt.BrushStyle.NoBrush:
                    continue
                old = f.foreground().color()
                href = f.anchorHref() if f.isAnchor() else ""
                col = QColor(store_colour(old.name(), link=bool(href) and href != CHECK_HREF))
                col.setAlpha(old.alpha())
                if done_row and old.alpha() < 255:
                    col.setAlpha(_DONE_ALPHA)
                if col.rgba() != old.rgba():
                    runs.append((frag.position(), frag.position() + frag.length(), col))
            b = b.next()
        if runs:
            edit = QTextCursor(doc)
            edit.beginEditBlock()
            for a, z, col in runs:
                c = QTextCursor(doc)
                c.setPosition(a)
                c.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
                nf = QTextCharFormat()
                nf.setForeground(col)
                c.mergeCharFormat(nf)
            edit.endEditBlock()
        self.recolor_links()

    def _insert_text_linkified(self, cursor, text, base_fmt):
        last = 0
        for m in _URL_RE.finditer(text):
            if m.start() > last:
                cursor.insertText(text[last:m.start()], base_fmt)
            url = m.group(0)
            trail = ""
            while url and url[-1] in _TRAIL_PUNCT:
                close = url[-1]
                if close in _PAIRS and url.count(_PAIRS[close]) >= url.count(close):
                    break            # its "(" is in the URL: part of it (K-129, Wikipedia)
                trail = close + trail
                url = url[:-1]
            # By how it STARTS: "www.google.com/url?q=https://…" has "://" inside
            # and stayed without a scheme — a link that opened nothing (K-190).
            href = "http://" + url if url.startswith("www.") else url
            self._insert_link(cursor, url, href, base_fmt)
            if trail:
                cursor.insertText(trail, base_fmt)
            last = m.end()
        if last < len(text):
            cursor.insertText(text[last:], base_fmt)

    def paste_as_plain_text(self):
        """Insert the clipboard's TEXT only, as clean unformatted text. Crucially
        it does NOT inherit the cursor's current character format (bold / large
        size / colour) — inheriting it is exactly what made a plain paste next to
        a bold or large run come out bold and huge. The text takes the note's
        default body style; URLs are still turned into clickable links.

        The same way as Ctrl+V, with the text alone (_insert_mime's plain
        branch: locked row, code block, link step-out, linkify) — one undo
        step and the margin sweep included. A copy of that branch outside the
        wrap was 7 Ctrl+Z steps in a code block (review 2026-11 K-48)."""
        src = QApplication.clipboard().mimeData()
        if src is None or not src.hasText():
            return
        text_only = QMimeData()
        text_only.setText(src.text())
        self.insertFromMimeData(text_only)

    def contextMenuEvent(self, event):
        # Standard right-click menu (Undo/Cut/Copy/Paste/…) plus our own
        # "Paste as plain text" right after the normal Paste, so the user can
        # pick formatted paste (the default) or clean unformatted text per paste.
        menu = self.createStandardContextMenu()
        locked = not self.isReadOnly() and self.touches_locked_check()
        if locked:   # a checked row is locked: paste no; cut/delete as the keys
            for a in menu.actions():
                if a.objectName() == "edit-paste":
                    a.setEnabled(False)
                elif a.objectName() == "edit-cut":
                    # cut = Ctrl+X: the row whole (Qt's would leave "☑ mi")
                    a.triggered.disconnect()
                    a.triggered.connect(self._cut_touching_locked)
                elif a.objectName() == "edit-delete":
                    # delete = the Delete key: the row whole (2026-11-25)
                    a.triggered.disconnect()
                    a.triggered.connect(lambda: self._delete_touching_locked(
                        self.textCursor(), backward=False))
        for a in menu.actions():
            if a.objectName() in ("edit-undo", "edit-redo"):
                a.triggered.disconnect()
                a.triggered.connect(lambda _=False, redo=a.objectName() == "edit-redo":
                                    self._menu_undo_redo(redo))
            elif not locked and a.objectName() in ("edit-cut", "edit-delete"):
                # The keys' path, not Qt's bare action: select all + Cut left an
                # empty bullet, a multi-line cut kept the list's old marker room
                # (K-138). Ctrl+X / Delete carry those rules.
                key, mods = ((Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
                             if a.objectName() == "edit-cut"
                             else (Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier))
                a.triggered.disconnect()
                a.triggered.connect(lambda _=False, k=key, m=mods: self.keyPressEvent(
                    QKeyEvent(QEvent.Type.KeyPress, k, m)))
        if not self.isReadOnly():
            plain = QAction(tr("Paste as plain text"), menu)
            cb = QApplication.clipboard().mimeData()
            plain.setEnabled(bool(cb) and cb.hasText() and not locked)
            plain.triggered.connect(self.paste_as_plain_text)
            # Show shortcut hints that match the keys (Ctrl+V = formatted, Ctrl+Shift+V
            # = plain). These are display-only here — the menu is transient, so
            # the actual keys are handled in keyPressEvent, not by these actions.
            plain.setShortcut(QKeySequence("Ctrl+Shift+V"))
            acts = menu.actions()

            def _is_paste(a):
                return (a.objectName() == "edit-paste"
                        or a.shortcut() == QKeySequence(QKeySequence.StandardKey.Paste))

            idx = next((i for i, a in enumerate(acts) if _is_paste(a)), None)
            if idx is not None and idx + 1 < len(acts):
                menu.insertAction(acts[idx + 1], plain)   # just after standard Paste
            else:
                menu.addAction(plain)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def _anchor_at_event(self, event):
        return self.anchorAt(event.position().toPoint())

    def _text_start(self, block) -> int:
        """Position where a line's editable TEXT begins — past the "☐ " marker on
        a checklist line. The box is a real character, so without this it lands in
        selections and gets restyled with the text (a monospaced box renders
        smaller). Treat it like a list marker: never part of the text."""
        start = self._check_text_start(block)
        return block.position() if start is None else start

    def select_block_text(self, block):
        """Select a paragraph's TEXT only, excluding the trailing paragraph
        separator (so the caret stays on that line) and any checklist marker. Qt's
        own triple-click selects the block WITH its newline, which drops the caret
        onto the next line and makes per-line actions (code block, checklist)
        spill onto it."""
        c = self.textCursor()
        c.setPosition(self._text_start(block))
        c.setPosition(block.position() + max(0, block.length() - 1),
                      QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(c)

    def open_link(self, href: str):
        """Open a clicked link. A local file/folder that no longer exists
        (renamed, moved, deleted) gets a message instead: xdg-open fails on it
        (exit code 4) with its output silenced, so the click looked dead."""
        if href.lower().startswith("www."):     # saved without a scheme (K-190)
            href = "http://" + href
        url = QUrl(href)
        if url.isLocalFile() and not os.path.exists(url.toLocalFile()):
            QMessageBox.warning(self.window(), tr("File not found"),
                                tr("This file or folder no longer exists:")
                                + "\n" + url.toLocalFile())
            return
        _open_url(href)

    def inputMethodEvent(self, event):
        # IME input (e.g. č/ć composed via IBus) bypasses keyPressEvent, so the
        # checked-row lock has to be enforced here too.
        if (not self.isReadOnly() and (event.commitString() or event.preeditString())
                and self.touches_locked_check()):
            event.accept()
            return
        if _OBJECT_CHAR in event.commitString():      # not a letter (K-185)
            event.setCommitString(event.commitString().replace(_OBJECT_CHAR, ""),
                                  event.replacementStart(), event.replacementLength())
        # …and like a key, never into or onto a link (K-145). Not on IBus's
        # empty focus-in event: it inserts nothing, so the caret stays put.
        # Not mid-composition either: where it goes was settled when it began.
        # Over a selection holding part of a link, the whole link goes (K-152).
        brings_text = not self.isReadOnly() and bool(event.commitString() or event.preeditString())
        if brings_text:
            self._snap_selection_to_links()
            self._keep_code_ink(self.currentCharFormat())     # as a key does (O-95)
        cur = self.textCursor()
        if brings_text and not cur.hasSelection() and not self._composing():
            self._step_out_of_link(cur)
        # …and like a key typed over a selection: the letter takes the
        # selection's format (K-151 — Qt's input method took the char BEFORE
        # it: č over a bold word came out plain), never a link's (K-152), and
        # a selection over lines refits the list's marker room in the same
        # Ctrl+Z (K-147). Qt takes the selection out on the FIRST event that
        # brings text — a composing input method's preedit (dead key,
        # Compose, Ctrl+Shift+U) too; the commit then comes with none (K-149).
        if brings_text and cur.hasSelection():
            spans = self._selection_spans_lines()
            step = self._undo_anchor()
            step.beginEditBlock()
            self._replace_selection_for_typing()
            super().inputMethodEvent(event)
            if spans:
                self._apply_check_margins()
            step.endEditBlock()
            return
        super().inputMethodEvent(event)

    @staticmethod
    def _inserts_text(event) -> bool:
        """Does this key type text? Qt's own rule (QInputControl::
        isAcceptableInput): printable text, and not with Ctrl / Ctrl+Shift —
        Ctrl+Z can carry the text "z" (QTest does) and is a shortcut."""
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if mods in (Qt.KeyboardModifier.ControlModifier,
                    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            return False
        return bool(event.text()) and event.text().isprintable()

    def _composing(self) -> bool:
        """Is an input method composing at the caret (an underlined preedit)?"""
        layout = self.textCursor().block().layout()
        return layout is not None and bool(layout.preeditAreaText())

    def typed_format_at(self, cursor):
        """The format text put at `cursor` comes in: over a selection its FIRST
        character's (first_selected), else the typing format. Only empty cells
        selected: the cell's own — their mark, selected, is the cell beside."""
        if not cursor.hasSelection():
            return cursor.charFormat()
        s = self.first_selected(cursor)
        probe = QTextCursor(self.document())
        probe.setPosition(s)
        if self.document().characterAt(s) not in ("\ufdd0", "\ufdd1"):
            probe.setPosition(s + 1, QTextCursor.MoveMode.KeepAnchor)
        return probe.charFormat()

    def _replace_selection_for_typing(self):
        """Typing over a selection, by key or input method: the selection goes
        and what is typed takes the format of its FIRST character — Qt's key
        path does that; its input method path took the character BEFORE the
        selection (K-151). Never a link's, nor a checklist box's: what is typed
        is text, not a new link to the old address (K-152). The selection never
        holds part of a link (_snap_selection_to_links): a link goes whole."""
        cur = self.textCursor()
        fmt = self.typed_format_at(cur)
        if fmt.isAnchor():
            fmt = self._unlinked(fmt)
        cur.removeSelectedText()
        self.setTextCursor(cur)
        self.setCurrentCharFormat(fmt)
        # The font is the note's, as for everything typed: it was for the second
        # letter on, only the first came in the selection's (review 2026-12 K-264).
        self._sync_typing_font_to_caret()

    def _selection_spans_lines(self) -> bool:
        """Does the selection reach past one line? Replacing it can take a
        list's biggest item, whose marker room (K-15) then has to shrink."""
        cur = self.textCursor()
        doc = self.document()
        return (cur.hasSelection()
                and doc.findBlock(cur.selectionStart()) != doc.findBlock(cur.selectionEnd()))

    def _drop_on_locked(self, event) -> bool:
        p = self.cursorForPosition(event.position().toPoint()).position()
        return self._is_locked_block(self.document().findBlock(p))

    def dragMoveEvent(self, event):
        # Hovering a drag over a checked row: no drop there (no-drop cursor, and
        # clear Qt's drop-caret feedback instead of drawing it inside the row).
        if not self.isReadOnly() and self._drop_on_locked(event):
            super().dragLeaveEvent(QDragLeaveEvent())
            event.ignore()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        # Belt and braces for dragMoveEvent: Qt REMOVES a moved selection before
        # inserting it, so a refused insert must be caught before that.
        if not self.isReadOnly() and self._drop_on_locked(event):
            super().dragLeaveEvent(QDragLeaveEvent())
            event.ignore()
            return
        super().dropEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dbl_ms = time.monotonic() * 1000.0
            self._dbl_pos = event.position().toPoint()
        super().mouseDoubleClickEvent(event)
        # A word in a link: the link (K-152). Qt re-takes the word on each
        # move of a double-click drag, so that drag snaps from Qt's anchor.
        self._sel_origin = None
        self._dbl_word = None
        if event.button() == Qt.MouseButton.LeftButton:
            self._cut_word_at_links(event.position().toPoint())
        self._snap_selection_to_links()

    def _cut_word_at_links(self, pt):
        """For a double-click a link's edge is a word's edge, both ways. Qt
        takes "abhttps" in "ab" + link typed up to it as one word: a
        double-click on "ab" spread over the whole link (GNOME report
        2026-12-09), one ON the link took "ab" with it (K-153). Remembers
        Qt's word and ours (_dbl_word) for the drag that may follow."""
        cur = self.textCursor()
        if not cur.hasSelection():
            return
        s, e = cur.selectionStart(), cur.selectionEnd()
        h = min(max(self.cursorForPosition(pt).position(), s), e)
        href = self.anchorAt(pt)
        if href and href != CHECK_HREF:          # on a link: exactly the link
            run = (self._link_run(h) if self._href_right(h) == href
                   else self._link_run(h - 1))
            if run is None:
                return
            lo, hi = run
        else:
            lo = h
            while lo > s and not self._href_right(lo - 1):
                lo -= 1
            hi = h
            while hi < e and not self._href_right(hi):
                hi += 1
            if lo == hi:
                return
        self._dbl_word = (s, e, lo, hi)
        if (lo, hi) != (s, e):
            c = QTextCursor(cur)
            c.setPosition(lo)
            c.setPosition(hi, QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(c)

    def _keep_double_click_word(self, pt):
        """A drag after a double-click, done here instead of by Qt. Qt
        re-takes ITS word ("abhttps") on every move — its anchor inside the
        link, so the link rule took the link even on a drag away from it
        (K-153) — and its word-wise drag ignores moves past the line end and
        over a word stops at the word's NEARER edge: the result was wherever
        the last move on text happened to land, so a fast hand rarely reached
        the line end (GNOME report 2026-12-10). The drag grows from OUR word
        to the whole word under the pointer (_drag_word_edge); on our word,
        just the word."""
        _, _, lo, hi = self._dbl_word
        h = self.cursorForPosition(pt).position()
        # At a link's edge the word's own end is also the next word's start:
        # the letter under the pointer says whether it has left the word (K-155).
        if h == hi and self._link_edge(h) and not self._left_of_edge(h, pt):
            na, np_ = lo, self._drag_word_edge(h, True, pt)
        elif h == lo and self._link_edge(h) and self._left_of_edge(h, pt):
            na, np_ = hi, self._drag_word_edge(h, False, pt)
        elif lo <= h <= hi:              # still on the word (a hand wobbles)
            na, np_ = lo, hi
        elif h > hi:
            na, np_ = lo, self._drag_word_edge(h, True, pt)
        else:
            na, np_ = hi, self._drag_word_edge(h, False, pt)
        cur = self.textCursor()
        if (cur.anchor(), cur.position()) != (na, np_):
            c = QTextCursor(cur)
            c.setPosition(na)
            c.setPosition(np_, QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(c)
        self._snap_selection_to_links()

    def _drag_word_edge(self, h, forward, at=None):
        """Where a double-click drag that reached position h ends: the far
        edge of the word there — a link whole, a word glued to a link only
        up to the link (as the double-click itself, _cut_word_at_links). Past
        a line's end Qt puts h before the line's last space, so it stays.

        At a link's edge h lies between two letters of two words ("b|https"):
        the pointer (`at`) says which one it is ON. Still on the letter the drag
        comes from, that word ends at h — the link waited for the pointer half
        a letter early (K-155). Between plain words a space takes that half."""
        c = QTextCursor(self.document())
        c.setPosition(h)
        if at is not None and self._link_edge(h) and \
                forward == self._left_of_edge(h, at):
            return h
        # not across a line's edge: its separator may carry a link's href
        if forward and not c.atBlockEnd() and self._href_right(h):
            return self._link_run(h)[1]
        if not forward and not c.atBlockStart() and self._href_right(h - 1):
            return self._link_run(h - 1)[0]
        c.movePosition(QTextCursor.MoveOperation.EndOfWord if forward
                       else QTextCursor.MoveOperation.StartOfWord)
        to = c.position()
        if forward:
            while h < to and not self._href_right(h):
                h += 1
        else:
            while h > to and not self._href_right(h - 1):
                h -= 1
        return h

    def _link_edge(self, h) -> bool:
        """Is h, inside a line, the edge of a link — a link on one side only,
        or two different links meeting?"""
        c = QTextCursor(self.document())
        c.setPosition(h)
        return (not c.atBlockStart() and not c.atBlockEnd()
                and self._href_right(h - 1) != self._href_right(h))

    def _left_of_edge(self, h, pt) -> bool:
        """Is viewport point pt over the letter BEFORE position h? Measured on
        THAT letter's visual line: where the line soft-wraps at h, h's caret
        (cursorRect) is the next line's start, and a pointer still on the
        first line's last letter read as past the edge (K-156). The edge x
        comes from the layout (QTextLine.cursorToX), as _inline_runs does."""
        b = self.document().findBlock(h)
        lay = b.layout()
        rel = h - b.position()
        line = lay.lineForTextPosition(rel - 1)
        if not line.isValid():
            return pt.x() < self._caret_rect(h).x()
        if (lay.lineForTextPosition(rel).lineNumber() != line.lineNumber()
                and pt.y() > self._caret_rect(h - 1).bottom()):
            return False                 # wraps at h, pointer on the next line
        left = lay.position().x()
        if table_cell(b) is not None:    # there it is the cell's own (K-216, as K-212)
            left = self.document().documentLayout().blockBoundingRect(b).x()
        return pt.x() < left - self.horizontalScrollBar().value() + line.cursorToX(rel)[0]

    def mousePressEvent(self, event):
        # Remember where a left press began so the release can tell a click from
        # a drag — links open / boxes toggle only on a clean click. A press that
        # lands on a checkbox also primes a possible drag-reorder of that line.
        self._remember_edit_caret()
        left = (event.button() == Qt.MouseButton.LeftButton)
        self._locked_drag = False
        # Triple-click (a left press right after a double-click, same spot) → select
        # just the line's text, so the caret stays put and per-line toggles don't
        # reach the line below. Handled globally here, not per feature.
        if (left and not self.isReadOnly()
                and (time.monotonic() * 1000.0 - self._dbl_ms) <= QApplication.doubleClickInterval()
                and (event.position().toPoint() - self._dbl_pos).manhattanLength() <= 4):
            self._dbl_ms = 0.0
            self._press_pos = None
            self._drag_block = None
            self._dragging = False
            self.select_block_text(self.cursorForPosition(event.position().toPoint()).block())
            self._sel_origin = self._dbl_word = None
            return
        self._press_pos = event.position().toPoint() if left else None
        self._dbl_word = None
        pre = self.textCursor()
        pre_sel = (pre.selectionStart(), pre.selectionEnd()) if pre.hasSelection() else None
        pre_hit = self.cursorForPosition(event.position().toPoint()).position()
        self._drag_block = None
        self._dragging = False
        if left and not self.isReadOnly():
            pt = event.position().toPoint()
            # A press inside a selection that touches a checked row would start
            # a text drag (a MOVE takes the text out of the locked row).
            cur = self.textCursor()
            hit = self.cursorForPosition(pt).position()
            self._locked_drag = (cur.hasSelection()
                                 and cur.selectionStart() <= hit < cur.selectionEnd()
                                 and self.touches_locked_check(cur))
            if self.anchorAt(pt) == CHECK_HREF:
                self._drag_block = self.cursorForPosition(pt).block().blockNumber()
        super().mousePressEvent(event)
        # Where this selection begins (Shift+click: the old anchor) — a drag
        # spreads from here over a whole link (K-152). None after a press inside
        # a selection: Qt may start a text DRAG from it, and after the drop an
        # origin from here would re-select the wrong text.
        self._sel_origin = None
        c = self.textCursor()
        drag_from_sel = (c.hasSelection() and pre_sel is not None
                         and pre_sel[0] <= pre_hit <= pre_sel[1]
                         and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if left and not drag_from_sel:
            self._sel_origin = c.anchor() if c.hasSelection() else c.position()
            self._snap_selection_to_links(origin=self._sel_origin)

    def mouseReleaseEvent(self, event):
        was_drag = self._dragging
        src = self._drag_block
        super().mouseReleaseEvent(event)
        if was_drag and src is not None and event.button() == Qt.MouseButton.LeftButton:
            a, b = self._drag_span if self._drag_span is not None else (src, src)
            ins, _ = self._drop_boundary(event.position().toPoint().y())
            if self._drag_overlay is not None:
                self._drag_overlay.finish()
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
            self._reset_drag()
            self.move_range(a, b, ins, keep_cursor=True)   # whole subtree as a unit
            return
        if (event.button() == Qt.MouseButton.LeftButton
                and self._press_pos is not None
                and not self.textCursor().hasSelection()):
            pos = event.position().toPoint()
            if (pos - self._press_pos).manhattanLength() <= 4:
                href = self.anchorAt(pos)
                if href == CHECK_HREF:
                    # A locked note (read-only) freezes its boxes too, as it
                    # does the ☑ button and a row drag (review 2026-11 O-9).
                    if not self.isReadOnly():
                        block = self.cursorForPosition(pos).block()
                        self.toggle_checkbox(block.position())
                elif href:
                    self.open_link(href)
        if event.button() == Qt.MouseButton.LeftButton:
            self._keep_mouse_selection_off_box()
        self._reset_drag()

    def _keep_mouse_selection_off_box(self):
        """A mouse selection that ENDS on the next checklist row's "☐ " never
        leaves the box half-taken — what's highlighted is what goes (review
        2026-11 K-44). Released left of the box / over its left half (the box
        isn't highlighted): end at the end of the line above, so the line break
        and the row stay; typing over it gave "☐ X☐ mlijeko" (rows merged, a
        box mid-line, X in the box's format) and Delete "☐ ☐ mlijeko". Over
        its right half (highlighted): take the box and its space, so the rows
        join cleanly. A selection that STARTS on a box is left alone — whole
        rows still copy with their box. The keyboard side is K-27."""
        cur = self.textCursor()
        if not cur.hasSelection():
            return
        s, e = cur.selectionStart(), cur.selectionEnd()
        block = self.document().findBlock(e)
        text_start = self._check_text_start(block)
        if text_start is None or e >= text_start or s >= block.position():
            return
        new_e = block.position() - 1 if e == block.position() else text_start
        c = QTextCursor(cur)
        if cur.position() == e:                  # dragged downwards
            c.setPosition(cur.anchor())
            c.setPosition(new_e, QTextCursor.MoveMode.KeepAnchor)
        else:                                    # the end is the anchor
            c.setPosition(new_e)
            c.setPosition(cur.position(), QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(c)

    def mouseMoveEvent(self, event):
        if self._drag_block is None:      # not dragging a checklist row
            self._update_copy_btn(event.position().toPoint())
        # Drag-reorder: once a press that started on a box moves far enough, take
        # over as a line drag (suppressing text selection) until release, showing
        # the ghost row + insertion line.
        if self._drag_block is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            y = event.position().toPoint().y()
            if (not self._dragging and self._press_pos is not None
                    and (event.position().toPoint() - self._press_pos).manhattanLength() > 6):
                self._dragging = True
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                self._begin_drag_visual()
            if self._dragging:
                self._update_drag_visual(y)
                return
        # Otherwise show the hand cursor over a link/box so it reads as clickable.
        # Measured on real GNOME (temporary instrumentation, since removed): this
        # handler costs ~0.1ms and the shape flips in the same move event the
        # pointer enters the link — nothing overrides it, so no throttling or
        # reordering is warranted here.
        href = self._anchor_at_event(event)
        if href == CHECK_HREF and self.isReadOnly():
            href = ""                     # a locked note's box doesn't click (O-9)
        on_link = bool(href)
        self.viewport().setCursor(
            Qt.CursorShape.PointingHandCursor if on_link else Qt.CursorShape.IBeamCursor)
        # Show where the link actually GOES. A link pasted from a web page can
        # carry any href behind any text ("banka.hr" pointing elsewhere), and
        # nothing in the note revealed the real destination before the click.
        # The checkbox glyph is an anchor too — it is not a link, so no tooltip.
        # Always as text: an address that looks like HTML was drawn as HTML, which
        # hid it and read the files it points to (review 2026-12 K-183).
        tip = href if on_link and href != CHECK_HREF else ""
        if "<" in tip or "&lt;" in tip:
            tip = f"<span>{html.escape(tip)}</span>"
        self.viewport().setToolTip(tip)
        if self._locked_drag and (event.buttons() & Qt.MouseButton.LeftButton):
            return   # no text drag out of a checked row (see mousePressEvent)
        super().mouseMoveEvent(event)
        if event.buttons() & Qt.MouseButton.LeftButton:
            if self._dbl_word is not None:      # a double-click's drag (K-153)
                self._keep_double_click_word(event.position().toPoint())
            else:
                self._snap_selection_to_links(origin=self._sel_origin)

    def leaveEvent(self, event):
        if self._copy_btn is not None:
            self._copy_btn.hide()
        self._copy_region = None
        super().leaveEvent(event)

    # ── Copy-code-block hover overlay ───────────────────────────────────────────
    @staticmethod
    def _copy_icon():
        return _make_lock_icon(_SVG_COPY, 15, fill="#ffffff") if _HAS_SVG else QIcon()

    def _ensure_copy_btn(self):
        if self._copy_btn is None:
            b = QPushButton(self.viewport())
            # NoFocus like every other note button (StickyNote.__init__ sets it
            # once, before this lazy button exists): a click took the focus — the
            # caret left the text and Space re-copied (review 2026-11 K-79).
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setToolTip(tr("Copy"))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            # Fixed size so the box doesn't change width between the icon and the
            # "✓" flash — otherwise a reposition on the next mouse move made the
            # button jump sideways over the code overlay.
            b.setFixedSize(26, 22)
            b.setStyleSheet(
                "QPushButton { background: rgba(0,0,0,0.55); color: #fff; border: none;"
                " border-radius: 4px; font-size: 12px; }"
                "QPushButton:hover { background: rgba(0,0,0,0.72); }")
            if _HAS_SVG:
                b.setIcon(self._copy_icon()); b.setIconSize(QSize(15, 15))
            else:
                b.setText(tr("Copy"))
            b.clicked.connect(self._copy_current_region)
            b.hide()
            self._copy_btn = b
            # PARENTED TO THE BUTTON on purpose. An unparented
            # QTimer.singleShot(1000, …) kept firing after the note was gone
            # (copy a code block, then Ctrl+W within the second) and blew up on
            # the deleted QPushButton. As a child of the button this timer is
            # destroyed with it, so the restore can never outlive its target.
            # One reused timer, not one per click — repeated copies would
            # otherwise pile up child timers on the button.
            self._copy_flash = QTimer(b)
            self._copy_flash.setSingleShot(True)
            self._copy_flash.timeout.connect(self._restore_copy_btn)
        return self._copy_btn

    def _restore_copy_btn(self):
        """Undo the brief "copied" flash — put the copy icon back."""
        self._copy_btn.setText("")
        if _HAS_SVG:
            self._copy_btn.setIcon(self._copy_icon())

    def _update_copy_btn(self, viewport_pos):
        """Show + position the copy button when the pointer is over a code block."""
        blk = self.cursorForPosition(viewport_pos).block()
        scroll = self.verticalScrollBar().value()
        layout = self.document().documentLayout()
        # cursorForPosition clamps to the last block for anything below the text,
        # so ignore hovers that fall below the block's actual bottom (e.g. empty
        # space under the last line when that line is code).
        below = viewport_pos.y() > int(layout.blockBoundingRect(blk).bottom()) - scroll
        if below or not (self._is_code_block(blk) and not self.isReadOnly()):
            if self._copy_btn is not None:
                self._copy_btn.hide()
            self._copy_region = None
            return
        self._copy_region = self.code_region_at(blk)
        btn = self._ensure_copy_btn()
        box = self._code_region_rect(*self._copy_region)   # same rect the box is painted at
        x = int(box.right()) - btn.width() - 6             # inside the box, top-right
        top = max(int(box.top()), 0) + 4                   # 0: the box starts above the view
        btn.move(max(0, x), top)
        btn.show(); btn.raise_()

    def _hide_copy_btn(self, *args):
        """Hide the copy button (on scroll or when leaving) rather than tracking
        it — it reappears when the pointer next moves over a code block."""
        if self._copy_btn is not None:
            self._copy_btn.hide()
        self._copy_region = None

    def _copy_current_region(self):
        if self._copy_region is None:
            return
        QApplication.clipboard().setText(self.code_region_text(*self._copy_region))
        btn = self._ensure_copy_btn()
        btn.setIcon(QIcon()); btn.setText("✓")     # brief "copied" flash
        self._copy_flash.start(1000)

    # ── Rounded code-block box ───────────────────────────────────────────────────
    def paintEvent(self, event):
        """Draw each code block's box as a ROUNDED rect behind the text, then let
        the base class paint the (transparent-backed) text on top. Qt paints block
        backgrounds as plain rectangles, so the visible box is drawn here instead;
        the block keeps a transparent background purely as the code marker."""
        self._paint_code_boxes()
        super().paintEvent(event)

    def _code_region_rect(self, first, last):
        """Viewport-coordinate rect of the code box for blocks [first..last].
        Computed from cursorRect (which already accounts for the QSS padding and
        scroll) so it maps correctly on both sides — a document-coordinate rect
        was off by the padding on the right. Symmetric about the text column, so
        the box has equal left/right breathing room from the note edges; the
        block's own L/R margins inset the text inside it."""
        doc = self.document()
        in_cell = code_box_in_cell(doc.findBlockByNumber(first), doc.findBlockByNumber(last))
        if in_cell is not None:
            return in_cell.translated(-self.horizontalScrollBar().value(),
                                      -self.verticalScrollBar().value())
        c1 = QTextCursor(doc.findBlockByNumber(first))          # start of first line
        c2 = QTextCursor(doc.findBlockByNumber(last))
        c2.movePosition(QTextCursor.MoveOperation.EndOfBlock)   # end of last line
        r1 = self.cursorRect(c1)
        r2 = self.cursorRect(c2)
        inset = r1.left() - CODE_BLOCK_MARGIN                   # text col left → box left
        # Hug the code LINE box (which sits tight around the glyphs — leading is
        # ~0.1px) with equal padding top and bottom. Because the code line is
        # centred between its neighbours (equal reserved margins), equal padding
        # here makes the OUTER gaps to the lines above/below equal too, and an
        # empty line's caret is padded evenly. Integer edges → no sub-pixel drift.
        # Never overhang the NOTE's top or bottom: a first-row region sits at the
        # document margin (4px) and Qt IGNORES a first block's top margin (and a
        # last one's bottom margin), so the PAD_Y overhang would clip the rounded
        # ends into square corners. Costs a few px of padding for those two cases.
        # The note's edges, not the viewport's: clamped to that, a scrolled box
        # got a rounded top in the middle of the code, and the PNG, put together
        # from viewport-high strips, one per strip (review 2026-12 K-276).
        bar = self.verticalScrollBar()
        top = max(round(r1.top()) - CODE_BLOCK_PAD_Y, -bar.value())
        bottom = min(round(r2.bottom()) + CODE_BLOCK_PAD_Y,
                     self.viewport().height() + bar.maximum() - bar.value())
        return QRectF(inset, top,
                      self.viewport().width() - 2 * inset, bottom - top)

    def _visible_blocks(self):
        """(first, last) line that may show in the viewport — painting looks at
        these only. It walked the whole note on every repaint: ~140 ms a key in a
        note of a million characters, 20 s for a PNG of 4000 lines (review
        2026-12 O-149). One line more on each side, because a code box is drawn
        past its line's edge.

        In a table the order of the text is not the order down the page (the next
        cell starts at the top again), so a table that shows counts as a whole;
        beside a floating frame neither is, so then it is every line."""
        doc = self.document()
        first, last = doc.begin(), doc.lastBlock()
        if any(f.frameFormat().position() != QTextFrameFormat.Position.InFlow
               for f in doc.rootFrame().childFrames()):
            return first, last

        def outermost(block):
            """The outermost frame (table) `block` stands in; None in plain text."""
            frame, out = QTextCursor(block).currentFrame(), None
            while frame is not None and frame.parentFrame() is not None:
                frame, out = frame.parentFrame(), frame
            return out

        def whole(block, edge):
            frame = outermost(block)
            return block if frame is None else doc.findBlock(edge(frame))
        bottom = self.viewport().height()
        a = whole(self.cursorForPosition(QPoint(0, 0)).block(), QTextFrame.firstPosition)
        z = whole(self.cursorForPosition(QPoint(0, bottom)).block(), QTextFrame.lastPosition)
        if a.previous().isValid():
            first = whole(a.previous(), QTextFrame.firstPosition)
        if z.next().isValid():
            last = whole(z.next(), QTextFrame.lastPosition)
        return first, last

    def _paint_code_boxes(self):
        doc = self.document()
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        # Follow the note's background opacity so the box is as see-through as the
        # paper (not an opaque rectangle floating on a translucent note).
        fill = QColor(self.code_bg_color); fill.setAlpha(self.paper_alpha)
        painter.setBrush(fill)
        top, end = self._visible_blocks()
        b = top
        while b.isValid() and b.blockNumber() <= end.blockNumber():
            if self._is_code_block(b):
                first, last = self.code_region_at(b)      # the whole box, also above the view
                painter.drawRoundedRect(self._code_region_rect(first, last),
                                        CODE_BLOCK_RADIUS, CODE_BLOCK_RADIUS)
                b = doc.findBlockByNumber(last).next()
                continue
            b = b.next()
        # Inline-code chips: rounded, padded, same opacity scaling. Painted after
        # the boxes so a chip INSIDE a code block lands on top of its box — and
        # uses a colour derived from that box (code_inline_bg_color): the paper
        # tint vanished on a light note's dark box and lifted a dark note's panel
        # under the light code text.
        def scaled(c):
            c = QColor(c); c.setAlpha(c.alpha() * self.paper_alpha // 255); return c
        on_paper, in_block = scaled(self.inline_bg_color), scaled(self.code_inline_bg_color)
        for rect, in_code in self._inline_runs(top, end):
            painter.setBrush(in_block if in_code else on_paper)
            painter.drawRoundedRect(rect, CODE_INLINE_RADIUS, CODE_INLINE_RADIUS)
        painter.end()

    def _inline_run_rects(self):
        """Chip rects only — see _inline_runs."""
        return [rect for rect, _ in self._inline_runs()]

    def _inline_runs(self, first=None, end=None):
        """(rect, in_code_block) for every inline-code run in the lines first..end
        (without them: the whole note), one rect per visual line the run occupies
        (a run wraps rarely, but then each line segment gets its own chip). Each chip extends exactly CODE_INLINE_PAD_X past the edge
        glyphs' INK, so every chip shows the same padding whatever letters sit at
        its edges.

        Positions come straight from the text layout (QTextLine.cursorToX, which
        is fractional), NOT from cursorRect(): cursorRect returns an INTEGER rect,
        while with slight hinting (GNOME's default) glyphs are drawn at fractional
        x. Building the chip from the truncated caret put its edge 0-1px off the
        real glyph, a different amount per position, so the same letter showed
        ~1px of padding in one chip and none in another. The edges stay fractional
        for the same reason (rounding would reintroduce that error); both the chip
        and the glyphs are antialiased at the same sub-pixel offset."""
        doc = self.document()
        hscroll = self.horizontalScrollBar().value()
        out = []
        b = first or doc.begin()
        stop = (end or doc.lastBlock()).blockNumber()
        while b.isValid() and b.blockNumber() <= stop:
            layout = b.layout()
            bstart = b.position()
            lx = layout.position().x() - hscroll        # layout x -> viewport x
            in_code = self._is_code_block(b)
            # Merge ADJACENT inline fragments into one run. Qt starts a new
            # fragment wherever the char format differs at all — e.g. text pasted
            # into a span vs text typed in it, or a bold word inside it. One chip
            # per fragment put two rounded chips edge to edge: notches top and
            # bottom where the corners met, an overlap in the middle.
            runs = []
            it = b.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid() and self._is_inline_code(frag.charFormat()):
                    fs, fe = frag.position(), frag.position() + frag.length()
                    if runs and runs[-1][1] == fs:
                        runs[-1][1] = fe
                    else:
                        runs.append([fs, fe])
                it += 1
            if runs and table_cell(b) is not None:
                # In a table the line's position is the cell's own (K-212).
                lx = doc.documentLayout().blockBoundingRect(b).x() - hscroll
            for s, e in runs:
                pos = s
                while pos < e:
                    ln = layout.lineForTextPosition(pos - bstart)
                    if not ln.isValid():
                        break
                    seg_end = min(e, bstart + ln.textStart() + ln.textLength())
                    if seg_end <= pos:
                        break
                    r1 = self._caret_rect(pos)               # vertical extent only
                    # Both edges ON this visual line: also correct when the run
                    # wraps (cursorRect(seg_end) would jump to the next line).
                    x0 = lx + ln.cursorToX(pos - bstart)[0]
                    x1 = lx + ln.cursorToX(seg_end - bstart)[0]
                    # Ink edges = advance box minus the side bearing. A space has
                    # no ink (Qt reports rightBearing ~ its whole advance), so
                    # using its bearing ended the chip BEFORE a trailing space —
                    # the space typed in inline mode looked un-chipped until the
                    # next letter. Whitespace counts as its full advance box.
                    # Bearings from each EDGE char's own font: a merged run
                    # can mix fragments (e.g. a bold edge letter).
                    c0 = doc.characterAt(pos)
                    c1 = doc.characterAt(seg_end - 1)
                    ink_left = x0 + (0.0 if c0.isspace() else self._char_metrics(pos).leftBearing(c0))
                    ink_right = x1 - (0.0 if c1.isspace() else self._char_metrics(seg_end - 1).rightBearing(c1))
                    left = ink_left - CODE_INLINE_PAD_X
                    right = ink_right + CODE_INLINE_PAD_X
                    out.append((QRectF(left, r1.top(), right - left, r1.height()), in_code))
                    pos = seg_end
            b = b.next()
        return out

    def _char_metrics(self, pos):
        """Font metrics of the character AT `pos` (its own char format)."""
        c = QTextCursor(self.document()); c.setPosition(pos)
        c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
        return QFontMetricsF(c.charFormat().font())

    def _caret_rect(self, pos):
        c = QTextCursor(self.document()); c.setPosition(pos)
        return self.cursorRect(c)

    # ── Inline checklist ────────────────────────────────────────────────────────
    def _box_format(self, base=None):
        """Char format for the box glyph: a neutral (note-coloured, not blue)
        anchor carrying the sentinel href so clicks toggle it. Based on `base`
        when given so the box inherits the line's font size/family."""
        fmt = QTextCharFormat(base) if base is not None else QTextCharFormat()
        fmt.setAnchor(True)
        fmt.setAnchorHref(CHECK_HREF)
        fmt.setForeground(QColor(self.checkbox_text_color))
        fmt.setFontUnderline(False)
        fmt.setFontStrikeOut(False)
        return fmt

    def _plain_format(self, base=None):
        """Char format for non-box characters on a checklist line (the space and
        typed text): explicitly not an anchor, normal colour, no strikethrough."""
        fmt = QTextCharFormat(base) if base is not None else QTextCharFormat()
        fmt.setAnchor(False)
        fmt.setAnchorHref("")
        fmt.setFontUnderline(False)
        fmt.setFontStrikeOut(False)
        fmt.setForeground(QColor(self.checkbox_text_color))
        return fmt

    # ── checklist tree (implicit from indent levels) ────────────────────────────
    @staticmethod
    def _is_check_line(text: str) -> bool:
        return text[:1] in (CHECK_EMPTY, CHECK_DONE)

    @staticmethod
    def _box_len(text: str) -> int:
        """Characters the box takes at a checklist line's start: "☐" and its
        space (CHECK_SPACE; a plain one in a note not yet converted) — or a
        bare "☐" when its space is gone."""
        return 2 if text[1:2] in (" ", CHECK_SPACE) else 1

    def _check_indent(self, bn: int):
        """Indent level of block bn if it is a checklist line, else None — a
        non-checklist line acts as a separator that breaks parent/child chains."""
        b = self.document().findBlockByNumber(bn)
        if not b.isValid() or not self._is_check_line(b.text()):
            return None
        return QTextCursor(b).blockFormat().indent()

    def _table_edge_above(self, bn: int) -> bool:
        """Does a table begin or end, or another cell begin, between line bn and
        the line above it? Such lines are no neighbours: a row's sub-items end
        there, and the "line break" between them is the table's own mark — taken
        out, it takes the table or both cells along (review 2026-12 K-214)."""
        pos = self.document().findBlockByNumber(bn).position()
        return pos > 0 and self.document().characterAt(pos - 1) in ("\ufdd0", "\ufdd1")

    def _word_delete_at_table_edge(self, event) -> bool:
        """Ctrl+Delete / Ctrl+Backspace with no letter left before a table's
        edge: Qt's "next word" is across it, and the delete took the whole table
        or emptied both cells (review 2026-12 K-217). Like plain Delete and
        Backspace there: nothing happens."""
        cur = self.textCursor()
        if cur.hasSelection():
            return False
        bn = cur.blockNumber()
        if event.matches(QKeySequence.StandardKey.DeleteStartOfWord):
            return cur.atBlockStart() and self._table_edge_above(bn)
        return (event.matches(QKeySequence.StandardKey.DeleteEndOfWord) and cur.atBlockEnd()
                and cur.block().next().isValid() and self._table_edge_above(bn + 1))

    def _word_delete_at_link(self, event) -> bool:
        """Ctrl+Backspace / Ctrl+Delete whose "word" (Qt's) reaches into a link:
        a link is one piece (K-152) and its edge is a word's edge (K-153), but
        Qt left "foo " of the link "foo bar" (review 2026-12 K-220). With only
        spaces between the caret and the link, the link is the word: it goes
        whole. Else only what stands between them goes."""
        back = event.matches(QKeySequence.StandardKey.DeleteStartOfWord)
        cur = self.textCursor()
        if cur.hasSelection() or not (
                back or event.matches(QKeySequence.StandardKey.DeleteEndOfWord)):
            return False
        pos = cur.position()
        word = QTextCursor(cur)
        word.movePosition(QTextCursor.MoveOperation.PreviousWord if back
                          else QTextCursor.MoveOperation.NextWord,
                          QTextCursor.MoveMode.KeepAnchor)
        reach = (range(pos - 1, word.position() - 1, -1) if back
                 else range(pos, word.position()))
        run = next((r for r in map(self._link_run, reach) if r), None)
        if run is None:
            return False
        edge, far = (run[1], run[0]) if back else run
        word.setPosition(pos)
        word.setPosition(edge, QTextCursor.MoveMode.KeepAnchor)
        if not word.selectedText().strip():
            edge = far
        self._delete_run((min(pos, edge), max(pos, edge)))
        return True

    def _indent_above(self, bn: int):
        """_check_indent of the line right above bn; None across a table's edge."""
        return None if self._table_edge_above(bn) else self._check_indent(bn - 1)

    def _descendants(self, bn: int):
        """Block numbers in the subtree under bn: the following contiguous
        checklist lines whose indent is greater than bn's."""
        base = self._check_indent(bn)
        if base is None:
            return []
        out, n, total = [], bn + 1, self.document().blockCount()
        while n < total:
            ind = self._check_indent(n)
            if ind is None or ind <= base or self._table_edge_above(n):
                break
            out.append(n)
            n += 1
        return out

    def _parent_of(self, bn: int):
        """Nearest preceding checklist line with a smaller indent, or None if a
        separator (non-checklist line) or the document start comes first."""
        base = self._check_indent(bn)
        if base is None:
            return None
        n = bn - 1
        while n >= 0:
            ind = self._indent_above(n + 1)
            if ind is None:
                return None
            if ind < base:
                return n
            n -= 1
        return None

    def _is_done(self, bn: int) -> bool:
        b = self.document().findBlockByNumber(bn)
        return b.isValid() and b.text()[:1] == CHECK_DONE

    def _apply_check(self, bn: int, checked: bool):
        """Set one checklist line to checked/unchecked (glyph + strike/dim),
        idempotent so re-applying the same state is a no-op."""
        doc = self.document()
        block = doc.findBlockByNumber(bn)
        if not block.isValid() or not self._is_check_line(block.text()):
            return
        text = block.text()
        if (text[0] == CHECK_DONE) == checked:
            return
        start = block.position()
        probe = QTextCursor(doc)
        probe.setPosition(start)
        probe.movePosition(QTextCursor.MoveOperation.NextCharacter,
                           QTextCursor.MoveMode.KeepAnchor, 1)
        box_fmt = self._box_format(probe.charFormat())
        c = QTextCursor(doc)
        c.setPosition(start)
        c.movePosition(QTextCursor.MoveOperation.NextCharacter,
                       QTextCursor.MoveMode.KeepAnchor, 1)
        c.insertText(CHECK_DONE if checked else CHECK_EMPTY, box_fmt)
        skip = self._box_len(text)
        self._set_done_look(block, start + skip, checked, mark_own=checked)

    def _set_done_look(self, block, body_start: int, done: bool,
                       mark_own: bool = False, was_done: bool = True):
        """Strike + fade (done) or un-strike + restore (not done) the text of
        `block` from body_start on. Per run, so every colour in the item
        survives: done = same RGB at the done alpha; not done = full alpha again
        (a legacy grey run → the ink). A run with no colour of its own is drawn
        in the ink, so done fades the ink; not done leaves it as it is.

        The user's own strike survives (K-51): `mark_own` (ticking) tags a run
        that is already struck with _OWN_STRIKE_MARK; not done keeps that run's
        strike and drops the tag. `was_done=False` (a ☐ row losing its box):
        every strike in it is the user's, none is taken off."""
        body = QTextCursor(self.document())
        body_end = block.position() + block.length() - 1
        runs, it = [], block.begin()
        while not it.atEnd():
            f = it.fragment()
            a, b = max(f.position(), body_start), min(f.position() + f.length(), body_end)
            if a < b:
                runs.append((a, b, f.charFormat()))
            it += 1
        for a, b, cf in runs:
            brush = cf.foreground()
            own_strike = cf.hasProperty(_OWN_STRIKE_MARK)
            fmt = QTextCharFormat()
            if done or (was_done and not own_strike):
                fmt.setFontStrikeOut(done)
            own = brush.style() != Qt.BrushStyle.NoBrush
            col = QColor(brush.color()) if own else QColor(self.checkbox_text_color)
            if done:
                col.setAlpha(_DONE_ALPHA)
                fmt.setForeground(col)
                if own_strike or (mark_own and cf.fontStrikeOut()):
                    fmt.setUnderlineColor(col)    # = the text's colour (strike drawn in it)
            elif own:
                if col.name() == _CHECK_DONE_COLOR:
                    col = QColor(self.checkbox_text_color)
                col.setAlpha(255)
                fmt.setForeground(col)
            body.setPosition(a)
            body.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
            if not done and own_strike:     # merge can't remove a property
                full = QTextCharFormat(cf)
                full.merge(fmt)
                full.clearProperty(_OWN_STRIKE_MARK)
                body.setCharFormat(full)
            else:
                body.mergeCharFormat(fmt)

    def style_empty_check_item(self, block, size=None, family=None) -> bool:
        """An EMPTY checklist item has no text for its box to follow yet (the
        box is drawn from the item's first letter): a size or font picked there
        goes into the box and its space now — the empty-bullet marker rule
        (K-14). Writes only on a real change (no empty Ctrl+Z, K-7)."""
        text = block.text()
        if not self._is_check_line(text):
            return False
        skip = self._box_len(text)
        if text[skip:] != "":
            return False
        sel = QTextCursor(block)
        sel.setPosition(block.position() + skip, QTextCursor.MoveMode.KeepAnchor)
        cur_fmt = sel.charFormat()
        fmt = QTextCharFormat()
        if size and cur_fmt.fontPointSize() != size:
            fmt.setFontPointSize(size)
        if family and (cur_fmt.fontFamilies() or []) != [family]:
            fmt.setFontFamilies([family])
        if fmt.properties():
            edit = self._undo_anchor()
            edit.beginEditBlock()
            sel.mergeCharFormat(fmt)
            self._apply_check_margins()   # a bigger/smaller box → its row hangs by as much
            edit.endEditBlock()
        return True

    def _check_text_start(self, block):
        """Position where a checklist row's text starts (after "☐ "), or None
        for any other line."""
        text = block.text()
        if not self._is_check_line(text):
            return None
        return block.position() + self._box_len(text)

    def _keep_caret_off_box(self):
        """A collapsed caret that lands on a checklist row's "☐ " (a click left
        of the box, Up/Down from column 0, a programmatic move) goes to the
        text start — like a bullet marker, the box is not text (user request
        2026-11-23). Left/Home are handled as keys (_caret_keys_off_box).
        Selections are left alone, so whole rows can still be selected and
        copied with their box."""
        if self._clamping_caret:
            return
        cur = self.textCursor()
        if cur.hasSelection():
            return
        start = self._check_text_start(cur.block())
        if start is None or cur.position() >= start:
            return
        c = QTextCursor(cur)
        c.setPosition(start)
        self._clamping_caret = True
        try:
            self.setTextCursor(c)
        finally:
            self._clamping_caret = False

    def _keep_selection_end_off_box(self):
        """After a Shift+key: a selection that ENDS on a checklist row's "☐ "
        (Shift+Up/Down/Right) ends at the text start instead — typing over it
        ate the box's space ("☐Zkruh", review 2026-11 K-27). Keyboard only: a
        mouse selection may take whole rows with their box."""
        cur = self.textCursor()
        if not cur.hasSelection():
            return
        start = self._check_text_start(cur.block())
        if start is None or cur.position() >= start:
            return
        cur.setPosition(start, QTextCursor.MoveMode.KeepAnchor)
        self._clamping_caret = True
        try:
            self.setTextCursor(cur)
        finally:
            self._clamping_caret = False

    def _caret_keys_off_box(self, event) -> bool:
        """Left / Ctrl+Left at a checklist row's text start → the end of the
        line above (as if the box weren't there; on the note's first line it
        stays). Home / Shift+Home on the row's first visual line → the text
        start. A wrapped row's later lines keep Qt's Home."""
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        cur = self.textCursor()
        start = self._check_text_start(cur.block())
        if start is None:
            return False
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        if event.key() == Qt.Key.Key_Left and mods & ~Qt.KeyboardModifier.ShiftModifier in (
                Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier):
            # Shift(+Ctrl)+Left extends the selection the same way (K-27).
            if (cur.hasSelection() and not shift) or cur.position() != start:
                return False
            prev = cur.block().previous()
            if prev.isValid():
                cur.setPosition(prev.position() + prev.length() - 1,
                                QTextCursor.MoveMode.KeepAnchor if shift
                                else QTextCursor.MoveMode.MoveAnchor)
                self.setTextCursor(cur)
            return True
        if event.key() != Qt.Key.Key_Home or mods & ~Qt.KeyboardModifier.ShiftModifier:
            return False
        layout = cur.block().layout()
        if layout is not None and layout.lineCount() > 1 and \
                layout.lineForTextPosition(cur.positionInBlock()).lineNumber() > 0:
            return False
        cur.setPosition(start, QTextCursor.MoveMode.KeepAnchor if shift
                        else QTextCursor.MoveMode.MoveAnchor)
        self.setTextCursor(cur)
        return True

    def _begin_user_step(self):
        """Open a user action's edit block so Ctrl+Z returns the caret to where
        it is NOW, whatever the action does. Qt sets the caret after an undo
        from the commands it undoes, and for some of them that is the wrong
        line: undoing a block-format-only change (list on/off, indent — Qt's
        own Backspace-outdent too) puts it at the start of the NEXT line, and
        re-inserting a deleted row puts it after that row (measured on a bare
        QTextEdit, 2026-11-23 — the user's "Backspace twice, Ctrl+Z → the
        caret jumps a line down"). A zero-width character inserted and removed
        at the caret as the block's FIRST commands is undone LAST, so the
        caret ends where it was; the text is unchanged. Returns the cursor;
        the caller ends the block with it."""
        c = QTextCursor(self.document())
        c.setPosition(self.textCursor().position())
        c.beginEditBlock()
        c.insertText("\u200b")
        c.deletePreviousChar()
        return c

    def _undo_anchor(self):
        """The cursor a user action OPENS its edit block with. Qt's Ctrl+Z puts
        the caret back where the cursor that opened the outermost edit block
        stood at beginEditBlock() — a fresh QTextCursor(doc) stands at 0, so
        Ctrl+Z threw the caret to the start of the note and left it there
        (review 2026-11 K-22). Nested blocks record nothing; only the outermost
        one needs this. Follow-up passes (margin sweep, box restyle, code
        reflow) belong INSIDE that block too, or they are a Ctrl+Z of their own."""
        return self.textCursor()

    def toggle_checkbox(self, block_pos: int):
        """Toggle a box with cascade: checking/unchecking an item forces its whole
        subtree to match, then every ancestor is re-evaluated (a parent is checked
        only when all of its descendants are). One undo step for the whole cascade."""
        doc = self.document()
        block = doc.findBlock(block_pos)
        if not block.isValid() or not self._is_check_line(block.text()):
            return
        bn = block.blockNumber()
        target = (block.text()[0] == CHECK_EMPTY)   # toggling: empty → checked
        cur = self._undo_anchor()
        cur.beginEditBlock()
        # 1) self + all descendants forced to the new state
        for b in [bn] + self._descendants(bn):
            self._apply_check(b, target)
        # 2) re-evaluate ancestors bottom-up: checked iff all descendants checked
        a = self._parent_of(bn)
        while a is not None:
            kids = self._descendants(a)
            self._apply_check(a, bool(kids) and all(self._is_done(d) for d in kids))
            a = self._parent_of(a)
        cur.endEditBlock()
        # A box is toggled by clicking it, which leaves the caret on the box glyph.
        # Move it to the end of that line so the user can keep typing the item
        # naturally (text lands after "☑ ", not before the box).
        tail = QTextCursor(doc)
        tail.setPosition(doc.findBlockByNumber(bn).position())
        tail.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        self.setTextCursor(tail)

    def _reconcile_checklist(self):
        """Re-establish the parent invariant across the document: every checklist
        line that has descendants is checked iff all of them are. Run after
        STRUCTURAL edits (add / delete / indent / reorder) — clicking a box is
        already reconciled inside toggle_checkbox. Processed bottom-up so a nested
        parent settles before the parent above it. Idempotent, and the glyph swap
        keeps each line the same length, so block numbers stay stable. Call it
        inside the caller's edit block so the whole change is one undo step."""
        doc = self.document()
        for bn in range(doc.blockCount() - 1, -1, -1):
            kids = self._descendants(bn)
            if kids:
                self._apply_check(bn, all(self._is_done(d) for d in kids))

    def toggle_checklist(self):
        """Toolbar action: turn the selected line(s) into checklist items, or —
        if the first line is already one — strip the boxes back to plain text."""
        doc = self.document()
        cur = self.textCursor()
        # The lines the toolbar judged (a selection ending at a line's very
        # start leaves that line out) — ☑ took it, so "☐ kod" landed in code
        # though the button said it couldn't (review 2026-11 K-47).
        blocks = self._selected_blocks()
        positions = [b.position() for b in blocks]
        numbers = [b.blockNumber() for b in blocks]   # stay true: "☐ " adds no line
        making = not self._is_check_line(blocks[0].text())
        if making and not self.list_allowed():   # removing is always allowed
            return
        # A colour picked just before (typing format only) — the new item's box
        # and space take the ink, which reset typing to it (review 2026-11 K-20).
        pending = self.currentCharFormat()

        cur.beginEditBlock()
        for pos in reversed(positions):   # last→first so earlier positions hold
            block = doc.findBlock(pos)
            text = block.text()
            is_check = self._is_check_line(text)
            c = QTextCursor(doc)
            c.setPosition(block.position())
            if making and not is_check:
                if block.textList() is not None:
                    # A bullet row becomes a checklist row, never both (K-46).
                    # Qt's remove() adds the list's level (1 = top) to the block
                    # indent — one less is the same level as a checklist item.
                    block.textList().remove(block)
                    bf = c.blockFormat()
                    bf.setIndent(max(0, bf.indent() - 1))
                    c.setBlockFormat(bf)
                # The box and its space are never inline code — from a line
                # starting with it they sat in the chip, and the monospace
                # space pushed the text 6 px off the box (as Enter, K-26).
                base = self._without_inline_code(c.charFormat())
                if text == "" and not cur.hasSelection():
                    # Empty line: the size/font already picked for typing is
                    # what the item will be — the box starts at it too (but
                    # not inline code's Monospace).
                    picked = self._without_inline_code(pending)
                    if picked.fontPointSize() > 0:
                        base.setFontPointSize(picked.fontPointSize())
                    if picked.fontFamilies():
                        base.setFontFamilies(picked.fontFamilies())
                c.insertText(CHECK_EMPTY, self._box_format(base))
                c.insertText(CHECK_SPACE, self._plain_format(base))
            elif (not making) and is_check:
                self._strip_check_box(block)
        if making:
            # A row made on an indented plain line (left so by Backspace after
            # a box) kept its indent with no checklist row above it — a sub-item
            # of nothing (review 2026-11 K-60). The rows made here get the Tab
            # rule (K-49): at most one level under the checklist row above.
            # Only these rows: an older note's orphans wait for a parent.
            # By block NUMBER: the positions went stale with every "☐ " put in
            # above, and short lines then hit an earlier row (K-159).
            for bn in numbers:
                above = self._indent_above(bn)
                limit = above + 1 if above is not None else 0
                c = QTextCursor(doc.findBlockByNumber(bn))
                bf = c.blockFormat()
                if self._is_check_line(c.block().text()) and bf.indent() > limit:
                    bf.setIndent(limit)
                    c.setBlockFormat(bf)
        self._reconcile_checklist()   # new/removed items re-parent neighbours
        self._apply_check_margins()   # inside the block: one Ctrl+Z (K-22)
        cur.endEditBlock()
        if making and not cur.hasSelection() and \
                pending.foreground().style() != Qt.BrushStyle.NoBrush:
            # Typing format only: checkbox_text_color stays the ink, so the pick
            # doesn't leak into later items (a03cd5a).
            typing = self.currentCharFormat()
            typing.setForeground(pending.foreground())
            self.setCurrentCharFormat(typing)
        self.setFocus()

    def _strip_check_box(self, block):
        """Take the "☐ " / "☑ " off a checklist line; the text stays."""
        text = block.text()
        skip = self._box_len(text)
        c = QTextCursor(self.document())
        c.setPosition(block.position())
        c.setPosition(block.position() + skip, QTextCursor.MoveMode.KeepAnchor)
        c.removeSelectedText()
        # Un-strike/un-fade, keeping the text's own colours (setting the
        # ink here wiped a user's red off the line).
        self._set_done_look(self.document().findBlock(block.position()),
                            block.position(), False,
                            was_done=text[:1] == CHECK_DONE)   # ☐ row: strikes are the user's (K-51)

    def strip_check_rows(self):
        """A bullet style is about to make the selected lines bullet items: the
        checklist lines among them lose their box first — a line is one kind
        of list, never both (review 2026-11 K-46). The same lines the bullet
        takes (_selected_blocks); the checklist nesting goes (a bullet's level
        is its list's).
        Call inside the bullet action's edit block."""
        doc = self.document()
        found = [b.position() for b in self._selected_blocks()
                 if self._is_check_line(b.text())]
        if not found:
            return
        for pos in reversed(found):   # last→first so earlier positions hold
            block = doc.findBlock(pos)
            self._strip_check_box(block)
            c = QTextCursor(doc)
            c.setPosition(pos)
            bf = c.blockFormat()
            bf.setIndent(0)
            c.setBlockFormat(bf)
        self._reconcile_checklist()   # parents/children of the rows that went

    @staticmethod
    def _is_code_block(block) -> bool:
        """A code block is marked by a block-level background — nothing else in
        the app sets one, so it's an exclusive, round-trip-safe marker."""
        return block.blockFormat().background().style() != Qt.BrushStyle.NoBrush

    def _sync_typing_font_to_caret(self):
        """Glue the typing (current char) font family to the caret's context so
        the monospace code font never bleeds past a code-block boundary — and the
        note font never leaks into one. Runs on every caret move; only the FONT
        FAMILY of the typing format is touched, so existing text and other
        attributes (bold/size/…) are untouched.

        On the real X11/GNOME widget Qt sometimes carries the wrong format across
        a block boundary; forcing it here fixes that by construction (the offscreen
        test platform already derives it correctly, so this is belt-and-braces)."""
        cur = self.textCursor()
        if cur.hasSelection():
            return   # mergeCurrentCharFormat would reformat the selection
        # Monospace when the caret sits in a code block OR inside an inline-code
        # span (so inline code keeps typing monospace on an otherwise-plain line).
        mono = self._is_code_block(cur.block()) or self._is_inline_code(
            self.currentCharFormat())
        want = (CODE_FONT_FAMILY if mono else
                self._note_family())
        if (self.currentCharFormat().fontFamilies() or [None])[:1] != [want]:
            f = QTextCharFormat()
            f.setFontFamilies([want])
            self.mergeCurrentCharFormat(f)

    def _keep_code_ink(self, fmt):
        """Typing in a code block always gets the code ink (K-128, review 2026-12).
        On an EMPTY code line any caret key (arrows, End, Home…) makes Qt reset the
        typing format to the empty block's format, which has no colour — the code
        then came out as the note's dark ink on the dark box. Home does not even
        move the caret, so only currentCharFormatChanged sees it. A colour of
        another kind goes too: { } on the empty line after a checklist or red
        text leaves that colour in the line's format, and Qt typed with it
        (K-229) — code is always the code ink (K-146). Touches the typing
        format only, never the document."""
        cur = self.textCursor()
        if cur.hasSelection():
            return
        if not self._is_code_block(cur.block()):
            # Outside code the code ink is never typed (K-207): light on the
            # note's paper it can't be seen. A line { } took out of code, or a
            # selection over the code's edge typed over, left it in the typing
            # format. Only that very colour (as _uncode_text): one the user
            # picked stays. The code font goes with it, as there: without the
            # colour _uncode_text no longer knew the letter, and the first one
            # typed over the selection stayed monospace (GNOME, 2026-12-20).
            if self._is_code_ink(fmt.foreground()):
                typing = QTextCharFormat(fmt)
                typing.clearForeground()
                if typing.fontFamilies() == [CODE_FONT_FAMILY] and not self._is_inline_code(typing):
                    typing.setFontFamilies([self._note_family()])
                self.setCurrentCharFormat(typing)
            return
        if self._is_code_ink(fmt.foreground()):
            return
        f = QTextCharFormat()
        f.setForeground(self.code_fg_color)
        self.mergeCurrentCharFormat(f)

    def _is_code_ink(self, brush) -> bool:
        return (brush.style() != Qt.BrushStyle.NoBrush
                and brush.color().name() == self.code_fg_color.name())

    def _selected_blocks(self):
        """The lines a line action (code block, checklist, list) acts on: the
        selection's, or the caret's — a selection ending at a line's very start
        doesn't take that line. Of a table's column: its cells' lines (K-221)."""
        doc = self.document()
        cur = self.textCursor()
        if cur.hasComplexSelection():
            return [doc.findBlockByNumber(n) for start, end, _ in self.selected_ranges(cur)
                    for n in range(doc.findBlock(start).blockNumber(),
                                   doc.findBlock(end).blockNumber() + 1)]
        first = doc.findBlock(cur.selectionStart())
        last = doc.findBlock(cur.selectionEnd())
        if (cur.hasSelection() and cur.selectionEnd() == last.position()
                and last.blockNumber() > first.blockNumber()):
            last = last.previous()
        out, b = [], first
        while b.isValid():
            out.append(b)
            if b.blockNumber() >= last.blockNumber():
                break
            b = b.next()
        # The toolbar asks mid-edit too, when the selection can point past the
        # changed text for a moment: then it is the caret's line.
        return out or [cur.block()]

    def selected_line_ranges(self):
        """[(start, end)] for actions Qt runs on a cursor's selection
        (createList): selectionEnd is pulled back off a line the selection only
        reaches the START of — the lines _selected_blocks names (review 2026-11
        K-47). Cells selected in a table: one by one (K-221)."""
        cur = self.textCursor()
        if cur.hasComplexSelection():
            return [(start, end) for start, end, _ in self.selected_ranges(cur)]
        last = self._selected_blocks()[-1]
        return [(cur.selectionStart(),
                 min(cur.selectionEnd(), last.position() + last.length() - 1))]

    def _is_list_row(self, block) -> bool:
        return block.textList() is not None or self._is_check_line(block.text())

    # A code block and a list exclude each other (user decision 2026-11-23,
    # review 2026-11 K-33): inside the dark box the boxes were tiny and dark,
    # the markers sat outside it, and Enter left it with invisible code-coloured
    # text. Turning either OFF stays allowed, so an older note can be cleaned.
    def code_block_allowed(self) -> bool:
        """May { } act here? Always to turn a code block off; to make one, only
        where no selected line is a list row."""
        blocks = self._selected_blocks()
        return self._is_code_block(blocks[0]) or not any(self._is_list_row(b) for b in blocks)

    def list_allowed(self) -> bool:
        """May ☑ / bullet MAKE (or restyle) a list here? Only where no selected
        code line would become a list row — every selected line, not just the
        first: a selection from a bullet row into code made "☐ kod" (review
        2026-11 K-37). A code line that already IS a list row (an older note)
        may be changed. Removing a list is never asked here — always allowed."""
        return all(self._is_list_row(b) or not self._is_code_block(b)
                   for b in self._selected_blocks())

    def bullet_removable(self) -> bool:
        """Is any selected line a bullet item — something "Remove list" can take
        off? The whole selection, as the removal itself: the picker used to ask
        only the caret's line (the selection's END) (review 2026-11 K-41)."""
        return any(b.textList() is not None for b in self._selected_blocks())

    def toggle_code_block(self):
        """Toolbar action: turn the selected line(s) into a code block (monospace
        + background), or — if the first line already is one — revert to plain."""
        doc = self.document()
        cur = self.textCursor()
        # A selection ending exactly at a block's start (triple-click includes the
        # trailing newline) doesn't pull that next line in — _selected_blocks,
        # the rule every line action shares (K-47).
        blocks = self._selected_blocks()
        making = not self._is_code_block(blocks[0])
        if not self.code_block_allowed():
            return
        if not making:
            # Taking code away touches only the lines that ARE code: a plain
            # line caught in the selection kept nothing to revert, yet got margin
            # 0 (a checklist box slid off the left edge — its hanging indent
            # stayed) and the note's family over its own font (review 2026-11 K-88).
            blocks = [b for b in blocks if self._is_code_block(b)]
        # Making a code block on an empty doc is the "click { } then type" flow:
        # tell the empty-doc cleanup to keep this block rather than reset it.
        if making and self.document().isEmpty():
            self._pending_empty_code = True
        # Un-coding restores the note's chosen family (not the app default).
        revert_family = self._note_family()
        positions = [b.position() for b in blocks]
        cur.beginEditBlock()
        for pos in positions:
            block = doc.findBlock(pos)
            bf = block.blockFormat()
            cf = QTextCharFormat()
            if making:
                bf.setBackground(_CODE_MARK_BG)   # transparent marker; box drawn in paintEvent
                bf.setLeftMargin(CODE_BLOCK_MARGIN)     # inset text off the box edges
                bf.setRightMargin(CODE_BLOCK_MARGIN)
                # Edge room now, in this one setBlockFormat: on an EMPTY note the
                # reflow below skips, and typing never re-runs it — the box sat
                # at 0 until a theme flip wrote it (an undo step; K-130).
                # Neighbours toggled later in this loop: the reflow fixes them.
                top, bottom = self._code_edge_margins(block)
                bf.setTopMargin(top); bf.setBottomMargin(bottom)
                cf.setFontFamilies([CODE_FONT_FAMILY])
                cf.setForeground(self.code_fg_color)   # light text on the dark box
            else:
                bf.clearBackground()
                bf.setLeftMargin(0); bf.setRightMargin(0)
                bf.setTopMargin(0); bf.setBottomMargin(0)
                cf.setFontFamilies([revert_family])
            bc = QTextCursor(doc); bc.setPosition(block.position())
            bc.setBlockFormat(bf)                       # replace: keeps indent etc.
            # Also set the BLOCK char format so an EMPTY code line has monospace
            # metrics — otherwise it renders at the note's (taller) default font
            # and the whole line + box shrinks the moment the first char is typed.
            # NOT on a list item: Qt draws the bullet marker with the block char
            # format, so monospace there shifts the marker out of line.
            if block.textList() is None:
                bcf = QTextCharFormat()
                bcf.setFontFamilies([CODE_FONT_FAMILY] if making else [revert_family])
                bc.mergeBlockCharFormat(bcf)
            line = QTextCursor(doc)
            line.setPosition(self._text_start(block))   # never restyle a checklist box
            line.movePosition(QTextCursor.MoveOperation.EndOfBlock,
                              QTextCursor.MoveMode.KeepAnchor)
            chips = [] if making else self._inline_spans(block)
            line.mergeCharFormat(cf)
            for a, z in chips:           # inline code in it stays Monospace (K-219)
                line.setPosition(a)
                line.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
                cf.setFontFamilies([CODE_FONT_FAMILY])
                line.mergeCharFormat(cf)
            if not making:
                # Drop the code foreground so the text follows the note ink again
                # (merge can't clear a property — rebuild each char without it).
                self._strip_code_fg(block)
                # The line's own format too: once its letters are gone Qt types
                # with it again, and Enter hands it on (K-207).
                bcf = doc.findBlock(pos).charFormat()
                if self._is_code_ink(bcf.foreground()):
                    bcf.clearForeground()
                    bc.setBlockCharFormat(bcf)
        # Point the caret's typing format at the right font so text typed into a
        # freshly-toggled (often empty) line comes out monospace — or plain again
        # after reverting.
        # ONLY with no selection: with one, mergeCurrentCharFormat applies to the
        # whole selection, which stamps the monospace font onto the BLOCK char
        # format stored at each paragraph separator inside it — and Qt draws a
        # list item's bullet with that font, so the marker shifted out of line.
        # The selected text was already formatted per-block above.
        if not self.textCursor().hasSelection():
            if making:
                typing = QTextCharFormat()
                typing.setFontFamilies([CODE_FONT_FAMILY])
                typing.setForeground(self.code_fg_color)
                self.mergeCurrentCharFormat(typing)
            else:
                # Un-coding: rebuild the typing format so text typed next drops
                # both the monospace font AND the code foreground (merge can't
                # clear the foreground), following the note ink again.
                typing = QTextCharFormat(self.currentCharFormat())
                typing.setFontFamilies([CODE_FONT_FAMILY if self._is_inline_code(typing)
                                        else revert_family])
                typing.clearForeground()
                self.setCurrentCharFormat(typing)
        self._reflow_code_spacing()   # region edges changed → fix box spacing
        cur.endEditBlock()            # reflow inside: one Ctrl+Z (K-22)
        self.viewport().update()      # repaint the box in full
        self.setFocus()

    def code_region_at(self, block):
        """(first, last) block numbers of the maximal run of consecutive code
        blocks containing `block` (which must itself be a code block). A table
        cell's code ends with the cell (K-211)."""
        first = last = block.blockNumber()
        cell = table_cell(block)
        b = block.previous()
        while b.isValid() and self._is_code_block(b) and table_cell(b) == cell:
            first = b.blockNumber(); b = b.previous()
        b = block.next()
        while b.isValid() and self._is_code_block(b) and table_cell(b) == cell:
            last = b.blockNumber(); b = b.next()
        return first, last

    def code_region_text(self, first, last):
        """The plain text of blocks [first..last], newline-joined — as Ctrl+C
        gives it: a no-break space (code pasted from the web) is a space, a line
        break inside a line (U+2028) a new line. Raw, the Copy button's code was
        refused by Python (U+00A0) (K-139)."""
        doc = self.document()
        return "\n".join(doc.findBlockByNumber(n).text()
                         for n in range(first, last + 1)
                         ).replace("\u00a0", " ").replace("\u2028", "\n")

    @staticmethod
    def _is_inline_code(fmt) -> bool:
        """Inline code is marked by a character-level background — the checkbox
        uses a char FOREGROUND and block code uses a BLOCK background, so a char
        background is an exclusive inline marker."""
        return fmt.background().style() != Qt.BrushStyle.NoBrush

    def _inline_spans(self, block):
        """[(start, end)] of the inline code in `block`."""
        runs, it = [], block.begin()
        while not it.atEnd():
            f = it.fragment()
            it += 1
            if self._is_inline_code(f.charFormat()):
                runs.append((f.position(), f.position() + f.length()))
        return runs

    def _note_family(self) -> str:
        """The note's own font family — what code turns back into."""
        return self.code_revert_family or self.document().defaultFont().family()

    def _without_inline_code(self, fmt):
        """A copy of fmt as plain text: the chip's background and monospace go,
        the note's font comes back (as Enter on a plain line does)."""
        fmt = QTextCharFormat(fmt)
        if self._is_inline_code(fmt):
            fmt.clearBackground()
            fmt.setFontFamilies([self._note_family()])
        return fmt

    def toggle_inline_code(self):
        """Toggle inline code (monospace + char background) on the selection, or —
        with no selection — flip the typing format so what's typed next is (or
        stops being) inline. Mirrors how Bold behaves."""
        cur = self.textCursor()

        def make_fmt(making, block):
            f = QTextCharFormat()
            if making:
                f.setBackground(_CODE_MARK_BG)     # transparent marker; chip drawn in paintEvent
                f.setFontFamilies([CODE_FONT_FAMILY])
            else:
                f.setBackground(QBrush())          # clear the char background
                f.setFontFamilies([CODE_FONT_FAMILY if self._is_code_block(block)   # (K-215)
                                   else self._note_family()])
            return f

        if cur.hasSelection():
            # Apply per block, clamped past any checklist marker: the box is a real
            # character, so a selection dragged over it would otherwise restyle it
            # (a monospaced box renders smaller). Decide making from the first real
            # TEXT char, not the box.
            doc = self.document()
            ranges = self.selected_ranges(cur)
            making = not self._is_inline_code(self.typed_format_at(cur))
            edit = self._undo_anchor()
            edit.beginEditBlock()
            for start, end, _ in ranges:
                b = doc.findBlock(start)
                while b.isValid() and b.position() < end:
                    s = max(start, self._text_start(b))
                    e = min(end, b.position() + b.length() - 1)
                    if s < e:
                        seg = QTextCursor(doc)
                        seg.setPosition(s)
                        seg.setPosition(e, QTextCursor.MoveMode.KeepAnchor)
                        seg.mergeCharFormat(make_fmt(making, b))
                    b = b.next()
            if making:
                self.normalize_inline_code()   # coloured text loses it as code (K-146)
            edit.endEditBlock()
        else:
            making = not self._is_inline_code(self.currentCharFormat())
            self.mergeCurrentCharFormat(make_fmt(making, cur.block()))
            inked = self._inline_ink(self.currentCharFormat()) if making else None
            if inked is not None and not self._is_code_block(cur.block()):
                self.setCurrentCharFormat(inked)   # typed code: no colour of its own (K-146)
        self.viewport().update()      # repaint the inline chip in full
        self.setFocus()

    def _line_break_in_check_item(self) -> bool:
        """Shift+Enter on a ☐ row: put a line break (U+2028) at the caret, inside
        the item — the next line starts under the box, as a long item wraps.
        Only for a caret or selection within the item's text; anything reaching
        the box or another row keeps the old path. Returns True if handled."""
        cur = self.textCursor()
        block = cur.block()
        text = block.text()
        if not self._is_check_line(text):
            return False
        doc = self.document()
        if (cur.selectionStart() < block.position() + self._box_len(text)
                or doc.findBlock(cur.selectionStart()) != block
                or doc.findBlock(cur.selectionEnd()) != block):
            return False
        fmt = self.currentCharFormat()
        if fmt.isAnchor():             # over a selected link: the break is no link (K-154)
            fmt = self._unlinked(fmt)
        c = self._undo_anchor()
        c.beginEditBlock()
        c.insertText(" ", fmt)   # replaces a selection
        c.endEditBlock()
        self.setTextCursor(c)
        return True

    def _handle_checklist_enter(self) -> bool:
        """Enter on a checklist line: empty item → drop the box (exit); otherwise
        start a fresh checklist item below. Returns True if handled."""
        cur = self.textCursor()
        if cur.hasSelection():
            return False
        block = cur.block()
        text = block.text()
        if not self._is_check_line(text):
            return False
        skip = self._box_len(text)
        doc = self.document()
        if text[skip:].strip() == "":
            self._drop_check_marker(block)
            return True
        # Caret at/before the "☐ " prefix (clicked in front of the checklist):
        # push the whole row down and leave a PLAIN empty line above — don't add
        # a box. The content block keeps its own checklist format (incl. nesting);
        # the fresh line above is reset to plain.
        if cur.position() <= block.position() + skip:
            orig = QTextBlockFormat(cur.blockFormat())
            c = self._undo_anchor()
            c.beginEditBlock()
            c.setPosition(block.position())
            c.insertBlock(orig)                          # row moves down intact
            prev = c.block().previous()
            above = QTextCursor(doc)
            above.setPosition(prev.position())
            above.setBlockFormat(QTextBlockFormat())     # new line above → plain
            self._reconcile_checklist()   # a plain line can split a parent chain
            self._apply_check_margins()
            c.endEditBlock()
            self.setTextCursor(c)
            return True

        # Caret within the text: split into two checklist items. The new item
        # starts PLAIN after inline code — as Enter does on a plain line — or
        # its box became a code chip and the typing went on as code (review
        # 2026-11 K-26).
        base = self._without_inline_code(cur.charFormat())
        c = self._undo_anchor()
        c.beginEditBlock()
        c.setPosition(cur.position())
        blk = QTextBlockFormat()
        blk.setIndent(cur.blockFormat().indent())   # keep the current indent level
        c.insertBlock(blk, base)          # block format: no inline code either (K-32)
        c.insertText(CHECK_EMPTY, self._box_format(base))
        c.insertText(CHECK_SPACE, self._plain_format(base))
        self._reconcile_checklist()   # new empty child → its parent reverts to unchecked
        self._apply_check_margins()   # new checklist item → give it the base inset
        c.endEditBlock()
        self.setTextCursor(c)
        # The text colour carries on into the new item, as Enter does in plain
        # text and bullets; only the box takes the ink (user decision 2026-11-23).
        # Typing format only, so later boxes never pick it up (a03cd5a). A faded
        # (done-look) colour is never carried, nor a LINK's: it is the link's
        # look, and the next item was typed link blue without being a link
        # (review 2026-11 K-23).
        fg = base.foreground()
        if fg.style() != Qt.BrushStyle.NoBrush and fg.color().alpha() == 255 \
                and not base.isAnchor():
            typing = self.currentCharFormat()
            typing.setForeground(fg)
            self.setCurrentCharFormat(typing)
        return True

    def checklist_progress(self):
        """(done, total) over LEAF checklist items only — an item that has nested
        children (a parent) is excluded, since it just auto-reflects its children.
        A flat list (no nesting) still counts every item, as each is a leaf."""
        total = done = 0
        doc = self.document()
        for bn in range(doc.blockCount()):
            ch = doc.findBlockByNumber(bn).text()[:1]
            if ch not in (CHECK_EMPTY, CHECK_DONE):
                continue
            base = self._check_indent(bn)
            nxt = self._check_indent(bn + 1)
            if nxt is not None and nxt > base and not self._table_edge_above(bn + 1):      # has a child → parent, skip
                continue
            total += 1
            if ch == CHECK_DONE:
                done += 1
        return done, total

    def normalize_checkboxes(self):
        """Re-apply the neutral box format to every box glyph. Qt re-underlines
        anchors (and can recolour them) when a note is reloaded from saved HTML,
        so after setHtml the boxes need restyling to stay neutral, not link-like."""
        doc = self.document()
        cur = QTextCursor(doc)
        cur.beginEditBlock()
        b = doc.begin()
        while b.isValid():
            if b.text()[:1] in (CHECK_EMPTY, CHECK_DONE):
                c = QTextCursor(doc)
                c.setPosition(b.position())
                c.movePosition(QTextCursor.MoveOperation.NextCharacter,
                               QTextCursor.MoveMode.KeepAnchor, 1)
                c.setCharFormat(self._box_format(c.charFormat()))
            b = b.next()
        cur.endEditBlock()
        self._apply_check_margins()

    def _strip_code_fg(self, block):
        """Remove the code-block foreground from every character of `block` that
        still carries it, so un-coded text follows the note ink (QTextEdit
        default) again. merge can't clear a property, so each char is rebuilt
        from its own format minus the foreground. Only that colour is taken
        off (compared by name, so a done row's faded one too); code holds no
        colour of the user's own (K-146 — normalize_code_blocks puts the code
        colour on every char)."""
        doc = self.document()
        want = self.code_fg_color.name().lower()
        start = self._text_start(block)
        end = block.position() + block.length() - 1     # exclude block separator
        kinds = {}                          # asked once per link, as when pasting (O-153)
        for i in range(start, end):
            c = QTextCursor(doc)
            c.setPosition(i)
            c.setPosition(i + 1, QTextCursor.MoveMode.KeepAnchor)
            f = c.charFormat()
            if (f.foreground().style() != Qt.BrushStyle.NoBrush
                    and f.foreground().color().name().lower() == want):
                nf = QTextCharFormat(f)
                nf.clearForeground()
                href = f.anchorHref() if f.isAnchor() else ""
                if href:                # a link has a colour of its own (K-223)
                    if href not in kinds:
                        kinds[href] = self.link_kind(href)
                    nf.setForeground(QColor(link_color(kinds[href], False)))
                c.setCharFormat(nf)

    def normalize_code_blocks(self, join: bool = False):
        """Re-apply the current code background + monospace + light foreground to
        every code block (a block that carries a background). Runs after load and
        whenever the note colour changes, so the dark box + light text track the
        note's ink. `join`: part of the edit before it (one Ctrl+Z)."""
        # Writes ONLY what differs: Qt records every setBlockFormat/merge as an
        # undo step even when nothing changes, so the unconditional rewrite left
        # 4 empty Ctrl+Z steps on every re-ink — even Yellow→Blue (measured).
        doc = self.document()
        edit = QTextCursor(doc)
        if join:
            edit.joinPreviousEditBlock()
        else:
            edit.beginEditBlock()
        b = doc.begin()
        while b.isValid():
            if self._is_code_block(b):
                # A checked row inside a code block keeps its done fade (formatting
                # reaches checked rows since 2026-11-22) — else every load/re-ink
                # would put the full code colour back on it.
                want = QColor(self.code_fg_color)
                if self._is_locked_block(b):
                    want.setAlpha(_DONE_ALPHA)
                fg = want.rgba()
                bf = QTextBlockFormat(b.blockFormat())
                bf.setBackground(_CODE_MARK_BG)   # transparent marker; box drawn in paintEvent
                bf.setLeftMargin(CODE_BLOCK_MARGIN)
                bf.setRightMargin(CODE_BLOCK_MARGIN)
                self._set_code_edge_margins(bf, b)   # top/bottom only at region edges
                bc = QTextCursor(doc); bc.setPosition(b.position())
                if bf != b.blockFormat():
                    bc.setBlockFormat(bf)
                if b.textList() is None and \
                        b.charFormat().fontFamilies() != [CODE_FONT_FAMILY]:   # not a bullet
                    own = b.charFormat(); own.setFontFamilies([CODE_FONT_FAMILY])
                    self._set_own_format(b, own)       # empty code line keeps monospace height;
                                                       # a first line stays drawn (K-259)
                start = self._text_start(b)
                todo = []                          # collect first, then rewrite
                it = b.begin()
                while not it.atEnd():
                    frag = it.fragment()
                    it += 1
                    a = max(frag.position(), start)
                    z = frag.position() + frag.length()
                    f = frag.charFormat()
                    if a < z and not (f.fontFamilies() == [CODE_FONT_FAMILY]
                                      and f.foreground().style() != Qt.BrushStyle.NoBrush
                                      and f.foreground().color().rgba() == fg):
                        todo.append((a, z))
                for a, z in todo:
                    line = QTextCursor(doc); line.setPosition(a)
                    line.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
                    cf = QTextCharFormat()
                    cf.setFontFamilies([CODE_FONT_FAMILY])
                    cf.setForeground(want)
                    line.mergeCharFormat(cf)
            else:
                self._uncode_text(b)
            b = b.next()
        edit.endEditBlock()

    def _uncode_text(self, block):
        """Text in an ordinary line that still has the code colour: code joined
        to it (Delete at the end of the line above, a selection over the edge).
        Light on the note's light paper it could not be seen (review 2026-12
        K-199) — it gets the note's ink and font. Only text in that very colour:
        a font the user picked stays."""
        todo, it = [], block.begin()
        while not it.atEnd():
            frag = it.fragment()
            it += 1
            f = frag.charFormat()
            if (f.foreground().style() == Qt.BrushStyle.NoBrush
                    or f.foreground().color().name() != self.code_fg_color.name()):
                continue
            f.clearForeground()
            href = f.anchorHref() if f.isAnchor() else ""
            if href and href != CHECK_HREF:
                f.setForeground(QColor(link_color(self.link_kind(href), False)))
            if f.fontFamilies() == [CODE_FONT_FAMILY] and not self._is_inline_code(f):
                f.setFontFamilies([self._note_family()])
            todo.append((frag.position(), frag.position() + frag.length(), f))
        c = QTextCursor(self.document())
        for a, z, f in todo:                # collected first (K-136)
            c.setPosition(a)
            c.setPosition(z, QTextCursor.MoveMode.KeepAnchor)
            c.setCharFormat(f)

    def _set_code_edge_margins(self, bf, block):
        """Reserve layout space at the code region's OUTER edges (where the block
        above/below isn't code) for the box's growth (CODE_BLOCK_PAD_Y) plus a
        clear gap to the neighbouring line (CODE_BLOCK_GAP), so those lines don't
        touch the box — while a run of consecutive code lines stays tight inside
        one box (no interior gaps)."""
        top, bottom = self._code_edge_margins(block)
        bf.setTopMargin(top)
        bf.setBottomMargin(bottom)

    def _code_edge_margins(self, block):
        """(top, bottom) margin of a code line: the edge room where the line
        above/below isn't code, 0 inside a run."""
        edge = CODE_BLOCK_PAD_Y + CODE_BLOCK_GAP
        prev_code, next_code = (
            b.isValid() and self._is_code_block(b) and table_cell(b) == table_cell(block)
            for b in (block.previous(), block.next()))
        return (0 if prev_code else edge), (0 if next_code else edge)

    def _reflow_code_spacing(self, join: bool = False):
        """After a structural edit that can change where code regions begin/end
        (toggle, Enter to continue/exit a block, lines joined or moved): every
        code block's region-edge margins again, and the code ink and font on
        text that became code — an ordinary line joined to the code above it
        stayed dark on the dark box until a theme change (review 2026-12 K-189)."""
        # An empty doc: a setBlockFormat here would re-fire the empty-note
        # cleanup (which resets a freshly-toggled empty code block back to
        # plain). toggle_code_block gives that lone block its edge room itself.
        if not self.document().isEmpty():
            self.normalize_code_blocks(join)

    def normalize_inline_code(self):
        """Re-apply the current inline background + monospace to every inline-code
        run (a character that carries a background). Char-level sibling of
        normalize_code_blocks; runs on load and note-colour change so inline code
        tracks the note colour. Outside a code block it also takes a colour of
        the text's own off (_inline_ink, K-146): inline code is the note's ink.
        (Block-code chars carry a BLOCK background, not a
        char background, so they're never touched here.) Writes only runs that
        differ: an unconditional merge is an undo step even when nothing
        changes — 7 empty Ctrl+Z steps per re-ink for one word (measured)."""
        doc = self.document()
        mark = _CODE_MARK_BG.rgba()
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        b = doc.begin()
        while b.isValid():
            in_block = self._is_code_block(b)   # there the block's code ink rules
            for start, end, cf in self._char_runs(b):
                if not self._is_inline_code(cf):
                    continue
                c = QTextCursor(doc)
                c.setPosition(start)
                c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                if not (cf.background().color().rgba() == mark
                        and cf.fontFamilies() == [CODE_FONT_FAMILY]):
                    f = QTextCharFormat()
                    f.setBackground(_CODE_MARK_BG)   # transparent marker; chip drawn in paintEvent
                    f.setFontFamilies([CODE_FONT_FAMILY])
                    c.mergeCharFormat(f)
                if not in_block:
                    inked = self._inline_ink(c.charFormat())
                    if inked is not None:
                        c.setCharFormat(inked)
            b = b.next()
        edit.endEditBlock()

    # Explicit colours inline code may carry: the note's ink as a checklist row
    # stores it (faded on a done row), and the legacy done grey.
    _INLINE_INKS = frozenset(c.lower() for c in (DARK_INK.text, _CHECK_DONE_COLOR))

    def _inline_ink(self, fmt):
        """Inline code is the note's ink (user decision 2026-12-08, K-146 — code
        is always the code colour, like K-132 for the font): `fmt` without a
        colour of its own, or None when it has none to lose. A done row's fade
        stays a fade of the ink; a link keeps its link colour."""
        br = fmt.foreground()
        if (br.style() == Qt.BrushStyle.NoBrush or (fmt.isAnchor() and fmt.anchorHref())
                or br.color().name().lower() in self._INLINE_INKS):
            return None
        nf = QTextCharFormat(fmt)
        if br.color().alpha() < 255:              # a done row: the faded ink
            col = QColor(self.checkbox_text_color)
            col.setAlpha(br.color().alpha())
            nf.setForeground(col)
            if nf.hasProperty(_OWN_STRIKE_MARK):
                nf.setUnderlineColor(col)         # the strike is drawn in it (K-51)
        else:
            nf.clearForeground()
        return nf

    def _point_size_of(self, fmt) -> int:
        """A run's size in points: its point size, else its PIXEL size (web text)
        at the CSS 96 dpi, else the document default it renders at."""
        pt = fmt.fontPointSize()
        if pt <= 0 and fmt.font().pixelSize() > 0:
            pt = fmt.font().pixelSize() * 72.0 / 96.0
        if pt <= 0:
            pt = self.document().defaultFont().pointSizeF()
        return int(round(pt))

    def set_marker_size(self, block, size: int):
        """Point the list MARKER of `block` at `size`. Qt draws the bullet/number
        from the BLOCK char format, not from the text, so the text's size alone
        never reaches it. Writes only on a real change (no empty undo steps)."""
        if self._point_size_of(block.charFormat()) == size:
            return
        mf = block.charFormat()
        mf.setFontPointSize(size)
        mf.clearProperty(QTextFormat.Property.FontPixelSize)
        self._set_own_format(block, mf)     # an empty first line stays drawn (K-258)

    def size_markers_to_text(self, start, end, empty_size=None, from_start=False):
        """Every list item in [start, end] gets a marker the size of its FIRST
        character; an empty item gets `empty_size` (what is about to be typed;
        None = leave it). from_start: only items that BEGIN inside the range — a
        paste into the middle of an item didn't change its first letter.
        Without this a list started on a later line kept a default-sized first
        bullet next to 30pt text (review 2026-11 K-14), and so did text pasted
        into an empty item (K-17)."""
        doc = self.document()
        blk = doc.findBlock(start)
        last = doc.findBlock(end)
        while blk.isValid():
            if blk.textList() is not None and not (from_start and blk.position() < start):
                if blk.length() > 1:
                    first = QTextCursor(blk)
                    first.movePosition(QTextCursor.MoveOperation.NextCharacter)
                    self.set_marker_size(blk, self._point_size_of(first.charFormat()))
                elif empty_size is not None:
                    self.set_marker_size(blk, empty_size)
            if blk == last:
                break
            blk = blk.next()

    def _list_marker_margin(self, block) -> float:
        """Left margin a list line needs so Qt's marker isn't clipped. Qt draws the
        marker LEFT of the text start (QTextDocumentLayout::drawListItem): a space
        plus a disc ⅓ of the line spacing, or the "1." text — from the BLOCK char
        format's font. The room there is the document margin + the list indent,
        fixed at 26px, so from ~28pt the viewport cut the marker off and at 96pt
        it vanished (review 2026-11 K-12). 0 for anything that fits with
        LIST_MARKER_GAP to the edge — up to ~24pt lists look exactly as before; a
        bigger one gets just enough, like a hanging indent in Word."""
        lst = block.textList()
        if lst is None:
            return 0.0
        doc = self.document()
        fm = QFontMetrics(block.charFormat().font())
        style = lst.format().style()
        if style in (QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListCircle,
                     QTextListFormat.Style.ListSquare):
            width = fm.lineSpacing() // 3
        else:
            width = fm.horizontalAdvance(lst.itemText(block))
        over = fm.horizontalAdvance(" ") + width + LIST_MARKER_GAP - (
            doc.documentMargin() + lst.format().indent() * doc.indentWidth())
        return float(math.ceil(over)) if over > 0 else 0.0

    def _apply_check_margins(self):
        """Give every checklist line a small base left margin so lists don't sit
        flush at the edge, a list line the room its marker needs
        (_list_marker_margin), and strip it from every other line. One idempotent
        sweep keeps the inset right across create / exit / indent / resize /
        reload — merge (not set) so each line's indent level survives, and write
        only what differs (no empty undo steps). Code lines keep their own inset
        (CODE_BLOCK_MARGIN): this sweep used to zero it (review 2026-11 K-13).

        A run of consecutive list lines shares ONE margin — the room its biggest
        marker needs. Per-line room pushed a 48pt item's text right of its 13pt
        neighbours' and could even out-indent a nested sub-list (K-15); markers
        keep their own size, right next to their own text.

        A list line's marker FORMAT is cleaned here too (_clean_marker_format).

        A checklist row HANGS: its margin also takes the box's drawn width and
        its first line is pulled back by as much (text indent), so the box stays
        where it was and every further line — a wrap or a Shift+Enter line —
        starts under the TEXT, as in a bullet item (user decision 2026-11-29).
        A plain space after its box becomes CHECK_SPACE here (old notes, pasted
        rows): a plain one let a long word leave the box alone on its line."""
        doc = self.document()
        self._check_spaces_unbreakable()
        plan = []          # [block, wanted margin, wanted text indent], code lines left out
        run = []           # indices into plan of the current run of list lines
        def close_run():
            room = max(plan[i][1] for i in run)
            for i in run:
                plan[i][1] = room
            run.clear()
        b = doc.begin()
        while b.isValid():
            if run and self._table_edge_above(b.blockNumber()):
                close_run()        # a list ends with its cell (O-115)
            if self._is_code_block(b):
                if run: close_run()
                b = b.next()
                continue
            if self._is_check_line(b.text()):
                if run: close_run()
                hang = self._box_hang(b)
                plan.append([b, CHECK_LEFT_MARGIN + hang, -hang])
            else:
                # Only OUR hanging indent goes (negative); a pasted paragraph's
                # own first-line indent stays.
                ti = b.blockFormat().textIndent()
                plan.append([b, self._list_marker_margin(b), 0.0 if ti < 0 else ti])
                if b.textList() is not None:
                    run.append(len(plan) - 1)
                elif run:
                    close_run()
            b = b.next()
        if run: close_run()

        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for b, want, indent in plan:
            c = QTextCursor(doc)
            c.setPosition(b.position())
            bf = c.blockFormat()
            if abs(bf.leftMargin() - want) > 1e-6 or abs(bf.textIndent() - indent) > 1e-6:
                mbf = QTextBlockFormat()
                mbf.setLeftMargin(want)
                mbf.setTextIndent(indent)
                c.mergeBlockFormat(mbf)
            if b.textList() is not None:
                self._clean_marker_format(b)
        edit.endEditBlock()

    def _box_hang(self, block) -> float:
        """Width the box and its space take on a checklist row AS DRAWN — the
        highlighter lays the box out bigger (box_display_format), so the stored
        format alone would leave further lines short of the text."""
        text = block.text()
        doc_font = self.document().defaultFont()
        shown = QTextCharFormat(block.begin().fragment().charFormat())
        shown.merge(self._ink_hl.box_display_format(block))
        w = QFontMetricsF(shown.font().resolve(doc_font)).horizontalAdvance(text[0])
        if self._box_len(text) == 2:
            c = QTextCursor(block)
            c.setPosition(block.position() + 2)        # format of the char before: the space
            w += QFontMetricsF(c.charFormat().font().resolve(doc_font)).horizontalAdvance(text[1])
        return w

    def _check_spaces_unbreakable(self):
        """A plain space after a checklist box → CHECK_SPACE, in its own format.
        Cursors keep their place (same length; one at the text start moves past
        the new space, as it stood past the old one)."""
        doc = self.document()
        b = doc.begin()
        while b.isValid():
            t = b.text()
            if self._is_check_line(t) and t[1:2] == " ":
                c = QTextCursor(doc)
                c.setPosition(b.position() + 1)
                c.setPosition(b.position() + 2, QTextCursor.MoveMode.KeepAnchor)
                c.insertText(CHECK_SPACE, c.charFormat())
            b = b.next()

    # The note inks (light / dark note) and the legacy done grey: never a colour
    # the user picked (they are not in the text palette).
    _LEAKED_MARKER_COLOURS = frozenset(c.lower() for c in
                                       (DARK_INK.text, LIGHT_INK.text, _CHECK_DONE_COLOR))

    def _clean_marker_format(self, block):
        """Drop a LEAKED colour / done look from a list line's block char format.
        Qt draws a number ("1.", "a.") in that format's colour — a disc always in
        the palette's — and the highlighter's dark look can't reach it. Leaving a
        checklist (Enter, Enter) carried the row's explicit ink, or a ticked row's
        fade + strike, into the next line, so a list started there drew "1." in
        #333333 on a dark note (invisible) or struck through (review 2026-11
        K-64/K-65); old dark builds saved #f0f0f0 there. A colour the user picked
        stays. Writes only on a real leak (no empty undo steps)."""
        f = block.charFormat()
        if f.foreground().style() == Qt.BrushStyle.NoBrush:
            return
        col = f.foreground().color()
        done = col.alpha() < 255 or col.name().lower() == _CHECK_DONE_COLOR
        if not done and col.name().lower() not in self._LEAKED_MARKER_COLOURS:
            return
        nf = QTextCharFormat(f)
        nf.clearForeground()
        if done:
            nf.clearProperty(QTextFormat.Property.FontStrikeOut)
        QTextCursor(block).setBlockCharFormat(nf)

    def _alt_move_subtree(self, bn: int, step: int):
        """Alt+↑/↓: the item WITH its sub-items swaps places with the neighbouring
        item of the same level (and that one's sub-items) — as a drag does (O-57,
        review 2026-12; user: option A; K-54 „an item carries its sub-items”).
        At the first/last sub-item under its parent nothing happens (Shift+Tab
        takes it out) — it never lands inside another item's subtree. A top-level
        item still steps over a plain line, as before. It stops at a table, and
        at its cell's edge (K-214)."""
        lvl = self._check_indent(bn)
        a, b = bn, (self._descendants(bn) or [bn])[-1]
        doc = self.document()
        if step > 0:
            nxt = b + 1
            if nxt >= doc.blockCount() or self._table_edge_above(nxt):
                return
            n_lvl = self._check_indent(nxt)
            if n_lvl == lvl:
                end = (self._descendants(nxt) or [nxt])[-1]
            elif n_lvl is None and lvl == 0:
                end = nxt                         # a plain line: one line
            else:
                return                            # end of the parent's sub-items
            self.move_range(a, b, end + 1, keep_cursor=True)
            return
        p = a - 1
        while p >= 0 and (self._indent_above(p + 1) or 0) > lvl:
            p -= 1                                # the sibling's sub-items
        if p < 0 or self._table_edge_above(p + 1):
            return
        p_lvl = self._check_indent(p)
        if p_lvl == lvl or (p_lvl is None and lvl == 0 and p == a - 1):
            self.move_range(a, b, p, keep_cursor=True)

    def _handle_checklist_keys(self, event) -> bool:
        """Keys that act on a checklist line: Alt+↑/↓ reorders, Tab/Shift+Tab
        indents/outdents (sub-items), and Backspace/Delete never eat an unchecked
        item's marker. (Deleting a *checked* item is _handle_locked_check_keys.)
        Returns True when handled."""
        cur = self.textCursor()
        block = cur.block()
        key, mods = event.key(), event.modifiers()
        if (key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and cur.hasSelection()
                and any(self._is_check_line(b.text()) for b in self._selected_blocks())):
            # Tab indents the selection's checklist rows whichever end the caret
            # is at. With the caret on a plain line below a ☑ row Qt replaced the
            # selection with a tab — the locked row cut and joined (review
            # 2026-11 K-89; a tab isn't "printable", so the lock guard let it by).
            self._indent_check_rows(+1 if key == Qt.Key.Key_Tab else -1)
            return True
        if not self._is_check_line(block.text()):
            return False
        if (mods & Qt.KeyboardModifier.AltModifier) and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._alt_move_subtree(block.blockNumber(), -1 if key == Qt.Key.Key_Up else 1)
            return True
        if key == Qt.Key.Key_Tab:
            self._indent_check_rows(+1)
            return True
        if key == Qt.Key.Key_Backtab:
            self._indent_check_rows(-1)
            return True
        # Unchecked item: treat the box like a list marker. On an EMPTY item either
        # key drops the box and the line goes plain (mirrors Enter). While the line
        # still has text, neither key may eat the "☐ " prefix — Backspace removes
        # the char BEFORE the caret (so guard <= the text start), Delete the one AT
        # it (guard < the text start, or typing/deleting real text would break).
        if (key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete)
                and not cur.hasSelection()):
            text = block.text()
            skip = self._box_len(text)
            limit = block.position() + skip
            if key == Qt.Key.Key_Backspace and block.position() < cur.position() <= limit:
                # At the text start: the box goes, the text stays in its place —
                # like Backspace at the start of a bullet item; the next one
                # moves it to the edge (user request 2026-11-23).
                self._drop_check_marker(block, keep_text=True)
                return True
            if text[skip:].strip() == "":
                self._drop_check_marker(block)
                return True
            if (cur.position() <= limit if key == Qt.Key.Key_Backspace
                    else cur.position() < limit):
                return True          # protect the marker; the text stays put
        return False

    def _handle_bullet_tab(self, event) -> bool:
        """Tab / Shift+Tab on a bullet item: one level in / out, keeping its
        style — the way to a sub-list with the SAME markers (review 2026-11
        K-50, user decision 2026-11-27 "A + Tab"; picking another style in a
        list still makes a sub-list). Qt typed a tab character.

        Every selected item moves, each with its sub-items (K-53, K-54 — user
        2026-11-29). Tab moves the selection as a whole or not at all: it needs
        an item above at least as deep as the first one, no level past 6.
        Shift+Tab takes out what can go out — an item on top stays (as Word). A move that can't happen is
        swallowed and writes nothing (no empty Ctrl+Z, K-7). Returns True when
        handled."""
        key = event.key()
        if key not in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            return False
        block = self.textCursor().block()
        if block.textList() is None:
            return False
        delta = 1 if key == Qt.Key.Key_Tab else -1
        roots = [b for b in self._selected_blocks() if b.textList() is not None] or [block]
        # Each run of list lines around the selected items is relinked on its
        # own (a plain line between two lists separates them, and so does a
        # table's edge: a list ends with its cell, O-113).
        runs = []                             # [(region, level, moved)]
        for r in roots:
            if runs and r.blockNumber() in runs[-1][1]:
                runs[-1][3].append(r)
                continue
            first = last = r
            while (first.previous().isValid() and first.previous().textList() is not None
                   and not self._table_edge_above(first.blockNumber())):
                first = first.previous()
            while (last.next().isValid() and last.next().textList() is not None
                   and not self._table_edge_above(last.blockNumber() + 1)):
                last = last.next()
            region, b = [], first
            while b.isValid():
                region.append(b)
                if b == last:
                    break
                b = b.next()
            level = {x.blockNumber(): x.textList().format().indent() for x in region}
            runs.append((region, level, set(), [r]))
        for region, level, moved, run_roots in runs:
            if delta < 0:                     # Shift+Tab: what is on top stays
                run_roots[:] = [r for r in run_roots if level[r.blockNumber()] > 1]
            for r in run_roots:               # each root with its sub-items
                bn = r.blockNumber()
                moved.add(bn)
                nxt = bn + 1
                while nxt in level and level[nxt] > level[bn]:
                    moved.add(nxt)
                    nxt += 1
            if delta > 0:
                top = run_roots[0]
                above = top.previous()
                if (above.blockNumber() not in level
                        or level[above.blockNumber()] < level[top.blockNumber()]
                        or max(level[m] for m in moved) + 1 > 6):
                    return True
        if not any(moved for _, _, moved, _ in runs):
            return True                       # nothing can go out
        step = self._begin_user_step()   # Ctrl+Z keeps the caret on this item
        for region, level, moved, _ in runs:
            self._relink_lists(region, {bn: lvl + (delta if bn in moved else 0)
                                        for bn, lvl in level.items()})
        self._apply_check_margins()       # marker room of the levels left / joined
        step.endEditBlock()
        return True

    def _relink_lists(self, region, target):
        """Give every line of a run of list lines the list of its TARGET level
        (block number → level), as an outline: an item belongs to the list of
        its level under the nearest shallower item above it. A list keeps its
        lines where it already fits, so untouched parts stay as they are; a line
        whose list was left behind (an item went out of the middle of a
        sub-list) starts a new list in that list's style and counts from 1
        again (K-55). QTextList.add moves a line without touching its block
        indent (measured)."""
        stack = []        # [(level, QTextList)] — the open lists, shallow → deep
        closed = set()    # objectIndex of lists closed above in this walk
        for b in region:
            n = target[b.blockNumber()]
            while stack and stack[-1][0] > n:
                closed.add(stack.pop()[1].objectIndex())
            own = b.textList()
            top = stack[-1][1] if stack and stack[-1][0] == n else None
            if (own.format().indent() == n
                    and own.objectIndex() not in closed):
                if top is None or top.objectIndex() != own.objectIndex():
                    if top is not None:          # two lists side by side: keep both
                        closed.add(stack.pop()[1].objectIndex())
                    stack.append((n, own))
                continue                         # already where it belongs
            if top is not None:
                top.add(b)
            else:
                fmt = QTextListFormat(own.format())
                fmt.setIndent(n)
                stack.append((n, QTextCursor(b).createList(fmt)))

    def _indent_check_rows(self, delta: int):
        """Tab / Shift+Tab in a checklist: every selected row moves, each with
        its sub-items (review 2026-11 K-53, K-54 — Tab moved only the caret's
        row and left its sub-items behind, Shift+Tab left them two levels
        under). Tab moves them as a whole or not at all: it needs a checklist
        row above at least as deep as the first one (K-49), no level past 6.
        Shift+Tab takes out what can go out — a row on top stays. Nothing
        written when nothing moves (K-7)."""
        doc = self.document()
        roots = [b for b in self._selected_blocks() if self._is_check_line(b.text())]
        if not roots:
            roots = [self.textCursor().block()]
        moved = set()
        for r in roots:
            moved.add(r.blockNumber())
            moved.update(self._descendants(r.blockNumber()))
        ind = {bn: self._check_indent(bn) for bn in moved}
        if delta > 0:
            top = roots[0].blockNumber()
            above = self._indent_above(top)
            if above is None or above < ind[top] or max(ind.values()) + 1 > 6:
                return
        else:                                 # Shift+Tab: what is on top stays
            moved = set()
            for r in roots:
                if ind[r.blockNumber()] > 0:
                    moved.add(r.blockNumber())
                    moved.update(self._descendants(r.blockNumber()))
            if not moved:
                return
        c = self._undo_anchor()
        c.beginEditBlock()
        for bn in sorted(moved):
            bc = QTextCursor(doc.findBlockByNumber(bn))
            bf = bc.blockFormat()
            bf.setIndent(ind[bn] + delta)
            bc.setBlockFormat(bf)
        self._reconcile_checklist()
        c.endEditBlock()

    def _delete_joins_check_row(self, event) -> bool:
        """Delete / Ctrl+Delete at the end of a line whose NEXT line is a
        checklist row: that row's text joins this line and its box goes — like
        Delete above a bullet item ("b1" + "b2" → "b1b2"). Qt joined the whole
        row, box included: "naslov☐ kruh" (review 2026-11 K-25). An EMPTY line
        keeps Qt's join (the row moves up whole); a checked row below never
        gets here (_handle_locked_check_keys refuses the join). Across a table's
        edge nothing joins, so the box stays (review 2026-12 K-218)."""
        if event.matches(QKeySequence.StandardKey.Cut) or not (
                event.key() == Qt.Key.Key_Delete
                or event.matches(QKeySequence.StandardKey.DeleteEndOfWord)):
            return False
        cur = self.textCursor()
        block = cur.block()
        nxt = block.next()
        if (cur.hasSelection() or not cur.atBlockEnd() or block.text() == ""
                or not nxt.isValid() or self._check_text_start(nxt) is None
                or self._table_edge_above(nxt.blockNumber())):
            return False
        step = self._begin_user_step()   # Ctrl+Z keeps the caret here
        c = QTextCursor(self.document())
        c.setPosition(nxt.position())
        c.setPosition(self._check_text_start(nxt), QTextCursor.MoveMode.KeepAnchor)
        c.removeSelectedText()           # the box and its space
        c.deletePreviousChar()           # the line break: the text joins
        self._promote_orphans()          # its sub-items may have lost their parent
        self._reconcile_checklist()
        self._apply_check_margins()
        step.endEditBlock()
        return True

    # ── checked rows are locked ─────────────────────────────────────────────────
    # A ticked item is "done": its text is frozen until it's unticked (click the
    # box). Typing, paste, IME, drop and drag-out are refused; any delete
    # that reaches the row removes it WHOLE, never leaving a bare "☑ " box or a
    # cut-off "☑ mli" — and a cut does the same, copying that whole row.
    # Structure stays free — Enter at its end/start, Tab, Alt+↑/↓,
    # drag-reorder by the box.
    def _is_locked_block(self, block) -> bool:
        return block.isValid() and block.text()[:1] == CHECK_DONE

    def _locked_blocks_touching(self, start: int, end: int):
        """Checked rows the range [start, end] touches, edges INCLUDED: a caret
        anywhere on the row (box and end too), or a selection that merely ends at
        the row's start / begins at its end — replacing that selection would
        remove the line break and merge text into the row."""
        out = []
        b = self.document().findBlock(start)
        while b.isValid() and b.position() <= end:
            if self._is_locked_block(b):
                out.append(b)
            b = b.next()
        return out

    def touches_locked_check(self, cursor=None) -> bool:
        cur = cursor or self.textCursor()
        return any(self._locked_blocks_touching(start, end)
                   for start, end, _ in self.selected_ranges(cur))

    @contextmanager
    def done_look_kept(self):
        """Run a formatting action, then put the done look (strike + faded
        colour, _set_done_look) back on every checked row: formatting reaches a
        checked row like any other text — select-all + Bold/colour/size/code/
        bullet includes the done items — but it stays visibly done, and a colour
        picked for it shows (faded) once it's unchecked. Rows are found AFTER the
        action, so it may change the text freely. One edit block → one undo
        step. (Until 2026-11-22 checked rows were frozen instead: snapshot →
        action → restore — select-all + Bold left the done items thin.)

        No checked row → no edit block at all: endEditBlock emits
        contentsChanged even when nothing changed (a spurious textChanged → save).
        On an empty note that once fired _on_text_changed's "user deleted
        everything" reset and wiped the typing format just set — fixed at the
        source there (review 2026-11 K-4)."""
        doc = self.document()
        b = doc.begin()
        while b.isValid() and not self._is_locked_block(b):
            b = b.next()
        if not b.isValid():
            yield
            return
        edit = self._undo_anchor()
        edit.beginEditBlock()
        try:
            yield
        finally:
            b = doc.begin()
            while b.isValid():
                if self._is_locked_block(b):
                    skip = self._box_len(b.text())
                    # Only rows the action actually changed: Qt records a write
                    # as an undo step even when nothing changes, so re-applying
                    # it everywhere left an empty Ctrl+Z (and a "modified" note)
                    # after e.g. Ctrl+B with no selection.
                    if self._lacks_done_look(b, b.position() + skip):
                        self._set_done_look(b, b.position() + skip, True)
                b = b.next()
            edit.endEditBlock()
            self.viewport().update()

    def _lacks_done_look(self, block, body_start: int) -> bool:
        """True if some body run of a checked row isn't struck through or isn't
        an own colour at the done alpha — i.e. _set_done_look would change it."""
        body_end = block.position() + block.length() - 1
        it = block.begin()
        while not it.atEnd():
            f = it.fragment()
            it += 1
            if f.position() + f.length() <= body_start or f.position() >= body_end:
                continue
            cf = f.charFormat()
            brush = cf.foreground()
            if (not cf.fontStrikeOut() or brush.style() == Qt.BrushStyle.NoBrush
                    or brush.color().alpha() != _DONE_ALPHA):
                return True
            if cf.hasProperty(_OWN_STRIKE_MARK) and \
                    cf.underlineColor().rgba() != brush.color().rgba():
                return True               # recoloured: its strike would stand out (K-51)
        return False

    def _handle_locked_check_keys(self, event) -> bool:
        """Key handling for checked rows. Returns True when the key was handled
        (or swallowed); False lets it through — also for every key that doesn't
        touch a checked row, and for navigation/copy/undo/Tab/Alt+↑↓ on one."""
        SK = QKeySequence.StandardKey
        key, mods = event.key(), event.modifiers()
        cur = self.textCursor()
        if (key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete)
                or event.matches(SK.DeleteStartOfWord) or event.matches(SK.DeleteEndOfWord)
                or event.matches(SK.DeleteEndOfLine)):
            if event.matches(SK.Cut):            # Shift+Delete is Cut, not a delete
                return self._cut_touching_locked()
            backward = key == Qt.Key.Key_Backspace or event.matches(SK.DeleteStartOfWord)
            return self._delete_touching_locked(cur, backward)
        if not self.touches_locked_check():
            return False
        if event.matches(SK.Cut):
            return self._cut_touching_locked()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            # Only a caret at the row's end (fresh item below) or at its start, up
            # to the box (row pushed down) — _handle_checklist_enter does those.
            # Anywhere else Enter would split the frozen text; Shift+Enter would
            # put a line break inside it.
            if cur.hasSelection() or (mods & Qt.KeyboardModifier.ShiftModifier):
                return True
            blk = cur.block()
            text = blk.text()
            skip = self._box_len(text)
            p = cur.position()
            return not (p == self._line_end(blk) or p <= blk.position() + skip)
        ctrl_only = (mods & Qt.KeyboardModifier.ControlModifier
                     and not mods & Qt.KeyboardModifier.AltModifier)
        if event.text() and event.text().isprintable() and not ctrl_only:
            return True                          # typing into a checked row
        return False

    def _cut_touching_locked(self) -> bool:
        """Cut (Ctrl+X, Shift+Delete, the context menu's Cut) on a selection that
        touches a checked row = Delete + clipboard: exactly what Delete removes
        (the row whole, an edge-touching selection trimmed) goes, and exactly
        that is copied — what disappears is what pastes back (user 2026-11-25;
        until then cut did nothing there, though Delete took the row). False =
        no checked row involved, Qt's own cut runs. A caret alone cuts nothing,
        as in Qt."""
        cur = self.textCursor()
        if not self.touches_locked_check(cur):
            return False
        if cur.hasSelection():
            self._delete_touching_locked(cur, backward=False, copy=True)
        return True

    def _copy_range(self, start: int, end: int):
        """Put [start, end) on the clipboard exactly as Ctrl+C on that selection
        would (createMimeDataFromSelection reads the widget's cursor, K-30 box
        included). The user's cursor is put back before anything is deleted, so
        the edit block opens where Delete's would — same Ctrl+Z caret."""
        mine = self.textCursor()
        tmp = QTextCursor(self.document())
        tmp.setPosition(start)
        tmp.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        blocked = self.blockSignals(True)     # no toolbar refresh for a transient selection
        try:
            self.setTextCursor(tmp)
            QApplication.clipboard().setMimeData(self.createMimeDataFromSelection())
            self.setTextCursor(mine)
        finally:
            self.blockSignals(blocked)

    def _delete_touching_locked(self, cur, backward: bool, copy: bool = False) -> bool:
        """Backspace/Delete-like keys. No selection: on a checked row → delete the
        row; merging a NON-empty neighbour into one → refused (an empty neighbour
        line may go: Qt then keeps the checked row's format). With a selection:
        any checked row it overlaps is taken whole; one it only touches at an edge
        is left alone (the selection is trimmed off that line break). copy (cut):
        the final range goes to the clipboard first — before the extra line
        break taken below, which only closes the gap."""
        doc = self.document()
        if not cur.hasSelection():
            blk = cur.block()
            if self._is_locked_block(blk):
                self._delete_whole_line(blk)
                return True
            p = cur.position()
            if backward and p == blk.position():
                if blk.textList() is not None or blk.blockFormat().indent() > 0:
                    return False     # takes the bullet / a level off, joins nothing (K-222)
                return self._is_locked_block(blk.previous()) and blk.text() != ""
            if not backward and p == blk.position() + blk.length() - 1:
                return self._is_locked_block(blk.next()) and blk.text() != ""
            return False
        s, e = cur.selectionStart(), cur.selectionEnd()
        if cur.hasComplexSelection():
            # Cells of a table are taken whole as it is: nothing to widen or trim,
            # and s..e holds the cells beside a column too (K-221).
            if not self.touches_locked_check(cur):
                return False
            if copy:
                self._copy_range(s, e)
            step = self._begin_user_step()
            cur.removeSelectedText()
            self._reconcile_checklist()
            self._apply_check_margins()
            step.endEditBlock()
            self.setTextCursor(cur)
            return True
        if not self._locked_blocks_touching(s, e):
            return False
        whole = []                               # checked rows taken whole
        changed = True
        while changed:                           # widening can reach the next row
            changed = False
            for b in self._locked_blocks_touching(s, e):
                bs, be = b.position(), b.position() + b.length() - 1
                if s < be and e > bs:            # overlaps the row → take it whole
                    if s > bs or e < be:
                        s, e = min(s, bs), max(e, be)
                        changed = True
                    if b.blockNumber() not in whole:
                        whole.append(b.blockNumber())
                elif s < e and e == bs:          # ends at its start: keep the break
                    e -= 1
                    changed = True
                elif s < e and s == be:          # starts at its end: keep the break
                    s += 1
                    changed = True
        if s >= e:
            return True                          # nothing deletable is left
        if copy:
            self._copy_range(s, e)
        first, last = doc.findBlock(s), doc.findBlock(e)
        if (len(whole) == 1 and first.blockNumber() == last.blockNumber() == whole[0]
                and s == first.position() and e == first.position() + first.length() - 1):
            self._delete_whole_line(first)       # just this row: promotes its children
            return True
        if whole and s == first.position() and e == last.position() + last.length() - 1:
            # Whole lines: take one line break too, or an empty line is left.
            # Not a table's edge — Qt took the table (K-214).
            if e < doc.characterCount() - 1 and doc.characterAt(e) == "\u2029":
                e += 1
            elif s > 0 and doc.characterAt(s - 1) == "\u2029":
                s -= 1
        c = self._undo_anchor()
        c.beginEditBlock()
        c.setPosition(s)
        c.setPosition(e, QTextCursor.MoveMode.KeepAnchor)
        c.removeSelectedText()
        self._reconcile_checklist()
        self._apply_check_margins()
        c.endEditBlock()
        self.setTextCursor(c)
        return True

    def _drop_check_marker(self, block, keep_text: bool = False):
        """Turn a checklist line back into a plain line: remove the "☐ " marker.
        Enter / Delete on an empty item: reset the char format and exit to the
        left margin. keep_text (Backspace at the text start, empty or not):
        only the "☐ " goes, the text keeps its own format AND its place — one
        indent level in, as Qt leaves a bullet item it takes out of a list; the
        next Backspace (Qt's own rule) moves it to the edge. Sub-items left with
        no parent move up a level in the same undo step."""
        doc = self.document()
        c = self._undo_anchor()
        c.beginEditBlock()
        c.setPosition(block.position())
        if keep_text:
            text = block.text()
            skip = self._box_len(text)
            c.setPosition(block.position() + skip, QTextCursor.MoveMode.KeepAnchor)
            c.removeSelectedText()
        else:
            c.movePosition(QTextCursor.MoveOperation.EndOfBlock,
                           QTextCursor.MoveMode.KeepAnchor)
            c.removeSelectedText()
            c.setCharFormat(self._plain_format())
        bf = c.blockFormat()                # exit to the left margin, like bullets
        bf.setIndent(bf.indent() + 1 if keep_text else 0)
        c.setBlockFormat(bf)
        if keep_text:
            self._promote_orphans()   # its children lost their parent
        self._reconcile_checklist()   # this line is no longer a checklist item
        self._apply_check_margins()   # this line is plain now → clear its inset
        c.endEditBlock()
        self.setTextCursor(c)

    def _delete_whole_line(self, block):
        """Remove an entire line (and close the gap) — used when Backspace/Delete
        is pressed on a checked item. Deleting a checklist PARENT promotes its
        descendants one indent level (shift the whole subtree left by one) so they
        take the parent's place instead of being left indented under nothing."""
        doc = self.document()
        bn, total = block.blockNumber(), doc.blockCount()
        n_desc = len(self._descendants(bn)) if self._is_check_line(block.text()) else 0
        step = self._begin_user_step()   # Ctrl+Z puts the caret back on this row
        c = QTextCursor(doc)
        if bn < total - 1 and not self._table_edge_above(bn + 1):
            c.setPosition(block.position())
            c.setPosition(self._line_end(block), QTextCursor.MoveMode.KeepAnchor)
            c.removeSelectedText()
            c.deleteChar()                # pull the next line up
        else:                             # last line, or a table's edge below (O-112)
            joins = bn > 0 and not self._table_edge_above(bn)
            self._remove_block_range(bn, bn)
            left = doc.findBlockByNumber(bn - 1 if joins else bn)
            c.setPosition(self._line_end(left))
        # Promote the former subtree: after the delete its lines sit at bn..bn+n-1.
        for i in range(n_desc):
            d = doc.findBlockByNumber(bn + i)
            if not d.isValid() or not self._is_check_line(d.text()):
                break
            dc = QTextCursor(doc)
            dc.setPosition(d.position())
            bf = dc.blockFormat()
            bf.setIndent(max(0, bf.indent() - 1))
            dc.setBlockFormat(bf)
        self._reconcile_checklist()   # removing a child can complete/uncomplete its parent
        step.endEditBlock()
        self.setTextCursor(c)

    # ── reorder (Alt+↑/↓ and drag) ──────────────────────────────────────────────
    def _block_fragment(self, block):
        c = QTextCursor(self.document())
        c.setPosition(block.position())
        c.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        return c.selection()

    def _block_fmt(self, block):
        c = QTextCursor(self.document())
        c.setPosition(block.position())
        return QTextBlockFormat(c.blockFormat())

    def _replace_block_at(self, pos: int, frag, blk_fmt):
        doc = self.document()
        c = QTextCursor(doc)
        c.setPosition(pos)
        c.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        c.removeSelectedText()
        c.insertFragment(frag)
        c.setBlockFormat(blk_fmt)

    def _swap_adjacent(self, i: int, j: int):
        """Swap two adjacent blocks (content + block format, e.g. indent)."""
        if j < i:
            i, j = j, i                  # ensure i < j (== i+1)
        doc = self.document()
        bi, bj = doc.findBlockByNumber(i), doc.findBlockByNumber(j)
        if not bi.isValid() or not bj.isValid():
            return
        pi, pj = bi.position(), bj.position()
        fragI, fmtI = self._block_fragment(bi), self._block_fmt(bi)
        fragJ, fmtJ = self._block_fragment(bj), self._block_fmt(bj)
        # Rewrite the later block first so the earlier position stays valid.
        self._replace_block_at(pj, fragI, fmtI)
        self._replace_block_at(pi, fragJ, fmtJ)

    def move_block(self, src_bn: int, dst_bn: int, keep_cursor: bool = False):
        """Move the block at src_bn to dst_bn by walking adjacent swaps (small
        lists, so cost is negligible) — preserves each line's formatting/indent."""
        doc = self.document()
        if dst_bn < 0 or dst_bn >= doc.blockCount() or src_bn == dst_bn:
            return
        step = 1 if dst_bn > src_bn else -1
        cur = self._undo_anchor()
        cur.beginEditBlock()
        bn = src_bn
        while bn != dst_bn:
            self._swap_adjacent(bn, bn + step)
            bn += step
        # A sub-item moved past a plain line has no parent there (review
        # 2026-11 K-60, tester): up a level in the same step. (A swap keeps the
        # line count, so the deferred promotion doesn't see it.)
        self._promote_orphans()
        self._reconcile_checklist()   # reordering changes subtree membership
        self.normalize_checkboxes()   # inside the block: one Ctrl+Z (K-22)
        cur.endEditBlock()
        if keep_cursor:
            c = QTextCursor(doc)
            c.setPosition(doc.findBlockByNumber(dst_bn).position())
            c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            self.setTextCursor(c)

    def _reset_drag(self):
        self._press_pos = None
        self._locked_drag = False
        self._drag_block = None
        self._dragging = False
        self._drag_span = None

    def _remove_block_range(self, a: int, b: int):
        """Delete blocks a..b inclusive, with one separator to close the gap: the
        one below, else the one above. A table's edge is no separator (K-214) —
        between two of them an empty plain line stays."""
        doc = self.document()
        below = b < doc.blockCount() - 1 and not self._table_edge_above(b + 1)
        above = a > 0 and not self._table_edge_above(a)
        c = QTextCursor(doc)
        if below:
            c.setPosition(doc.findBlockByNumber(a).position())
            c.setPosition(doc.findBlockByNumber(b + 1).position(), QTextCursor.MoveMode.KeepAnchor)
            c.removeSelectedText()
            return
        left = doc.findBlockByNumber(a - 1 if above else a)        # the line that stays
        fmt = left.blockFormat() if above else QTextBlockFormat()
        c.setPosition(self._line_end(left) if above else left.position())
        c.setPosition(self._line_end(doc.findBlockByNumber(b)), QTextCursor.MoveMode.KeepAnchor)
        c.removeSelectedText()
        c.setBlockFormat(fmt)          # Qt can leave it the removed row's

    def _insert_blocks_at_gap(self, gap: int, captured, after: bool = False):
        """captured = [(text_fragment, block_format), …]. Insert as new blocks so
        they occupy indices [gap .. gap+len-1]; neighbouring blocks keep format.
        Two phases: insert the text as blocks, then assign block formats by index
        (simpler and more robust than juggling formats during the split).
        after: below line gap-1 — at a table's edge line `gap` is on its other side."""
        doc = self.document()
        total = doc.blockCount()
        gap = max(0, min(gap, total))
        fmts = [bfmt for _, bfmt in captured]
        n = len(captured)
        after = after or gap >= total
        neighbor_fmt = (None if after else
                        QTextCursor(doc.findBlockByNumber(gap)).blockFormat())

        c = QTextCursor(doc)
        if after:                                # append below line gap-1
            c.setPosition(self._line_end(doc.findBlockByNumber(gap - 1)))
            for frag, _ in captured:
                c.insertBlock()
                c.insertFragment(frag)
        else:                                    # insert before block `gap`
            c.setPosition(doc.findBlockByNumber(gap).position())
            for frag, _ in captured:
                c.insertFragment(frag)
                c.insertBlock()

        for k in range(n):                       # phase 2: formats by index
            blk = doc.findBlockByNumber(gap + k)
            if blk.isValid():
                QTextCursor(blk).setBlockFormat(fmts[k])
        if neighbor_fmt is not None:
            blk = doc.findBlockByNumber(gap + n)
            if blk.isValid():
                QTextCursor(blk).setBlockFormat(neighbor_fmt)

    def move_range(self, a: int, b: int, dst: int, keep_cursor: bool = False):
        """Move the contiguous block range [a..b] so it is inserted before block
        index `dst` (a gap index). No-op if dst falls inside the range. Used to
        drag a whole subtree (parent + descendants) as one unit. The range stays
        outside tables, or in its own cell (K-214): at a table's edge it goes to
        the side it came from, and nowhere when neither side is."""
        doc = self.document()
        total = doc.blockCount()
        if not (0 <= a <= b < total) or (a <= dst <= b + 1):
            return
        cell = table_cell(doc.findBlockByNumber(a))
        here = dst < total and table_cell(doc.findBlockByNumber(dst)) == cell
        if not here and table_cell(doc.findBlockByNumber(dst - 1)) != cell:
            return
        captured = []
        for bn in range(a, b + 1):
            blk = doc.findBlockByNumber(bn)
            sel = QTextCursor(doc)
            sel.setPosition(blk.position())
            sel.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            captured.append((sel.selection(), self._block_fmt(blk)))

        cur = self._undo_anchor()
        cur.beginEditBlock()
        self._remove_block_range(a, b)
        dst_after = dst - (total - doc.blockCount()) if dst > b else dst
        self._insert_blocks_at_gap(dst_after, captured, after=not here)
        self.normalize_checkboxes()   # inside the block: one Ctrl+Z (K-22)
        self._reflow_code_spacing()   # moved past a code block's edge (O-96)
        cur.endEditBlock()
        if keep_cursor:
            tgt = doc.findBlockByNumber(min(dst_after, doc.blockCount() - 1))
            c = QTextCursor(doc)
            c.setPosition(tgt.position())
            c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            self.setTextCursor(c)

    # ── drag visuals (ghost + insertion line) ───────────────────────────────────
    def _ensure_overlay(self):
        if self._drag_overlay is None:
            self._drag_overlay = _DragOverlay(self.viewport())
        return self._drag_overlay

    def _block_viewport_span(self, block):
        """(top, bottom) Y of a block in viewport coordinates."""
        c = QTextCursor(block)
        top = self.cursorRect(c).top()
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        bottom = self.cursorRect(c).bottom()
        return top, bottom

    def _gap_y(self, ins: int) -> int:
        """Viewport Y of gap `ins` (top of block ins, or bottom of the last)."""
        doc = self.document()
        total = doc.blockCount()
        if ins >= total:
            _, bottom = self._block_viewport_span(doc.findBlockByNumber(total - 1))
            return bottom
        top, _ = self._block_viewport_span(doc.findBlockByNumber(max(0, ins)))
        return top

    def _drop_lines(self, block, cell):
        """(first, last) line a row dragged in `cell` (None: outside tables) can
        be dropped above or below when the pointer is on `block`: that line, or
        the whole table it stands in. None = not in that cell at all."""
        doc = self.document()
        first = block
        while table_cell(first) != cell:
            table = QTextCursor(first).currentTable()
            if table is None:
                return None
            before = doc.findBlock(table.firstPosition() - 1)      # in front of the table
            if table_cell(before) == cell:
                return doc.findBlock(table.firstPosition()), doc.findBlock(table.lastPosition())
            first = before
        return block, block

    def _drop_boundary(self, y: int):
        """For a viewport y, return (insertion_gap, line_y). When a subtree is
        being dragged, the gap is clamped to lie outside the dragged range so a
        subtree can't be dropped inside itself — and to where it may go: not into
        a table, nor out of its cell (K-214)."""
        doc = self.document()
        cell, x, own = None, 8, None
        if self._drag_span is not None:
            own = doc.findBlockByNumber(self._drag_span[0])
            cell = table_cell(own)
        if cell is not None:
            x = int(doc.documentLayout().blockBoundingRect(own).x()
                    - self.horizontalScrollBar().value()) + 1
        found = self._drop_lines(self.cursorForPosition(QPoint(x, max(0, y))).block(), cell)
        if found is None:                              # outside the cell: its first / last line
            c = QTextCursor(own)
            box = c.currentTable().cellAt(c)
            found = box.firstCursorPosition().block(), box.lastCursorPosition().block()
        top, bottom = self._block_viewport_span(found[0])[0], self._block_viewport_span(found[1])[1]
        ins = found[0].blockNumber() if y < (top + bottom) / 2 else found[1].blockNumber() + 1
        if self._drag_span is not None:
            a, b = self._drag_span
            if a < ins <= b:                       # strictly inside the subtree
                ins = a if (ins - a) <= (b + 1 - ins) else b + 1
        if ins > 0 and self._table_edge_above(ins) and table_cell(doc.findBlockByNumber(ins)) != cell:
            return ins, self._block_viewport_span(doc.findBlockByNumber(ins - 1))[1]
        return ins, self._gap_y(ins)

    def _line_colors(self):
        """A line colour that contrasts the note background (dark on light notes,
        light on dark) plus an opposite-tone halo for legibility on mid-tones."""
        c = QColor(self.note_bg_color)
        lum = (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) / 255.0
        if lum > 0.5:
            return QColor("#1d1d1f"), QColor(255, 255, 255, 150)
        return QColor("#fafafa"), QColor(0, 0, 0, 150)

    def _begin_drag_visual(self):
        doc = self.document()
        a = self._drag_block
        desc = self._descendants(a)
        b = desc[-1] if desc else a
        self._drag_span = (a, b)
        block_a = doc.findBlockByNumber(a)
        block_b = doc.findBlockByNumber(b)
        if not block_a.isValid():
            return
        top, _ = self._block_viewport_span(block_a)
        _, bottom = self._block_viewport_span(block_b)
        h = max(1, bottom - top)
        pix = self.viewport().grab(QRect(0, max(0, top), self.viewport().width(), h))
        self._ghost_grab_dy = (self._press_pos.y() - top) if self._press_pos else h // 2
        line_color, halo_color = self._line_colors()
        self._ensure_overlay().start(pix, top, line_color, halo_color)

    def _update_drag_visual(self, y: int):
        _, line_y = self._drop_boundary(y)
        self._ensure_overlay().update_drag(y - self._ghost_grab_dy, line_y)


class NoteHeader(QFrame):
    """QFrame subclass that handles arrow key movement when focused."""

    def __init__(self, note: "StickyNote"):
        super().__init__()
        self.note = note
        self._dragging = False
        self._drag_origin = None
        self._note_origin = None
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    def mousePressEvent(self, event):
        if self.note.locked:
            self.clearFocus()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            # Drag the note ourselves instead of QWindow.startSystemMove(): the
            # WM-driven move did NOT reliably deliver a final moveEvent on drop
            # (especially for a slow, small drag), so snap-to-grid never fired and
            # the note was left between grid lines. Tracking the drag gives us a
            # guaranteed mouseReleaseEvent to snap at.
            self._drag_origin = event.globalPosition().toPoint()
            self._note_origin = self.note.pos()
            self._dragging = True
            self.setFocus()

    def mouseMoveEvent(self, event):
        if self._dragging:
            delta = event.globalPosition().toPoint() - self._drag_origin
            if self.note.isMaximized():
                # Moved, it would lose the size it had before (review K-271). A
                # drag gives it that size back; the next one moves it.
                if delta.manhattanLength() >= QApplication.startDragDistance():
                    self._dragging = False
                    self.note.showNormal()
                return
            self.note.move(self._note_origin + delta)

    def mouseDoubleClickEvent(self, event):
        # Pin this note's chrome open while editing (clean mode only) — see
        # note._toggle_chrome_lock. The gesture is free here: the header has no
        # other double-click meaning, and the drag handler above is unaffected
        # (a double-click never moves the note).
        #
        # NOT gated on note.locked: a read-only note is orthogonal to whether the
        # header is pinned. Blocking it here meant that once you pinned the chrome
        # open and then locked the note, the double-click died — and you could no
        # longer toggle the header (or reach the unlock button comfortably).
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self.note._toggle_chrome_lock()

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self.note._snap_timer.stop()   # avoid a redundant delayed snap
            self.note._apply_snap()        # snap at the final drop position (self-guards if snapping off)

    def keyPressEvent(self, event):
        if self.note.locked or self.note.isMaximized():    # K-271, as above
            super().keyPressEvent(event)
            return
        key = event.key()
        arrows = (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down)
        if key not in arrows:
            super().keyPressEvent(event)
            return
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        app = self.note.app_ref
        if getattr(app, "_snap_to_grid", False):
            # Snap to grid is on: step in whole grid cells so the note moves
            # cleanly from one grid line to the next, instead of nudging a single
            # pixel only to be snapped straight back. The position is aligned to
            # the grid first so every press lands exactly on a line. To move
            # freely or nudge off the grid, turn Snap to grid off in Settings.
            # Only along the way it moves: flush with the top edge, which is no
            # grid line, a note dropped at every step sideways (review O-141).
            grid  = max(1, getattr(app, "_grid_size", 20))
            d     = (5 if shift else 1) * grid      # Shift jumps several cells
            base_x = round(self.note.x() / grid) * grid
            base_y = round(self.note.y() / grid) * grid
        else:
            d      = 10 if shift else 1             # free pixel nudging
            base_x, base_y = self.note.x(), self.note.y()
        deltas = {
            Qt.Key.Key_Left:  (-d, 0),
            Qt.Key.Key_Right: ( d, 0),
            Qt.Key.Key_Up:    (0, -d),
            Qt.Key.Key_Down:  (0,  d),
        }
        dx, dy = deltas[key]
        screen = self.note._work_area()      # right()/bottom() is its last pixel, not its end (O-144)
        x, y = self.note.x(), self.note.y()
        if dx:
            x = max(screen.left(), min(base_x + dx, screen.left() + screen.width()  - self.note.width()))
        else:
            y = max(screen.top(),  min(base_y + dy, screen.top()  + screen.height() - self.note.height()))
        self.note.move(x, y)
        self.note._save_timer.start(400)
