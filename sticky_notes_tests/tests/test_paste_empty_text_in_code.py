"""Guard (K-232, review 2026-12 pass 7 comb 11): a paste whose text is EMPTY over a
selection in code.

In a code block and in inline code the empty text "replaced" the selection, i.e. deleted it;
in an ordinary line nothing happened (K-225, K-227, K-228). Now nothing happens in code too.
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
from PyQt6.QtGui import QImage, QTextCursor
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
def paste(te, text="", html=None):
    m = QMimeData(); m.setText(text)
    if html is not None: m.setHtml(html)
    app.clipboard().setMimeData(m); key(te, K.Key_V, CT)
def put(te, picture=False, **data):
    m = QMimeData()
    for f, v in data.items(): m.setData(f.replace("__", "/").replace("_", "-"), v)
    if picture: m.setImageData(QImage(8, 8, QImage.Format.Format_RGB32))
    app.clipboard().setMimeData(m); key(te, K.Key_V, CT)
def formats(te):
    """Every letter with what the user sees on it."""
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            look = (c.anchorHref(), c.fontWeight(), c.foreground().color().name() if c.foreground().style().value else "",
                    tuple(c.fontFamilies() or ()), c.background().style().value)
            out += [(z, look) for z in f.text()]
        out.append(("\n", None)); b = b.next()
    return out

def clip(**k):
    m = QMimeData()
    if "text" in k: m.setText(k["text"])
    if "html" in k: m.setHtml(k["html"])
    if "uris" in k: m.setData("text/uri-list", k["uris"])
    if k.get("picture"): m.setImageData(QImage(8, 8, QImage.Format.Format_RGB32))
    return m
EMPTY = (("empty text", dict(text="")), ("an empty list of files", dict(uris=b"")),
         ("a picture with empty text", dict(text="", picture=True)),
         ("a picture's HTML with empty text", dict(text="", html='<img src="https://a.b/x.png">')))
def note(kind):
    n, te = new()
    if kind == "a code block": n._toggle_code_block()
    elif kind == "inline code": n._toggle_inline_code()
    elif kind == "a checklist": n._toggle_checklist()
    if kind == "two code lines":
        n._toggle_code_block(); typ(te, "aaa"); key(te, K.Key_Return)
    typ(te, "one two"); return n, te

for kind in ("a code block", "two code lines", "inline code", "an ordinary line", "a checklist"):
    for what, k in EMPTY:
        for plain in (False, True):
            how = "Ctrl+Shift+V" if plain else "Ctrl+V"
            n, te = note(kind); e = te.document().characterCount() - 1
            select(te, 1 if kind == "two code lines" else e - 3, e)
            before, steps = formats(te), te.document().availableUndoSteps()
            app.clipboard().setMimeData(clip(**k)); key(te, K.Key_V, CT | SH if plain else CT)
            check(f"{kind}, {what}, {how}: nothing changes", formats(te) == before, te.toPlainText())
            check(f"{kind}, {what}, {how}: no Ctrl+Z step", te.document().availableUndoSteps() == steps)
            check(f"{kind}, {what}, {how}: still selected", te.textCursor().hasSelection())

# no selection: typing goes on as code
for kind in ("a code block", "inline code"):
    n, te = note(kind); app.clipboard().setMimeData(clip(text="")); key(te, K.Key_V, CT); typ(te, "x")
    last, first = formats(te)[-2], formats(te)[0]
    check(f"{kind}: the next letter is code", last == ("x", first[1]), (last, first))

# unchanged: real text, a space and a line break do replace the selection
for kind in ("a code block", "inline code"):
    for text, want in (("NEW", "one NEW"), (" ", "one  "), ("a\nb", "one a\nb")):
        n, te = note(kind); e = te.document().characterCount() - 1; select(te, e - 3, e)
        app.clipboard().setMimeData(clip(text=text)); key(te, K.Key_V, CT)
        check(f"{kind}: {text!r} replaces it", te.toPlainText() == want, repr(te.toPlainText()))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
