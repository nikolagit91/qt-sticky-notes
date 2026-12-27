"""Guard (review 2026-12 K-197): a link that carries an id stays ONE link.

Every link in a Wikipedia text has one (<a id="mwVA" href="…">hoax</a>). Qt's
HTML reader puts the id on the first letter and takes the "is a link" mark off
the rest: the rest kept Qt's blue, and the saved note had the address on the
first letter only — after a restart "oax" was plain blue text.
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
from PyQt6.QtGui import QTextCursor, QTextDocument
from PyQt6.QtTest import QTest
from sticky_notes import export
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
K, CT = Qt.Key, Qt.KeyboardModifier.ControlModifier
U, V = "https://example.org/Hoax", "https://example.org/Dove"
BLUE = "#1a73e8"

def pump():
    for _ in range(4): app.processEvents()
def new(text=""):
    for old in list(app.notes.values())[:-10]:      # ACTIVE_LIMIT: a question nobody answers here
        app._close_note_widget(old); del app.notes[old.note_id]
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    if text: QTest.keyClicks(n.text_edit, text)
    return n, n.text_edit
def paste(te, html):
    m = QMimeData(); m.setText("x"); m.setHtml(html)
    app.clipboard().setMimeData(m); QTest.keyClick(te, K.Key_V, CT); pump()
def load(html):
    return StickyNote(app, "t", {"id": "t", "content": html, "content_type": "html"})
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data())))
def links(te):
    """[(text, address, colour, underlined)] — each run of characters that IS a link."""
    out, b = [], te.document().begin()
    while b.isValid():
        last = None
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            key = (c.anchorHref(), c.foreground().color().name(), c.fontUnderline()) if c.isAnchor() else None
            if key and key == last: out[-1] = (out[-1][0] + f.text(),) + key
            elif key: out.append((f.text(),) + key)
            last = key
        b = b.next()
    # Qt can keep the two halves of an emoji in two pieces
    return [(t.encode("utf-16", "surrogatepass").decode("utf-16"), *k) for t, *k in out]
def blue(te):
    """Text that only LOOKS like a link."""
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat()
            if not c.isAnchor() and (c.anchorHref() or c.foreground().color().name() == "#0000ff"): out.append(f.text())
        b = b.next()
    return out
HOAX, DOVE = ("hoax", U, BLUE, True), ("dove", V, BLUE, True)

# ── pasted ───────────────────────────────────────────────────────────────────
for label, h, want in (
        ("no id", f'<p>a <a href="{U}">hoax</a>, b</p>', [HOAX]),
        ("an id on the link (Wikipedia)", f'<p>a <a id="mwVA" href="{U}">hoax</a>, b <a id="mwVB" href="{V}">dove</a>.</p>', [HOAX, DOVE]),
        ("a name on the link", f'<p>a <a name="q" href="{U}">hoax</a>, b</p>', [HOAX]),
        ("an id inside the link", f'<p>a <a href="{U}"><span id="q">hoax</span></a>, b</p>', [HOAX]),
        ("an id in the middle of it", f'<p>a <a href="{U}">ho<b id="q">ax</b></a>, b</p>', [HOAX]),
        ("an id on the paragraph", f'<p id="q"><a href="{U}">hoax</a>, b</p>', [HOAX]),
        ("two links side by side", f'<p><a id="p" href="{U}">hoax</a><a id="q" href="{V}">dove</a> b</p>', [HOAX, DOVE]),
        ("a one-letter link with an id, then another link", f'<p><a id="p" href="{U}">h</a><a href="{V}">dove</a> b</p>', [("h", U, BLUE, True), DOVE]),
        ("a link that starts with an emoji", f'<p>a <a id="p" href="{U}">\U0001F600 x</a> b</p>', [("\U0001F600 x", U, BLUE, True)]),
        ("in a list", f'<ul><li id="q"><a id="p" href="{U}">hoax</a> b</li><li><a id="r" href="{V}">dove</a></li></ul>', [HOAX, DOVE]),
        ("an id on plain text: no link", '<p>a <i id="q">hoax</i>, <span id="r">b</span></p>', [])):
    n, te = new(); paste(te, h)
    check(f"pasted, {label}", links(te) == want and not blue(te), (links(te), blue(te)))
    check("…no id is saved", "<a name" not in n.get_data()["content"])
    m = again(n)
    check("…the same after a restart", links(m.text_edit) == want and not blue(m.text_edit), (links(m.text_edit), blue(m.text_edit)))
    check("…and after another one", links(again(m).text_edit) == want, links(again(m).text_edit))

WIKI = f'<p>a <a id="mwVA" href="{U}">hoax</a>, b</p>'
n, te = new("prije "); before = te.toHtml(); paste(te, WIKI); after = te.toHtml()
te.undo(); pump(); check("one Ctrl+Z takes the paste back", te.toHtml() == before, te.toPlainText())
te.redo(); pump(); check("…Ctrl+Y brings the whole link", te.toHtml() == after and links(te) == [HOAX], links(te))
n, te = new(); paste(te, WIKI)
check("it is one piece for the editor too", te._link_run(2) == (2, 6), te._link_run(2))
te.moveCursor(QTextCursor.MoveOperation.End); QTest.keyClicks(te, "xy")
check("text typed after it is no link", links(te) == [HOAX] and te.toPlainText().endswith("bxy"), links(te))
check("a TXT export has the address after the whole word", f"hoax ({U})" in export.to_plain_text(te.document()), export.to_plain_text(te.document()))

# ── a note saved by an older build: the address is on the first letter only ──
def old(rest, first="h", names='<a name="mwVA"></a>'):
    return (f'<p>a {names}<a href="{U}"><span style=" text-decoration: underline; color:{BLUE};">{first}</span></a>{rest} b</p>')
LOST = '<span style=" text-decoration: underline; color:#0000ff;">%s</span>'
m = load(old(LOST % "oax" + ","))
check("an old note: the link is whole again", links(m.text_edit) == [HOAX] and not blue(m.text_edit), (links(m.text_edit), blue(m.text_edit)))
check("…its text is the same", m.text_edit.toPlainText() == "a hoax, b", m.text_edit.toPlainText())
check("…it is no undo step", not m.text_edit.document().isUndoAvailable())
check("…and it is saved whole", links(again(m).text_edit) == [HOAX])
m = load(old(LOST % "o" + '<span style=" font-weight:700; text-decoration: underline; color:#0000ff;">ax</span>'))
check("an old note: a rest that is partly bold", links(m.text_edit) == [HOAX], links(m.text_edit))
m = load("<p>prvi red</p><p></p>" + old(LOST % "oax") + old(LOST % "oax"))
check("an old note: links further down", links(m.text_edit) == [HOAX, HOAX] and not blue(m.text_edit), (links(m.text_edit), blue(m.text_edit)))
# What is NOT the lost rest of a link stays as it is.
H = [("h", U, BLUE, True)]
for label, h in (("blue, not underlined", old('<span style=" color:#0000ff;">oax</span>')),
                 ("underlined in another colour", old('<span style=" text-decoration: underline; color:#ff0000;">oax</span>')),
                 ("after a space of plain text", old(" " + LOST % "oax")),
                 ("the link has no id", old(LOST % "oax", names="")),
                 ("on the next line", old("").replace(" b</p>", "</p><p>" + LOST % "oax" + "</p>"))):
    m = load(h); check(f"not the rest of a link: {label}", links(m.text_edit) == H, links(m.text_edit))
n, te = new(); paste(te, f'<p>a <a id="q" href="{U}">hoax</a>' + LOST % "plavo" + '</p>')
check("not the rest of a link: blue text right after a whole one", links(te) == [HOAX], links(te))
m = load(old(LOST % "oax", first="xh"))
check("not the rest of a link: the link is longer than a letter", [t[0] for t in links(m.text_edit)] == ["xh"], links(m.text_edit))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
