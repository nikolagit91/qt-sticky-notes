"""Guard (review 2026-12 K-252, K-253): what a copy gives to other programs.

K-252: the app paints the dark box behind code itself; in the document, and so in a copy, its background is
transparent. Code pasted in LibreOffice was the box's light letters on white paper. The HTML on the clipboard
now has the box's colour; the note's own HTML goes along for a paste in a note, which stays as it was.
K-253: Ctrl+C / Ctrl+X over cells that cut through a merged one, with half an emoji (broken web HTML) in it:
the copy failed, the clipboard was left empty, and Ctrl+X had taken the text.
"""
import sys, os, re, tempfile, atexit, shutil, zipfile
import xml.etree.ElementTree as ET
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
from PyQt6.QtGui import QTextCursor, QTextDocument
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
for _ in range(5): app.processEvents()
app._code_blocks = True
K, CT = Qt.Key, Qt.KeyboardModifier.ControlModifier

def new(text=""):
    for n in list(app.notes.values())[:-8]:
        app._close_note_widget(n); del app.notes[n.note_id]
    te = app.create_new_note().text_edit; te.setFocus()
    for i, line in enumerate(text.split("\n")):
        if i: QTest.keyClick(te, K.Key_Return)
        QTest.keyClicks(te, line)
    return te
def at(te, line, col=0): return te.document().findBlockByNumber(line).position() + col
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c)
def copied(te, key=K.Key_C):
    app.clipboard().setText("OLD"); QTest.keyClick(te, key, CT); return app.clipboard().mimeData()

def lines(doc):
    """Every line: is it code, and its pieces with their look."""
    out, b = [], doc.begin()
    while b.isValid():
        bg, it, r = b.blockFormat().background(), b.begin(), []
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            r.append((f.text(), c.foreground().color().name() if c.foreground().style().value else "",
                      c.background().color().name(c.background().color().NameFormat.HexArgb) if c.background().style().value else "",
                      c.fontWeight(), tuple(c.fontFamilies() or ())))
        out.append((bg.color().name(bg.color().NameFormat.HexArgb) if bg.style().value else "",
                    b.blockFormat().leftMargin(), b.textList() is not None, r)); b = b.next()
    return out

def hidden(html):
    """Pieces of light text another program would show without a dark background of their own."""
    d = QTextDocument(); d.setHtml(html)
    bad = []
    for _, _, _, pieces in lines(d):
        for text, ink, bg, *_ in pieces:
            light = ink and sum(int(ink[i:i+2], 16) for i in (1, 3, 5)) > 450
            dark = len(bg) == 9 and bg[1:3] == "ff" and sum(int(bg[i:i+2], 16) for i in (3, 5, 7)) < 300
            if light and not dark: bad.append((text, ink, bg))
    return bad

def code_note():
    te = new("above\nx = 1\ny = 2\n\nz = 3\nbelow")
    select(te, at(te, 1), at(te, 4, 5)); te.window().btn_code.click(); return te

ALL = {"the whole note": lambda te: (0, at(te, 5, 5)), "the code only": lambda te: (at(te, 1), at(te, 4, 5)),
       "from the text into the code": lambda te: (2, at(te, 2, 3)), "from the code into the text": lambda te: (at(te, 2, 2), at(te, 5, 2)),
       "a part of one code line": lambda te: (at(te, 1), at(te, 1, 3)), "one whole code line": lambda te: (at(te, 2), at(te, 2, 5))}
for name, where in ALL.items():
    te = code_note(); select(te, *where(te))
    # The note's own copy, as it was before: what a paste in a note has to give.
    own = getattr(te, "_selection_mime", te.createMimeDataFromSelection)()
    own_formats = QMimeData()
    for f in own.formats(): own_formats.setData(f, own.data(f))
    md = copied(te)
    check(f"{name}: the code can be read in another program", md.hasHtml() and not hidden(md.html()), hidden(md.html()))
    check(f"{name}: the plain text", md.text() == own.text(), ascii((md.text(), own.text())))
    for host in ("", "host"):
        a, b = new(host), new(host)
        a.insertFromMimeData(own_formats)
        QTest.keyClick(b, K.Key_V, CT)
        check(f"{name}: pasted in a note ({host or 'empty'}) as before", lines(a.document()) == lines(b.document()),
              f"{lines(b.document())}\n        {lines(a.document())}")

te = code_note(); select(te, at(te, 1), at(te, 4, 5)); copied(te)
b = new(); QTest.keyClick(b, K.Key_V, CT)
check("code pasted in an empty note is code, every line", b.toPlainText() == "x = 1\ny = 2\n\nz = 3"
      and all(b._is_code_block(b.document().findBlockByNumber(i)) for i in range(4)), lines(b.document()))
app._apply_theme_live("dark"); te = code_note(); select(te, 0, at(te, 5, 5))
check("a dark note", not hidden(copied(te).html())); app._apply_theme_live("light")

css = 'p { background-color:transparent; } <span style="x">\nb'
te = new(css); te.selectAll(); te.window().btn_code.click(); te.selectAll(); md = copied(te)
d = QTextDocument(); d.setHtml(md.html())
check("code that names the marker itself is copied letter by letter", d.toPlainText() == css, d.toPlainText())

te = new("plain text\nmore"); te.selectAll(); md = copied(te)
check("a copy without code is Qt's own", "background" not in md.html()
      and not [f for f in md.formats() if "sticky" in f], md.formats())

# ── K-253 ──
def cut_merged(emoji, key):
    te = new(); m = QMimeData()
    m.setHtml(f"<table border=1><tr><td rowspan=2>a {emoji} b</td><td>g</td></tr><tr><td>d</td></tr>"
              "<tr><td>e</td><td>f</td></tr></table>")
    te.insertFromMimeData(m)
    t = te.document().rootFrame().childFrames()[0]
    select(te, t.cellAt(1, 1).firstCursorPosition().position(), t.cellAt(2, 0).lastCursorPosition().position())
    return copied(te, key)
te = new(); m = QMimeData()
m.setHtml("<table border=1><tr><td rowspan=2>code</td><td>g</td></tr><tr><td>d</td></tr><tr><td>e</td><td>f</td></tr></table>")
te.insertFromMimeData(m); t = te.document().rootFrame().childFrames()[0]
c = te.textCursor(); c.setPosition(t.cellAt(0, 0).firstCursorPosition().position()); te.setTextCursor(c); te.window().btn_code.click()
select(te, t.cellAt(1, 1).firstCursorPosition().position(), t.cellAt(2, 0).lastCursorPosition().position())
md = copied(te)
check("code only in the merged cell the selection cuts through", "code" in md.text() and not hidden(md.html()), hidden(md.html()))

for key in (K.Key_C, K.Key_X):
    for name, emoji in (("half an emoji", "&#55357;"), ("a whole emoji", "&#128512;")):
        try: md = cut_merged(emoji, key); text = md.text() if md else None
        except Exception as e: text = repr(e)
        check(f"cells through a merged one with {name}, {'Ctrl+C' if key == K.Key_C else 'Ctrl+X'}: all on the clipboard",
              text is not None and all(w in text.split() for w in "abgdef"), ascii(text))

print("FAIL" if fails else "ALL PASS"); sys.stdout.flush(); os._exit(1 if fails else 0)
