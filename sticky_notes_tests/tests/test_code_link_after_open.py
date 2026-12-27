"""Guard (K-243, review 2026-12): a link inside a code block stays in the code colour when the note is
opened again.

Loading put the code colour on it first and the link blue after: dark blue on the dark box (contrast
2.2 on a yellow note). It stayed so in a note of one line; in a longer one the code colour came back
a moment later, but as an edit - the first Ctrl+Z turned the link dark blue.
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
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
K, CT = Qt.Key, Qt.KeyboardModifier.ControlModifier

def pump():
    for _ in range(5): app.processEvents()
def key(te, k, m=Qt.KeyboardModifier.NoModifier): QTest.keyClick(te, k, m); pump()
def typ(te, t): QTest.keyClicks(te, t); pump()
def new():
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def again(n):
    """The note as the saved file gives it back, open and in use."""
    m = StickyNote(app, f"again{len(app.notes)}", json.loads(json.dumps(n.get_data())))
    app.notes[m.note_id] = m; m.show(); m.text_edit.setFocus(); pump()
    return m, m.text_edit
URL = "https://example.org/x"
def colours(te):
    """{text of a run: its colour} over the whole note, the links by their address."""
    out, b = {}, te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            out[(b.blockNumber(), f.text().strip(), c.anchorHref())] = c.foreground().color().name()
        b = b.next()
    return out

# a note of one line
n, te = new(); m = QMimeData(); m.setText("git")
m.setHtml(f'<p>clone <a href="{URL}">link</a> now</p>'); app.clipboard().setMimeData(m)
key(te, K.Key_V, CT)
n.btn_code.click(); pump()
CODE, LINK, in_code = te.code_fg_color.name(), "#1a73e8", (0, "link", URL)
check("set-up: one line, a link in code", colours(te).get(in_code) == CODE and te.document().blockCount() == 1, colours(te))
o, ot = again(n)
check("one line, opened again: the link is in the code colour", colours(ot).get(in_code) == CODE, colours(ot))
c = ot.textCursor(); c.movePosition(c.MoveOperation.End); ot.setTextCursor(c); typ(ot, "Q")
steps = ot.document().availableUndoSteps(); app._set_theme("dark"); pump()
check("  …a theme change is no edit", ot.document().availableUndoSteps() == steps, (steps, ot.document().availableUndoSteps()))
key(ot, K.Key_Z, CT)
check("  …Ctrl+Z after it takes back the typing", not ot.toPlainText().endswith("Q"), repr(ot.toPlainText()))
app._set_theme("light"); pump()

# more lines: code, plain text, the same link outside code
n, te = new()
key(te, K.Key_V, CT); key(te, K.Key_Return); typ(te, "text"); key(te, K.Key_Return); key(te, K.Key_V, CT)
select(te, 0, 0); n.btn_code.click(); pump()
last = te.document().blockCount() - 1
outside = (last, "link", URL)
before = colours(te)
check("set-up: one link in code, one in plain text",
      (before.get(in_code), before.get(outside)) == (CODE, LINK) and te._is_code_block(te.document().begin())
      and not te._is_code_block(te.document().lastBlock()), before)
o, ot = again(n)
check("opened again: the link in code is in the code colour", colours(ot).get(in_code) == CODE, colours(ot))
check("  …the link in plain text is blue", colours(ot).get(outside) == LINK, colours(ot))
check("  …all as it was", colours(ot) == before, colours(ot))
check("  …and nothing is there to undo", not ot.document().isUndoAvailable())
key(ot, K.Key_Z, CT)
check("  …Ctrl+Z changes no colour", colours(ot) == before, colours(ot))

# a note saved by an older build: the blue already in the file, Qt's own blue on the link below the code
data = json.loads(json.dumps(n.get_data())); at = data["content"].index(URL)
data["content"] = data["content"][:at] + data["content"][at:].replace(CODE, LINK, 1)
at = data["content"].rindex(URL)
data["content"] = data["content"][:at] + data["content"][at:].replace(LINK, "#0000ff", 1)
check("set-up: both blues in the file", data["content"].count(LINK) == 1 and "#0000ff" in data["content"])
old = StickyNote(app, "old", data)
check("a note saved with the blue link: code colour", colours(old.text_edit).get(in_code) == CODE, colours(old.text_edit))
check("  …the link below the code: the link blue", colours(old.text_edit).get(outside) == LINK, colours(old.text_edit))

# out of code again it is a link like any other
select(ot, 0, 0); o.btn_code.click(); pump()
check("{ } off: the link is blue again", colours(ot).get(in_code) == LINK, colours(ot))

for old in list(app.notes.values()): app._close_note_widget(old)
print("ALL PASS" if not fails else f"FAILED: {len(fails)}"); sys.stdout.flush()
os._exit(1 if fails else 0)
