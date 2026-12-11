"""Guard (K-152): what is typed over a selection is never a link — by key or
through the input method. A link is one piece (user decision 2026-12-09, which
replaced decision A): a selection over part of it takes the whole link, so the
typing replaces the whole link and no piece of it is left
(test_link_selection_whole.py covers the selection itself).

Before (review 2026-12, pass 3 comb 5): part of a link selected + a letter →
the letter went INTO the link (its text changed, its address did not); the
whole link selected + a key → the new text was a link to the old address,
through the IME → plain text.
"""

import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k152_")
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

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QInputMethodEvent
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.show(); app.processEvents(); te.setFocus()
from PyQt6.QtGui import QTextCharFormat, QKeyEvent
from PyQt6.QtCore import QEvent
from PyQt6.QtTest import QTest

def settle():
    for _ in range(3):
        app.processEvents()

def sel(a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c)

def fmt_at(p):
    c = QTextCursor(te.document()); c.setPosition(p); c.setPosition(p + 1, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat()

def key(ch):
    te.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_C, Qt.KeyboardModifier.NoModifier, ch))
    settle()

def commit(s):
    ev = QInputMethodEvent("", []); ev.setCommitString(s); te.inputMethodEvent(ev); settle()

def preedit(s):
    te.inputMethodEvent(QInputMethodEvent(s, [])); settle()

def undo():
    QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); settle()
HREF = "https://example.com"

def build():
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    md = QMimeData(); md.setText("ab " + HREF + " cd"); te.insertFromMimeData(md); settle()

def plain(f):
    return not f.isAnchor() and not f.fontUnderline() and f.foreground().style() == Qt.BrushStyle.NoBrush

L0, L1 = 3, 3 + len(HREF)
for what, (a, b), text in (("whole link", (L0, L1), "ab x cd"),
                           ("part of the link", (L0 + 2, L0 + 7), "ab x cd")):
    for how in ("key", "ime commit", "ime preedit+commit"):
        build(); sel(a, b)
        i = L0          # the whole link goes, whatever part was selected
        if how == "key":
            key("x")
        elif how == "ime commit":
            commit("x")
        else:
            preedit("u"); commit("x")
        t = te.toPlainText()
        check(f"{what} {how}: text", t == text, t)
        check(f"{what} {how}: x is plain text, not a link", plain(fmt_at(i)),
              (fmt_at(i).anchorHref(), fmt_at(i).fontUnderline()))
        check(f"{what} {how}: no piece of the link is left",
              not any(fmt_at(p).isAnchor() for p in range(len(t))))

# A plain word selected keeps its own format (bold, underline of its own).
te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
QTest.keyClicks(te, "ab WORD cd"); sel(3, 7); n._fmt_underline(); settle(); sel(3, 7)
commit("x")
check("own underline (not a link) is kept", fmt_at(3).fontUnderline() and not fmt_at(3).isAnchor())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
