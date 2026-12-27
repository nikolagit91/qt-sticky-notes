"""Guard (K-220, review 2026-12 pass 7 comb 8): Ctrl+Backspace / Ctrl+Delete never
cut a link. A link is one piece (K-152, user decision) and its edge is a word's edge
(K-153): Qt's "word" ran over both and left "foo " of the link "foo bar", still
leading to the whole address.
  * only spaces between the caret and the link: the link is the word, it goes whole
  * a word or a sign glued to the link: only that goes
"""
import sys, os, json, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)


from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier
CT, SH = M.ControlModifier, M.ShiftModifier

def pump():
    for _ in range(5): app.processEvents()
def key(te, k, m=M.NoModifier): QTest.keyClick(te, k, m); pump()
def typ(te, t): QTest.keyClicks(te, t); pump()
def new(text=""):
    for old in list(app.notes.values())[:-8]:       # ACTIVE_LIMIT: a question nobody answers here
        app._close_note_widget(old); del app.notes[old.note_id]
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    if text: typ(n.text_edit, text)
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def bullets(te): te.textCursor().createList(QTextListFormat.Style.ListDisc); pump()
def paste(te, html=None, text="x", mods=CT):
    m = QMimeData()
    if text is not None: m.setText(text)
    if html is not None: m.setHtml(html)
    app.clipboard().setMimeData(m); key(te, K.Key_V, mods)
def load(html): return StickyNote(app, "t", {"id": "t", "content": html, "content_type": "html"})
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data()))).text_edit

def lines(te):
    d = te.document(); return [d.findBlockByNumber(i) for i in range(d.blockCount())]
def at(te, t):
    """Position of the text `t`."""
    for b in lines(te):
        if t in b.text(): return b.position() + b.text().index(t)
    raise AssertionError("no " + repr(t))
def caret(te, p): select(te, p, p)
def runs(te):
    """[(text, format)] of every run of letters."""
    out = []
    for b in lines(te):
        it = b.begin()
        while not it.atEnd():
            out.append((it.fragment().text(), it.fragment().charFormat())); it += 1
    return out

L = '<a href="https://e.com/x">foo bar</a>'
def show(te): return "".join(f"<{t}>" if f.isAnchor() else t for t, f in runs(te))
def back(before, after, want, url=False):
    """`before` + link + `after`, caret at the end, Ctrl+Backspace."""
    n, te = new(before)
    if url: paste(te, None, "https://example.com/abc")
    else: paste(te, L, "foo bar")
    if after: typ(te, after)
    was = show(te); key(te, K.Key_Backspace, CT); got = show(te)
    check(f"Ctrl+Backspace {was!r}", got == want, got)
    key(te, K.Key_Z, CT); check("  one Ctrl+Z brings it back", show(te) == was, show(te))
def fwd(before, want, pos=0, after=""):
    n, te = new(before); paste(te, L, "foo bar")
    if after: typ(te, after)
    was = show(te); caret(te, pos); key(te, K.Key_Delete, CT); got = show(te)
    check(f"Ctrl+Delete at {pos} {was!r}", got == want, got)
    key(te, K.Key_Z, CT); check("  one Ctrl+Z brings it back", show(te) == was, show(te))

print("== Ctrl+Backspace")
back("", " ", "")
back("a ", "   ", "a ")
back("", " ", "", url=True)
back("", "baz", "<foo bar>")
back("", "x ", "<foo bar>")
back("", "x ", "<https://example.com/abc>", url=True)
back("", ".", "<foo bar>")
back("", ", ", "<foo bar>")
back("", " x", "<foo bar> ")
back("a ", "", "a ")
print("== Ctrl+Delete")
fwd("abc", "<foo bar>")
fwd("abc ", "<foo bar>")
fwd("q (", "q(<foo bar>", pos=1)
fwd("q(", "q<foo bar>", pos=1)
fwd("q ", "q<foo bar>", pos=1)
fwd("q ", "q  z", pos=2, after=" z")

print("== two links side by side: one goes")
n, te = new(); paste(te, L + '<a href="https://e.com/y">two</a>', "x"); typ(te, " ")
key(te, K.Key_Backspace, CT); check("the near one only", show(te) == "<foo bar>", show(te))

n, te = new(); paste(te, L + '<a href="https://e.com/y">two</a>', "x"); typ(te, "z")
key(te, K.Key_Backspace, CT); check("a letter glued to them: only that", show(te) == "<foo bar><two>", show(te))

print("== a one-word link with a word glued to it")
n, te = new(); paste(te, '<a href="https://e.com/y">two</a>', "two"); typ(te, "baz")
key(te, K.Key_Backspace, CT); check("the word goes, the link stays", show(te) == "<two>", show(te))

print("== in a checklist item, a bullet and a table cell")
n, te = new(); n._toggle_checklist(); typ(te, "k "); paste(te, L, "foo bar"); typ(te, " ")
key(te, K.Key_Backspace, CT); check("checklist item", te.toPlainText().replace("\u00a0", " ") == "☐ k ", repr(te.toPlainText()))
n, te = new(); bullets(te); typ(te, "k "); paste(te, L, "foo bar"); typ(te, " ")
key(te, K.Key_Backspace, CT); check("bullet", te.toPlainText() == "k " and lines(te)[0].textList() is not None, repr(te.toPlainText()))
n, te = new(); paste(te, f"<table><tr><td>c1</td><td>{L}</td></tr></table>")
caret(te, at(te, "foo bar") + 7); typ(te, " "); key(te, K.Key_Backspace, CT)
check("cell", "foo" not in te.toPlainText() and "c1" in te.toPlainText(), repr(te.toPlainText()))

print("== text without links: Qt's own word")
n, te = new("one two three"); key(te, K.Key_Backspace, CT); check("Ctrl+Backspace", te.toPlainText() == "one two ", repr(te.toPlainText()))
caret(te, 0); key(te, K.Key_Delete, CT); check("Ctrl+Delete", te.toPlainText() == "two ", repr(te.toPlainText()))

print("== a locked note")
n, te = new(); paste(te, L, "foo bar"); typ(te, " "); n.toggle_lock(True); key(te, K.Key_Backspace, CT)
check("nothing is deleted", show(te) == "<foo bar> ", show(te))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
