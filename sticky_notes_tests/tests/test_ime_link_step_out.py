"""Guard (K-145): text typed through the INPUT METHOD (IBus: dead keys, compose —
č/ć on the user's system) never extends a link, as with a key.

Before (review 2026-12, pass 3 comb 2): typing at/in a link steps out of it
(_handle_link_edit — K-135), but only for key presses. inputMethodEvent only
guarded the locked ☑ row, so an IME letter at a link's END became part of the
link (its href, underlined), and one in the MIDDLE went into the link where a
key steps out to its end.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k145_")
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
HREF = "https://example.com/x"

def fresh():
    te.clear(); app.processEvents()
    md = QMimeData(); md.setHtml(f'<a href="{HREF}">link</a>'); md.setText("link")
    te.insertFromMimeData(md); app.processEvents()

def caret(p):
    c = te.textCursor(); c.setPosition(p); te.setTextCursor(c)

def ime(commit="", preedit=""):
    ev = QInputMethodEvent(preedit, []); ev.setCommitString(commit)
    te.inputMethodEvent(ev); app.processEvents()

def fmt(p):
    c = QTextCursor(te.document()); c.setPosition(p + 1); return c.charFormat()

def link_text():
    out, b = "", te.document().begin()
    for i in range(b.length() - 1):
        if fmt(b.position() + i).anchorHref() == HREF:
            out += te.toPlainText()[i]
    return out

fresh(); caret(4); ime("č")
check("at the link's end: the letter is typed", te.toPlainText() == "linkč", repr(te.toPlainText()))
check("at the link's end: the letter is not part of the link", not fmt(4).isAnchor() and not fmt(4).fontUnderline())
check("at the link's end: the link is unchanged", link_text() == "link", link_text())

fresh(); caret(2); ime("č")
check("inside the link: the letter goes after the link (as a key)", te.toPlainText() == "linkč", repr(te.toPlainText()))
check("inside the link: the link is unchanged", link_text() == "link", link_text())

# K-135 carried: Underline picked inside a link, then an IME letter
fresh(); caret(2); n._fmt_underline(); ime("ć")
check("Underline then IME inside a link: the letter is underlined, not a link",
      te.toPlainText() == "linkć" and fmt(4).fontUnderline() and not fmt(4).isAnchor(),
      (te.toPlainText(), fmt(4).fontUnderline(), fmt(4).isAnchor()))

# a composition in progress (preedit) at the link's end, then its commit
fresh(); caret(4); ime(preedit="c"); ime(commit="č")
check("preedit, then commit at the link's end: not in the link",
      te.toPlainText() == "linkč" and not fmt(4).isAnchor(), (te.toPlainText(), fmt(4).isAnchor()))

# IBus's empty event on focus-in moves nothing
fresh(); caret(2); ime()
check("an empty IME event leaves the caret where it was", te.textCursor().position() == 2,
      te.textCursor().position())

# plain text away from links: unchanged
te.clear(); app.processEvents(); ime("šđ")
check("plain IME text away from links", te.toPlainText() == "šđ" and not fmt(0).isAnchor())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
