"""A note's HTML reads nothing: no picture, no style sheet, no file.

Qt opens the local file behind an <img>, a background or an @import itself, in
the middle of setHtml / paste / painting. HTML comes from outside — a web page
decides what "copy" puts on the clipboard — and a pipe froze the app for good,
/dev/zero ate all the computer's memory (review 2026-12 K-180, K-186). Notes have
no pictures (user decision 2026-12-18), so there is nothing to read: whatever Qt
asks for, it gets NOTHING_THERE, and NoteTextEdit.drop_pictures takes the picture
itself out of the note.
"""
from PyQt6.QtCore import QByteArray
from PyQt6.QtGui import QTextDocument

# Something, not None: with None Qt goes on and opens the file itself.
NOTHING_THERE = QByteArray(b" ")


class SafeDocument(QTextDocument):
    """A QTextDocument for reading HTML that came from outside."""

    def loadResource(self, kind, url):
        return NOTHING_THERE
