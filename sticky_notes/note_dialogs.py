"""Note dialogs, extracted from note.py to keep that file focused (review #3 A4).

This is a mixin: StickyNote inherits it, so every method still operates on
`self` (the note) exactly as before — pure code relocation, no behaviour change.
All dependencies come from neutral modules (theme / i18n / PyQt6), so there is
no import cycle with note.py.
"""
import datetime
import os

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QWidget,
    QLabel, QLineEdit, QPushButton, QFontDialog,
    QSpinBox, QFrame, QColorDialog, QDateEdit, QTimeEdit,
    QMessageBox,
)
from PyQt6.QtCore import Qt, QDateTime, QDate, QTime
from PyQt6.QtGui import QFont, QColor

from .config import FONT_SIZE_MIN, FONT_SIZE_MAX
from .i18n import tr, format_datetime, date_time_formats, translate_yes_no
from .theme import (
    UI, _btn_primary, _btn_secondary, note_ink, text_palette,
)


def export_path(parent, path: str, ext: str):
    """The file an export writes to: `path` from the save dialog, with ".ext"
    added when it doesn't end in it („biljeska.v2” has an extension, but not
    this one — O-52), or None when the user decides against it. The dialog asked
    about the name AS TYPED, so a file that has the COMPLETED name was replaced
    without a question (review 2026-12 K-179) — ask here."""
    if path.lower().endswith(f".{ext}"):
        return path
    path += f".{ext}"
    if not os.path.exists(path):
        return path
    box = QMessageBox(parent)
    box.setWindowTitle(tr("Export"))
    box.setIcon(QMessageBox.Icon.Warning)
    box.setTextFormat(Qt.TextFormat.PlainText)      # a file name, never HTML
    box.setText(tr('A file named "{}" already exists. Replace it?').format(os.path.basename(path)))
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    box.setDefaultButton(QMessageBox.StandardButton.No)
    translate_yes_no(box)
    choice = box.exec()
    box.deleteLater()
    return path if choice == QMessageBox.StandardButton.Yes else None


def _dialog_style() -> str:
    """Root style for the note's rename/reminder dialogs, read live from the
    current chrome palette (must be a function, not a frozen module constant).

    The inputs must NAME their colours rather than inherit them. These dialogs
    can be parented to a themed window (the Manager raises the rename dialog),
    whose root sheet cascades a dark background into them — while an unstyled
    QLineEdit keeps the palette's default black text, i.e. black on #1e1f22.
    Stating both here also makes the inputs match Settings' spin/combo boxes."""
    return (
        f"QDialog {{ background: {UI.WINDOW_BG}; }} "
        f"QLabel {{ background: transparent; font-size: 13px; color: {UI.TEXT}; }} "
        f"QLineEdit, QDateTimeEdit, QDateEdit, QTimeEdit, QSpinBox {{ "
        f"  font-size: 13px; background: {UI.SURFACE}; color: {UI.TEXT}; "
        f"  border: 1px solid {UI.BORDER}; border-radius: 6px; padding: 3px 6px; }} "
        f"QLineEdit:focus, QDateTimeEdit:focus, QDateEdit:focus, QTimeEdit:focus, "
        f"QSpinBox:focus {{ border: 1px solid {UI.ACCENT}; }}"
    )


class NoteDialogsMixin:
    """Rename and reminder dialogs for StickyNote."""

    def _open_rename_dialog(self, parent=None):
        """Rename this note. `parent` is where the dialog belongs on screen: the
        note itself by default (its own context menu), but the Manager passes
        itself, because a dialog is transient-for its parent — parenting it to
        the note makes the WM pull that note forward, and un-hide it, just to
        rename it from the list."""
        existing = getattr(self, "_rename_dlg", None)
        if existing is not None and existing.isVisible():
            existing.raise_(); existing.activateWindow(); return
        dlg = QDialog(parent if parent is not None else self)
        dlg.setWindowTitle(tr("Rename note"))
        dlg.setStyleSheet(_dialog_style())
        v = QVBoxLayout(dlg)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(8)
        name_lbl = QLabel(tr("Note name:"))
        name_lbl.setStyleSheet(UI.LABEL_STYLE)
        v.addWidget(name_lbl)
        edit = QLineEdit(self._title)
        edit.setPlaceholderText(self._first_line() or tr("Untitled"))
        edit.setMinimumWidth(260)
        v.addWidget(edit)
        hint = QLabel(tr("Leave empty to use the automatic name (first line of the note)."))
        hint.setStyleSheet(UI.HINT_STYLE)
        v.addWidget(hint)
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton(tr("Cancel"))
        cancel.setStyleSheet(_btn_secondary())
        cancel.clicked.connect(dlg.reject)
        ok = QPushButton(tr("Save"))
        ok.setStyleSheet(_btn_primary())
        ok.setDefault(True)
        ok.clicked.connect(dlg.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        v.addLayout(row)
        edit.returnPressed.connect(dlg.accept)
        dlg.accepted.connect(lambda: self.set_title(edit.text()))
        self._rename_dlg = dlg
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dlg.destroyed.connect(lambda *_: setattr(self, "_rename_dlg", None))
        dlg.show(); dlg.raise_(); dlg.activateWindow()

    def _open_reminder_dialog(self):
        existing = getattr(self, "_reminder_dlg", None)
        if existing is not None and existing.isVisible():
            existing.raise_(); existing.activateWindow(); return
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Reminder"))
        dlg.setMinimumWidth(360)
        dlg.setStyleSheet(_dialog_style())
        v = QVBoxLayout(dlg)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(8)

        def set_to(dt):
            self.set_reminder(dt.timestamp())
            dlg.accept()

        # Built always, shown only while there is a reminder: the dialog is
        # modeless, and a reminder that fired (or was snoozed) while it was open
        # kept showing "Current: …" and "Remove reminder" (review O-80).
        cur_lbl = QLabel()
        cur_lbl.setStyleSheet(UI.VALUE_STYLE)
        v.addWidget(cur_lbl)

        quick_lbl = QLabel(tr("Quick options:"))
        quick_lbl.setStyleSheet(UI.LABEL_STYLE)
        v.addWidget(quick_lbl)

        grid = QGridLayout()
        grid.setSpacing(6)

        # The dialog is modeless and may sit open for a while: "In 30 min" is
        # measured from the CLICK, not from when the dialog opened (that set
        # reminders in the past — review 2026-11 K-93).
        def quick(label, delta, r, c):
            b = QPushButton(label)
            b.setStyleSheet(_btn_secondary())
            b.clicked.connect(lambda: set_to(datetime.datetime.now() + delta))
            grid.addWidget(b, r, c)

        quick(tr("In 10 min"), datetime.timedelta(minutes=10), 0, 0)
        quick(tr("In 30 min"), datetime.timedelta(minutes=30), 0, 1)
        quick(tr("In 1 hour"),  datetime.timedelta(hours=1),   1, 0)
        quick(tr("In 3 hours"), datetime.timedelta(hours=3),   1, 1)
        quick(tr("In 8 hours"), datetime.timedelta(hours=8),   2, 0)
        quick(tr("In 24 hours"), datetime.timedelta(hours=24), 2, 1)
        v.addLayout(grid)

        v.addSpacing(4)
        time_lbl = QLabel(tr("Or a specific date and time:"))
        time_lbl.setStyleSheet(UI.LABEL_STYLE)
        v.addWidget(time_lbl)

        # Separate date (calendar dropdown) and time (spinner) controls. Default
        # to the CURRENT minute (so it matches the system clock) and refuse the
        # past: when today is selected the time can't go below the current
        # minute, so a reminder is always in the future.
        now_dt   = QDateTime.currentDateTime()
        cur_min  = QTime(now_dt.time().hour(), now_dt.time().minute())

        # Ista logika kao Settings (BEZ min-height, gumbi popunjavaju kutiju), ali
        # malo krupnije — reminder je cesta radnja pa treba biti ugodan za klik.
        # font 14 + padding 4 -> kutija ~31px; gumbi 15px (pola visine) je popune,
        # strelice 13. Provjereno renderiranjem.
        _dt_style = f"""
            QDateEdit, QTimeEdit {{
                font-size: 14px; padding: 4px 8px;
                background: {UI.SURFACE}; color: {UI.TEXT};
                border: 1px solid {UI.BORDER}; border-radius: 6px;
            }}
            QDateEdit::up-button, QTimeEdit::up-button {{
                subcontrol-origin: border; subcontrol-position: top right;
                width: 22px; height: 15px;
            }}
            QDateEdit::down-button, QTimeEdit::down-button {{
                subcontrol-origin: border; subcontrol-position: bottom right;
                width: 22px; height: 15px;
            }}
            QDateEdit::up-arrow, QTimeEdit::up-arrow {{ width: 13px; height: 13px; }}
            QDateEdit::down-arrow, QTimeEdit::down-arrow {{ width: 13px; height: 13px; }}
        """

        date_row = QHBoxLayout()
        _d_lbl = QLabel(tr("Date"))
        _d_lbl.setStyleSheet(UI.LABEL_STYLE)
        date_row.addWidget(_d_lbl)
        date_edit = QDateEdit(now_dt.date())
        date_edit.setCalendarPopup(True)
        date_fmt, time_fmt = date_time_formats()   # as the "Current:" line (K-109)
        date_edit.setDisplayFormat(date_fmt)
        date_edit.setMinimumDate(now_dt.date())
        date_edit.setStyleSheet(_dt_style)
        date_row.addWidget(date_edit)
        date_row.addStretch()
        v.addLayout(date_row)

        time_row = QHBoxLayout()
        _t_lbl = QLabel(tr("Time"))
        _t_lbl.setStyleSheet(UI.LABEL_STYLE)
        time_row.addWidget(_t_lbl)
        time_edit = QTimeEdit(cur_min)
        time_edit.setDisplayFormat(time_fmt)
        time_edit.setStyleSheet(_dt_style)
        time_row.addWidget(time_edit)
        time_row.addStretch()
        v.addLayout(time_row)

        def _clamp_time_min():
            # Re-read "today" each time: the limits set at opening go stale
            # while the dialog stays open (past midnight, or past the minute).
            date_edit.setMinimumDate(QDate.currentDate())
            # Only today constrains the time; future dates allow any time.
            if date_edit.date() == QDate.currentDate():
                tn = QTime.currentTime()
                time_edit.setMinimumTime(QTime(tn.hour(), tn.minute()))
            else:
                time_edit.setMinimumTime(QTime(0, 0))
        date_edit.dateChanged.connect(lambda *_: _clamp_time_min())
        _clamp_time_min()

        set_btn = QPushButton(tr("Set"))
        set_btn.setStyleSheet(_btn_primary())

        def _set_specific():
            chosen = QDateTime(date_edit.date(), time_edit.time()).toPyDateTime()
            if chosen < datetime.datetime.now().replace(second=0, microsecond=0):
                # Already past (the dialog sat open): don't set a reminder that
                # fires at once — move the fields up to now and let the user
                # confirm (K-93). The current minute itself is still accepted.
                _clamp_time_min()
                return
            set_to(chosen)

        set_btn.clicked.connect(_set_specific)
        # Enter in the date/time fields = Set. With no explicit default Qt
        # pressed the first quick button instead — "In 10 min" — and silently
        # replaced the typed time (review 2026-11 K-84).
        set_btn.setDefault(True)
        v.addWidget(set_btn)

        rm_box = QWidget()                  # carries the 4 px gap with the button
        rm_lay = QVBoxLayout(rm_box)
        rm_lay.setContentsMargins(0, 4, 0, 0)
        rm = QPushButton(tr("Remove reminder"))
        rm.setStyleSheet(_btn_secondary())
        rm.clicked.connect(lambda: (self.set_reminder(None), dlg.accept()))
        rm_lay.addWidget(rm)
        v.addWidget(rm_box)

        def _sync_current():
            has = self._reminder is not None
            cur_lbl.setText(tr("Current: ") + format_datetime(self._reminder) if has else "")
            cur_lbl.setVisible(has)
            rm_box.setVisible(has)
        dlg._sync_current = _sync_current   # set_reminder() calls it while open
        _sync_current()

        self._reminder_dlg = dlg
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dlg.destroyed.connect(lambda *_: setattr(self, "_reminder_dlg", None))
        dlg.show(); dlg.raise_(); dlg.activateWindow()

    def _rounded_popup(self, css: str = ""):
        """(dialog, box): a pop-up with really rounded corners — put the content
        in `box`. border-radius on the QDialog itself rounds only the drawn
        border; the window stays a filled rectangle behind it (review O-134)."""
        dlg = QDialog(self, Qt.WindowType.Popup)
        dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        box = QWidget()
        box.setObjectName("popupBox")
        box.setStyleSheet(f"""
            QWidget#popupBox {{ background: {UI.SURFACE}; border: 1px solid {UI.BORDER}; border-radius: 8px; }}
            {css}
        """)
        outer = QVBoxLayout(dlg)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)
        return dlg, box

    def _open_font_picker(self):
        dlg, box = self._rounded_popup(f"""
            QPushButton {{
                background: transparent; border: none; border-radius: 4px;
                padding: 5px 10px; font-size: 13px; text-align: left;
                color: {UI.TEXT};
            }}
            QPushButton:hover {{ background: {UI.HOVER_OVERLAY}; }}
            QPushButton[current="true"] {{ background: {UI.HOVER_OVERLAY_STRONG}; font-weight: bold; }}
        """)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(2)

        current = self._unnamed_font() or self._shown_font_family   # as the button (O-126)
        for label, family in self.QUICK_FONTS:
            btn = QPushButton(label)
            btn.setFixedHeight(28)
            btn.setFont(QFont(family, 12))
            if family == current:
                btn.setProperty("current", "true")
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            btn.clicked.connect(lambda _, f=family: (self._apply_font_family(f), dlg.accept()))
            layout.addWidget(btn)

        sep = QWidget()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color: {UI.BORDER};")
        layout.addWidget(sep)

        more_btn = QPushButton(tr("More fonts…"))
        more_btn.setFixedHeight(28)
        more_btn.clicked.connect(lambda: (dlg.accept(), self._open_full_font_picker()))
        layout.addWidget(more_btn)

        pos = self.btn_font_family.mapToGlobal(self.btn_font_family.rect().bottomLeft())
        screen = self._work_area()
        x, y = pos.x(), pos.y()
        dlg.adjustSize()
        if x + dlg.width() > screen.right():
            x = screen.right() - dlg.width()
        if y + dlg.height() > screen.bottom():
            y = pos.y() - dlg.height() - self.btn_font_family.height()
        dlg.move(x, y)
        dlg.exec()
        dlg.deleteLater()

    def _open_full_font_picker(self):
        # Opens at the family and size the toolbar shows (the selection's / the
        # caret's): it opened at the default font's size, so changing only the
        # family shrank a 30pt heading to it (review 2026-12 K-148).
        start = QFont(self._unnamed_font() or self._shown_font_family)
        start_size = int(self.font_size_label.text())
        start.setPointSize(start_size)
        font, ok = QFontDialog.getFont(
            start,
            self,
            tr("Choose Font"),
            QFontDialog.FontDialogOption.DontUseNativeDialog
        )
        if ok:
            # Family + size as ONE formatting action: one undo step, and checked
            # rows keep their done look (the size used to be merged outside the
            # guard, in a second undo step — review 2026-11 K-2). Grouped only
            # with a selection: without one only the typing format changes —
            # nothing to group, and an edit block would emit a spurious change.
            te = self.text_edit
            group = te.textCursor() if te.textCursor().hasSelection() else None
            if group is None and font.pointSize() > 0:
                # An EMPTY list item: its marker / box follows the size and font
                # about to be typed, as from the size popup (K-14) — the dialog
                # skipped that rule (review 2026-11 K-29). Both in one write, so
                # _apply_font_family below finds the font already there.
                size = max(FONT_SIZE_MIN, min(FONT_SIZE_MAX, font.pointSize()))
                block = te.textCursor().block()
                te.style_empty_check_item(block, size=size, family=font.family())
                self._size_empty_item_marker(block, size)
            if group is not None:
                group.beginEditBlock()
            with te.done_look_kept():
                self._apply_font_family(font.family())
                # A size only when the user changed it — a mixed selection
                # (heading + body) keeps its sizes on a family-only pick. Set
                # the way the size popup sets it: list markers and their room
                # follow (K-148; merged straight on, the first item's marker
                # stayed small and a big "1." ran off the edge).
                if font.pointSize() > 0 and font.pointSize() != start_size:
                    self._apply_font_size(font.pointSize(), te.textCursor())
            if group is not None:
                group.endEditBlock()
            # Same re-sync as _keeps_done_look: the toolbar was read before the
            # done look was put back.
            cur = te.textCursor()
            if cur.hasSelection() and te.touches_locked_check(cur):
                self._update_toolbar_state()

    def _open_text_color_picker(self):
        dlg, box = self._rounded_popup()
        outer = QVBoxLayout(box)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(6)
        grid = QGridLayout()
        grid.setSpacing(2)
        cols = 4

        # "Default colour" takes the text's own colour off, so it follows the
        # note's ink again (#333333 on a light note, #f0f0f0 on a dark one —
        # NOT the black swatch). Its swatch shows that ink.
        is_default = getattr(self, "_text_color_default", False)
        ink = note_ink(self._qcolor_base,
                       auto=getattr(self.app_ref, "_auto_contrast", True))
        default_btn = QPushButton()
        default_btn.setObjectName("default_text_color")
        default_btn.setFixedHeight(28)
        default_btn.setToolTip(tr("Default colour"))
        row = QHBoxLayout(default_btn)
        row.setContentsMargins(6, 0, 6, 0)
        row.setSpacing(8)
        swatch = QLabel()
        swatch.setFixedSize(16, 16)
        swatch.setStyleSheet(f"background: {ink.text}; border: 1px solid {UI.BORDER};"
                             " border-radius: 3px;")
        label = QLabel(tr("Default colour"))
        label.setStyleSheet(f"color: {UI.TEXT}; background: transparent;")
        for w in (swatch, label):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(swatch)
        row.addWidget(label, 1)
        # setFixedHeight already set a minimum size, so Qt won't take the inner
        # layout's — without this the label is clipped (longer in other languages).
        default_btn.setMinimumWidth(row.sizeHint().width())
        border = f"2px solid {UI.TEXT}" if is_default else "1px solid transparent"
        default_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: {border};
                border-radius: 4px;
            }}
            QPushButton:hover {{ border: 2px solid {UI.TEXT_MUTED}; }}
        """)
        default_btn.clicked.connect(lambda: (self._apply_default_text_color(), dlg.accept()))
        outer.addWidget(default_btn)
        swatches = QHBoxLayout()            # swatch grid keeps its size, centred
        swatches.addStretch(1)
        swatches.addLayout(grid)
        swatches.addStretch(1)
        outer.addLayout(swatches)

        # The side for this note's ink (theme.TEXT_PALETTE pairs).
        for i, hex_c in enumerate(text_palette(ink.dark)):
            btn = QPushButton()
            btn.setFixedSize(32, 32)
            is_current = (not is_default and hex_c == self._text_color)
            border = f"2px solid {UI.TEXT}" if is_current else "1px solid rgba(0,0,0,0.15)"
            if hex_c == "#ffffff" and not is_current:
                border = f"1px solid {UI.BORDER}"   # outline only — the mark must win
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {hex_c};
                    border: {border};
                    border-radius: 4px;
                }}
                QPushButton:hover {{ border: 2px solid {UI.TEXT_MUTED}; }}
            """)
            btn.clicked.connect(lambda _, c=hex_c: (self._apply_text_color(c), dlg.accept()))
            grid.addWidget(btn, i // cols, i % cols)

        pos = self.btn_text_color.mapToGlobal(self.btn_text_color.rect().bottomLeft())
        screen = self._work_area()
        x, y = pos.x(), pos.y()
        dlg.adjustSize()
        if x + dlg.width() > screen.right():
            x = screen.right() - dlg.width()
        if y + dlg.height() > screen.bottom():
            y = pos.y() - dlg.height() - self.btn_text_color.height()
        dlg.move(x, y)
        dlg.exec()
        dlg.deleteLater()

    def _open_bullet_picker(self):
        """Popup to choose a list style, or remove the list if already in one."""
        # Both judged over the whole selection (review 2026-11 K-41): "Remove
        # list" whenever a selected line is an item, the styles only where they
        # may act (K-37) — never a picker that offers nothing that works.
        in_list = self.text_edit.bullet_removable()
        styles_ok = self.text_edit.list_allowed()

        dlg = QDialog(self, Qt.WindowType.Popup)
        dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(2)

        container = QWidget()
        container.setObjectName("pickerBox")
        container.setStyleSheet(f"""
            QWidget#pickerBox {{ background: {UI.SURFACE}; border: 1px solid {UI.BORDER}; border-radius: 8px; }}
            QPushButton {{ background: transparent; border: none; text-align: left;
                padding: 7px 14px; font-size: 14px; border-radius: 4px; color: {UI.TEXT}; }}
            QPushButton:hover {{ background: {UI.HOVER_OVERLAY}; }}
        """)
        inner = QVBoxLayout(container)
        inner.setContentsMargins(5, 5, 5, 5)
        inner.setSpacing(1)

        for label, style in (self._bullet_styles() if styles_ok else ()):
            b = QPushButton(label)
            b.clicked.connect(lambda _, s=style: (dlg.accept(), self._fmt_bullet(s)))
            inner.addWidget(b)

        if in_list:
            if styles_ok:
                sep = QWidget()
                sep.setFixedHeight(1)
                sep.setStyleSheet(f"background-color: {UI.BORDER};")
                inner.addWidget(sep)
            remove_btn = QPushButton(tr("✕  Remove list"))
            remove_btn.clicked.connect(lambda: (dlg.accept(), self._fmt_bullet(None)))
            inner.addWidget(remove_btn)

        layout.addWidget(container)

        pos = self.btn_bullet.mapToGlobal(self.btn_bullet.rect().bottomLeft())
        screen = self._work_area()
        dlg.adjustSize()
        x, y = pos.x(), pos.y()
        if x + dlg.width() > screen.right():
            x = screen.right() - dlg.width()
        if y + dlg.height() > screen.bottom():
            y = self.btn_bullet.mapToGlobal(self.btn_bullet.rect().topLeft()).y() - dlg.height()
        dlg.move(x, y)
        dlg.exec()
        dlg.deleteLater()
        # btn_bullet is checkable, so the click that opened this already flipped
        # it; dismissed without a choice, nothing re-synced it (and the outside
        # click is eaten by the popup, so the caret didn't move either).
        self._update_toolbar_state()

    def _open_font_size_entry(self):
        """Popup with a number field — sets the selection (or the typing format)
        to one exact size via the shared _apply_font_size."""
        # Capture the selection BEFORE the popup opens and steals focus — reading
        # it after would find the selection collapsed, so the resize would silently
        # do nothing on the selected text.
        sel_cursor = self.text_edit.textCursor()
        dlg = QDialog(self, Qt.WindowType.Popup)
        dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        outer = QVBoxLayout(dlg)
        outer.setContentsMargins(6, 6, 6, 6)

        box = QWidget()
        box.setObjectName("sizeBox")
        box.setStyleSheet(f"""
            QWidget#sizeBox {{ background: {UI.SURFACE}; border: 1px solid {UI.BORDER}; border-radius: 8px; }}
            QSpinBox {{ border: 1px solid {UI.BORDER}; border-radius: 4px; padding: 4px;
                background: {UI.SURFACE}; color: {UI.TEXT};
                font-size: 14px; min-width: 60px; }}
            QPushButton {{ background: #555; color: white; border: none; border-radius: 4px;
                padding: 5px 12px; font-size: 13px; }}
            QPushButton:hover {{ background: #333; }}
        """)
        inner = QHBoxLayout(box)
        inner.setContentsMargins(8, 8, 8, 8)
        inner.setSpacing(6)

        spin = QSpinBox()
        spin.setRange(FONT_SIZE_MIN, FONT_SIZE_MAX)
        spin.setValue(int(self.font_size_label.text()))   # what the box shows, not the last pick
        inner.addWidget(spin)

        apply_btn = QPushButton(tr("Set"))
        def apply_size():
            self._apply_font_size(spin.value(), sel_cursor)   # captured selection
            dlg.accept()
        apply_btn.clicked.connect(apply_size)
        spin.lineEdit().returnPressed.connect(apply_size)
        inner.addWidget(apply_btn)

        outer.addWidget(box)

        pos = self.font_size_label.mapToGlobal(self.font_size_label.rect().bottomLeft())
        screen = self._work_area()
        dlg.adjustSize()
        x, y = pos.x(), pos.y()
        if x + dlg.width() > screen.right():
            x = screen.right() - dlg.width()
        if y + dlg.height() > screen.bottom():
            y = self.font_size_label.mapToGlobal(self.font_size_label.rect().topLeft()).y() - dlg.height()
        dlg.move(x, y)
        spin.setFocus()
        spin.selectAll()
        dlg.exec()
        dlg.deleteLater()

    def _note_palette(self) -> dict:
        """Swatch set for the colour picker, per the app's chrome theme: modern
        dark fills in dark mode, the pastels in light mode. Existing notes keep
        their stored colour regardless of the active theme."""
        if getattr(self.app_ref, "_theme", "light") == "dark":
            return self.DARK_NOTE_COLORS
        return self.NOTE_COLORS

    def _open_color_palette(self):
        dlg, box = self._rounded_popup()
        dlg.setWindowTitle("")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # ── Colour grid ───────────────────────────────────────────────────────
        grid = QGridLayout()
        grid.setSpacing(6)

        colors = list(self._note_palette().items())
        cols = 4
        for i, (name, hex_c) in enumerate(colors):
            btn = QPushButton()
            btn.setFixedSize(32, 32)
            btn.setToolTip(tr(name))
            is_current = (hex_c == self.color)
            border = f"2px solid {UI.TEXT}" if is_current else "1px solid rgba(0,0,0,0.15)"
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {hex_c};
                    border: {border};
                    border-radius: 6px;
                }}
                QPushButton:hover {{ border: 2px solid {UI.TEXT_MUTED}; }}
            """)
            btn.clicked.connect(lambda _, c=hex_c: (self._set_color(c), dlg.accept()))
            grid.addWidget(btn, i // cols, i % cols)

        layout.addLayout(grid)

        # ── Separator ────────────────────────────────────────────────────────
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {UI.BORDER};")
        layout.addWidget(sep)

        # ── Custom hex input ──────────────────────────────────────────────────
        hex_label = QLabel(tr("Custom colour:"))
        hex_label.setStyleSheet(f"font-size: 12px; color: {UI.TEXT_MUTED};")
        layout.addWidget(hex_label)

        row = QHBoxLayout()
        row.setSpacing(6)

        # Preview swatch — klikabilno, otvara color picker
        preview = QPushButton()
        preview.setFixedSize(28, 28)
        preview.setToolTip(tr("Click to open colour picker"))
        preview.setStyleSheet(f"""
            QPushButton {{
                background: {self.color};
                border: 1px solid {UI.BORDER};
                border-radius: 5px;
            }}
            QPushButton:hover {{ border: 2px solid {UI.TEXT_MUTED}; }}
        """)

        # Hex input
        hex_input = QLineEdit()
        hex_input.setPlaceholderText("#RRGGBB")
        hex_input.setMaxLength(7)
        hex_input.setText(self.color)
        hex_input.setStyleSheet(f"""
            QLineEdit {{
                background: {UI.SURFACE}; color: {UI.TEXT};
                border: 1px solid {UI.BORDER};
                border-radius: 5px;
                padding: 4px 7px;
                font-size: 13px;
                font-family: monospace;
            }}
            QLineEdit:focus {{ border-color: {UI.TEXT_MUTED}; }}
        """)

        def on_hex_changed(text):
            if len(text) == 7 and text.startswith("#"):
                if QColor(text).isValid():
                    preview.setStyleSheet(f"""
                        QPushButton {{
                            background: {text};
                            border: 1px solid {UI.BORDER};
                            border-radius: 5px;
                        }}
                        QPushButton:hover {{ border: 2px solid {UI.TEXT_MUTED}; }}
                    """)

        def open_color_picker():
            initial = QColor(hex_input.text() if QColor(hex_input.text()).isValid() else self.color)
            chosen = QColorDialog.getColor(
                initial, dlg, tr("Pick a Colour"),
                QColorDialog.ColorDialogOption.DontUseNativeDialog
            )
            if chosen.isValid():
                hex_val = chosen.name()
                hex_input.setText(hex_val)
                preview.setStyleSheet(f"""
                    QPushButton {{
                        background: {hex_val};
                        border: 1px solid {UI.BORDER};
                        border-radius: 5px;
                    }}
                    QPushButton:hover {{ border: 2px solid {UI.TEXT_MUTED}; }}
                """)
                self._set_color(hex_val)
                dlg.accept()

        def apply_hex():
            text = hex_input.text().strip()
            if not text.startswith("#"):
                text = "#" + text
            color = QColor(text)
            if color.isValid():
                self._set_color(text)
                dlg.accept()
            else:
                hex_input.setStyleSheet(hex_input.styleSheet() +
                    "QLineEdit { border-color: #e53935; }")

        hex_input.textChanged.connect(on_hex_changed)
        hex_input.returnPressed.connect(apply_hex)
        preview.clicked.connect(open_color_picker)

        apply_btn = QPushButton(tr("Apply"))
        apply_btn.setFixedHeight(28)
        apply_btn.setStyleSheet("""
            QPushButton {
                background: #555;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 0 10px;
                font-size: 12px;
            }
            QPushButton:hover { background: #333; }
        """)
        apply_btn.clicked.connect(apply_hex)

        row.addWidget(preview)
        row.addWidget(hex_input)
        row.addWidget(apply_btn)
        layout.addLayout(row)

        # Position near menu button, but keep within screen bounds
        dlg.adjustSize()
        pos   = self.btn_menu.mapToGlobal(self.btn_menu.rect().bottomLeft())
        screen = self._work_area()
        x = pos.x()
        y = pos.y()
        if x + dlg.width() > screen.right():
            x = screen.right() - dlg.width()
        if y + dlg.height() > screen.bottom():
            y = pos.y() - dlg.height() - self.btn_menu.height()
        dlg.move(x, y)
        # Enter belongs to the hex field alone (returnPressed → apply_hex). With
        # auto-default buttons Qt also pressed the first swatch, so a typo + Enter
        # turned the note yellow instead of showing the red border (review
        # 2026-11 K-85).
        for b in dlg.findChildren(QPushButton):
            b.setAutoDefault(False)
        dlg.exec()
        dlg.deleteLater()

    # ── Lifecycle ─────────────────────────────────────────────────────────────
