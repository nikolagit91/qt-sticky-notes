"""Guard (review 2026-12 K-198): an emoji that a web page draws as a PICTURE is pasted as the emoji.

WhatsApp Web, X and others put <img alt="😀"> in their text. A note has no
pictures, so the emoji vanished without a trace: "Bok 😀 svijete" came as
"Bok  svijete", and a copied emoji alone pasted nothing. Other pictures still go.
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
def look(te):
    """[(list item?, code line?, [(text, colour, family, inline code?, weight, size)])] per line, as seen."""
    out, b = [], te.document().begin()
    while b.isValid():
        runs, it = [], b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            key_ = (c.foreground().color().name() if c.foreground().style().value else "", (c.fontFamilies() or [""])[0].replace("Sans Serif", ""),
                    c.background().style().value != 0, c.font().weight(), c.fontPointSize() or float(te.document().defaultFont().pointSize()))
            if runs and runs[-1][1:] == key_: runs[-1] = (runs[-1][0] + f.text(),) + key_
            else: runs.append((f.text(),) + key_)
        out.append((b.textList() is not None, te._is_code_block(b), runs)); b = b.next()
    return out

def img(alt): return f'<img alt="{alt}" src="https://example.invalid/e.png" width="20">'
G = "\U0001F600"
for e in (G, "\u2764\ufe0f", "\U0001F44D\U0001F3FD", "\U0001F1ED\U0001F1F7", "1\ufe0f\u20e3", "\U0001F468\u200d\U0001F469\u200d\U0001F467", "\u203c\ufe0f", "\u2705"):
    n, te = new(); paste(te, f"<p>Bok {img(e)} svijete</p>", f"Bok {e} svijete")
    check(f"in a sentence: {e}", te.toPlainText() == f"Bok {e} svijete", repr(te.toPlainText()))
    check("…and after a restart", again(n).toPlainText() == f"Bok {e} svijete", repr(again(n).toPlainText()))
n, te = new(); paste(te, img(G), G); check("an emoji copied alone", te.toPlainText() == G, repr(te.toPlainText()))
c = QTextCursor(te.document()); c.movePosition(QTextCursor.MoveOperation.NextCharacter)
check("…and is text, no picture any more", not c.charFormat().isImageFormat() and not c.charFormat().hasProperty(0x2f00), c.charFormat().properties())
n, te = new("staro"); te.selectAll(); paste(te, img(G) + img(G), G + G); check("two, over a selection", te.toPlainText() == G + G, repr(te.toPlainText()))
typ(te, "!"); check("typing goes on after it", te.toPlainText() == G + G + "!", repr(te.toPlainText()))
n, te = new("prije "); paste(te, f"<p><b>{img(G)}x</b></p>"); te.undo(); pump()
check("one Ctrl+Z takes it back", te.toPlainText() == "prije ", repr(te.toPlainText()))
n, te = new(); paste(te, f'<p>a <a href="https://example.org/x">{img(G)} link</a> kraj</p>')
check("inside a link it is part of the link", te._link_run(2) == (2, 9), te._link_run(2))
check("loaded from a file too", load(f"<p>a {img(G)} b</p>").text_edit.toPlainText() == f"a {G} b")
n, te = new(); paste(te, f"<ul><li>{img(G)} jedan</li><li>dva {img(G)}</li></ul>")
check("in a list", te.toPlainText().split("\n")[-2:] == [f"{G} jedan", f"dva {G}"], repr(te.toPlainText()))

# Every other picture goes, whatever its description says.
for alt in ("", "Mapa", "slika 1", ":smile:", G + " nasmijano lice", "\u2610", "\u2611\ufe0f", "5", "#", "\u0161", "...", "\ufffc", G * 20):
    n, te = new(); paste(te, f"<p>a{img(alt)}b</p>")
    check(f"no emoji, so only the picture goes: alt={alt[:12]!r}", te.toPlainText() == "ab", repr(te.toPlainText()))
n, te = new("vazno"); te.selectAll(); paste(te, img("Mapa"), "Mapa")
check("a picture alone still does nothing to the selected text", te.toPlainText() == "vazno", repr(te.toPlainText()))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
