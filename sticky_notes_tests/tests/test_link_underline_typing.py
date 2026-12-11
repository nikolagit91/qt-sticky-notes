"""K-135: the Underline button at a link with no selection.

Typing in/at a link never extends it — the keystroke steps out and starts clean
text. The button used to show the LINK's underline (the character left of the
caret), so it was lit although the next letter would come out plain, and a
click on it was silently undone at the link's edge: there was no way to start
underlined text right after a link. Now the button shows what will be typed
(off), and a click there is kept — at the edge and from inside the link (the
letter still lands after the link). The link itself never changes."""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k135_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtCore import QMimeData, Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(420, 260); n.show(); app.processEvents()

URL = "http://example.com"

def setup(prefix="aa "):
    te.clear(); app.processEvents()
    if prefix:
        te.textCursor().insertText(prefix)
    md = QMimeData(); md.setText(URL)
    te.insertFromMimeData(md)
    te.textCursor().insertText(" bb")
    app.processEvents()
    return len(prefix)                      # link start

def caret(pos):
    c = te.textCursor(); c.setPosition(pos); te.setTextCursor(c)
    te.setFocus(); app.processEvents()

def fmt_at(pos):
    c = QTextCursor(te.document()); c.setPosition(pos)
    c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat()

def link_intact(start):
    """Every link character still a link with its underline, nothing else is."""
    ok = all(fmt_at(i).isAnchor() and fmt_at(i).anchorHref() == URL
             and fmt_at(i).fontUnderline() for i in range(start, start + len(URL)))
    return ok and not fmt_at(start + len(URL)).isAnchor() and URL in te.toPlainText()

def u_btn():
    return n.btn_underline.isChecked()

# --- A: caret at the END of a link — next letter is plain, so the button is off
s = setup(); end = s + len(URL)
caret(end)
check("A: end of link — Underline button off (what will be typed)", not u_btn())
QTest.keyClicks(te, "X"); app.processEvents()
check("A: plain typing after a link stays plain (unchanged behaviour)",
      not fmt_at(end).fontUnderline() and not fmt_at(end).isAnchor())
check("A: link intact", link_intact(s))

# --- B: end of link, ONE click → on, typed text underlined, not a link
s = setup(); end = s + len(URL)
caret(end)
n.btn_underline.click(); app.processEvents()
check("B: one click at link end → button on", u_btn())
QTest.keyClicks(te, "XY"); app.processEvents()
f = fmt_at(end)
check("B: typed after link is underlined", f.fontUnderline())
check("B: typed after link is NOT a link", not f.isAnchor() and f.anchorHref() == "")
check("B: typed text not in link colour",
      f.foreground().color().name().lower() not in te._LINK_COLOR_SET)
check("B: link intact", link_intact(s))
check("B: button still on while typing underlined", u_btn())

# --- C: end of link, TWO clicks → off again, typed text plain
s = setup(); end = s + len(URL)
caret(end)
n.btn_underline.click(); app.processEvents()
n.btn_underline.click(); app.processEvents()
check("C: two clicks → button off", not u_btn())
QTest.keyClicks(te, "X"); app.processEvents()
check("C: typed plain", not fmt_at(end).fontUnderline() and not fmt_at(end).isAnchor())
check("C: link intact", link_intact(s))

# --- D: caret INSIDE a link: button off; click → on; letter lands after the
#        link, underlined
s = setup(); end = s + len(URL)
caret(s + 7)
check("D: inside link — button off", not u_btn())
n.btn_underline.click(); app.processEvents()
check("D: click inside link → button on", u_btn())
QTest.keyClicks(te, "X"); app.processEvents()
check("D: letter stepped out to the link's end", te.toPlainText() == "aa " + URL + "X bb")
f = fmt_at(end)
check("D: stepped-out letter underlined, not a link",
      f.fontUnderline() and not f.isAnchor())
check("D: link intact", link_intact(s))

# --- E: link at the START of the line, caret before it
s = setup(prefix="")
caret(0)
check("E: link at line start, caret before it — button off", not u_btn())
n.btn_underline.click(); app.processEvents()
check("E: click → button on", u_btn())
QTest.keyClicks(te, "X"); app.processEvents()
f = fmt_at(0)
check("E: letter before the link underlined, not a link",
      te.toPlainText().startswith("X" + URL) and f.fontUnderline() and not f.isAnchor())
check("E: link intact", link_intact(1))

# --- F: selection over the link still never touches the link (K-lock kept)
s = setup()
c = te.textCursor(); c.setPosition(0)
c.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); app.processEvents()
n.btn_underline.click(); app.processEvents()
check("F: selection Underline underlines the rest", fmt_at(0).fontUnderline())
check("F: link intact after selection Underline", link_intact(s))
n.btn_underline.click(); app.processEvents()
check("F: second click removes it from the rest", not fmt_at(0).fontUnderline())
check("F: link intact after removing", link_intact(s))

# --- G: Ctrl+U (keyboard path) at the link end behaves like the button
s = setup(); end = s + len(URL)
caret(end)
QTest.keyClick(te, Qt.Key.Key_U, Qt.KeyboardModifier.ControlModifier)
app.processEvents()
QTest.keyClicks(te, "X"); app.processEvents()
check("G: Ctrl+U at link end → typed underlined, not a link",
      fmt_at(end).fontUnderline() and not fmt_at(end).isAnchor())
check("G: link intact", link_intact(s))

print("\nFAILED: %d" % len(fails) if fails else "\nALL PASS")
app.quit()
sys.exit(1 if fails else 0)
