"""Guard (K-151): a letter typed through the INPUT METHOD over a selection takes
the selection's format, as a key does — on the user's system every č/ć/š/ž/đ
comes through IBus (GNOME 2026-12-09: č over a bold word was not bold).

Before (review 2026-12, pass 3 comb 5): Qt's inputMethodEvent removes the
selection and inserts with the format of the char BEFORE it (a bare QTextEdit
does the same), so "čovjek" typed over a bold/24pt/red word came out plain,
13pt, uncoloured — the letters after it followed. A composition (preedit) over
the WHOLE note emptied it for a moment, and the empty-note reset ran: size back
to the default and a Ctrl+Z step of its own.
"""

import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k151_")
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
RED = "#e53935"

def build_word():
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    QTest.keyClicks(te, "ab WORD cd"); settle()
    for act in (n._fmt_bold, lambda: n._apply_font_size(24, te.textCursor()),
                lambda: n._apply_text_color(RED)):
        sel(3, 7); act(); settle()
    sel(3, 7)

def looks(f):
    col = f.foreground().color().name() if f.foreground().style() != Qt.BrushStyle.NoBrush else None
    return (f.fontWeight() >= 600, round(f.fontPointSize()), col)

want = (True, 24, RED)
for how in ("key", "ime commit", "ime preedit+commit"):
    build_word()
    if how == "key":
        key("č")
    elif how == "ime commit":
        commit("č")
    else:
        preedit("ˇ"); commit("č")
    QTest.keyClicks(te, "ovjek"); settle()
    check(f"{how}: text", te.toPlainText() == "ab čovjek cd", te.toPlainText())
    check(f"{how}: č keeps the word's bold / size / colour", looks(fmt_at(3)) == want, looks(fmt_at(3)))
    check(f"{how}: so do the letters after it", looks(fmt_at(6)) == want, looks(fmt_at(6)))

# A composition over the WHOLE note: no empty-note reset in between.
for how in ("ime commit", "ime preedit+commit"):
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    QTest.keyClicks(te, "abc"); settle()
    c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
    n._fmt_bold(); n._apply_font_size(24, te.textCursor()); settle()
    before = te.toHtml()
    c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
    if how == "ime commit":
        commit("x")
    else:
        preedit("u"); commit("x")
    f = fmt_at(0)
    check(f"whole note {how}: x is bold 24", (f.fontWeight() >= 600, round(f.fontPointSize())) == (True, 24),
          (f.fontWeight(), f.fontPointSize()))
    for _ in range(2 if "preedit" in how else 1):   # Qt: deletion and letter are two steps there (O-59)
        undo()
    check(f"whole note {how}: Ctrl+Z gives the note back exactly (no reset step)",
          te.toHtml() == before, te.toPlainText())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
