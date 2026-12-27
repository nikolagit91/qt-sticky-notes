"""Guard (review 2026-12 K-201): a list item looks the same after a restart.

Qt saves the item's own (marker) format as the style of its <li>, and text that
has no colour, weight or size of its own takes it from there: Enter in a red
item, "default colour" on the new one — red again after a restart. The same after
a paste over a whole list was taken back with Ctrl+Z.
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
                    c.background().style().value != 0, (c.font().weight(), c.font().underline(), c.font().strikeOut()), c.fontPointSize() or float(te.document().defaultFont().pointSize()))
            if runs and runs[-1][1:] == key_: runs[-1] = (runs[-1][0] + f.text(),) + key_
            else: runs.append((f.text(),) + key_)
        out.append((b.textList() is not None, te._is_code_block(b), runs)); b = b.next()
    return out

def same(name, n, te): check(name, look(again(n)) == look(te), (look(te), look(again(n))))
def item(text="prva"):
    n, te = new(text); bullets(te); te.moveCursor(QTextCursor.MoveOperation.End); pump(); return n, te
n, te = item(); te.selectAll(); n._apply_text_color("#c62828"); te.moveCursor(QTextCursor.MoveOperation.End); key(te, K.Key_Return); typ(te, "druga")
select(te, 5, 10); te.clear_foreground_preserving_links(); pump()
check("setup: the second item has no colour, the first is red", [r[2][0][1] for r in look(te)] == ["#c62828", ""], look(te))
steps = te.document().availableUndoSteps(); html = te.toHtml()
same("the default colour on an item made in a red one", n, te)
check("saving writes nothing into the note", te.document().availableUndoSteps() == steps and te.toHtml() == html)
for name, h in (("a styled item", '<ul><li style="font-weight:700;font-size:20pt;color:#c62828"><b>debelo</b></li></ul>'), ("a heading", "<ul><li><h1>Naslov</h1></li></ul>")):
    n, te = item("stavka"); before = look(te); te.selectAll(); paste(te, h); key(te, K.Key_Z, CT)
    check(f"{name} pasted over the list, Ctrl+Z: back on the screen", [r[0] for r in look(te)[0][2]] == ["stavka"] and look(te) == before, look(te))
    same("…and after a restart", n, te)
    key(te, K.Key_Y, CT); check("…Ctrl+Y still works", te.toPlainText().strip() in ("debelo", "Naslov"), te.toPlainText())
n, te = new(); te.toggle_inline_code(); pump(); typ(te, "kod"); bullets(te); c = QTextCursor(te.document().begin()); c.setBlockCharFormat(te.currentCharFormat())
check("setup: the line itself has the inline background", te._is_inline_code(te.document().begin().charFormat()))
check("…it is not saved as the item's background (K-200)", "background-color" not in n.get_data()["content"].split("<li", 1)[1].split("<span")[0], n.get_data()["content"][-300:])
same("…and the item stays an item", n, te)
for name, css, toggle in (("underline", "underline", lambda: key(te, K.Key_U, CT)), ("strike", "line-through", lambda: (n._fmt_strike(), pump()))):
    n = load(f'<ul><li>prva</li><li style=" text-decoration: {css};" style=" margin-top:0px;">druga</li></ul>'); te = n.text_edit; n.show(); pump()
    on = look(te)[1][2][0][4][1:]; select(te, 5, 10); toggle(); off = look(te)[1][2][0][4][1:]
    own = te.document().lastBlock().charFormat().font()
    check(f"setup: {name} turned off in the text, the item's own format still has it", any(on) and not any(off) and (own.underline() or own.strikeOut()), (on, off))
    same(f"{name} turned off stays off", n, te)
# K-204: a size equal to the note's own is not written for a sub-item, which then took its parent's.
for big, small in ((20, 13), (20, 16), (9, 13)):
    n, te = item(); te.selectAll(); n._apply_font_size(big, te.textCursor()); pump(); te.moveCursor(QTextCursor.MoveOperation.End)
    key(te, K.Key_Return); typ(te, "roditelj"); key(te, K.Key_Return); key(te, K.Key_Tab); typ(te, "dijete")
    p = te.toPlainText().index("dijete"); select(te, p, p + 6); n._apply_font_size(small, te.textCursor()); pump()
    check(f"setup: parent {big}, sub-item {small}", [r[2][0][5] for r in look(te)][1:] == [float(big), float(small)], look(te))
    same(f"a sub-item set to {small} under a {big} pt item", n, te)
# K-206: the marker too. A sub-item in the note's own size takes the size off the parent's <li>,
# so the parent's bullet or number came back small; loading fits it to the item's first letter.
def markers(t):
    d = t.document(); size = d.defaultFont().pointSizeF()
    return [(b.charFormat().fontPointSize() or size) for b in (d.findBlockByNumber(i) for i in range(d.blockCount())) if b.textList() is not None]
def picture(n):
    n.resize(300, 190); n.show(); n.text_edit.moveCursor(QTextCursor.MoveOperation.End); n.text_edit.clearFocus(); pump()
    return n.text_edit.viewport().grab().toImage()
for style in (QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListDecimal):
    for big, small in ((20, 13), (20, 16), (9, 13)):
        n, te = new(); n._fmt_bullet(style); typ(te, "voda"); te.selectAll(); n._apply_font_size(big, te.textCursor()); pump(); te.moveCursor(QTextCursor.MoveOperation.End)
        key(te, K.Key_Return); key(te, K.Key_Tab); typ(te, "sok"); select(te, 5, 8); n._apply_font_size(small, te.textCursor()); pump()
        m = StickyNote(app, "again", json.loads(json.dumps(n.get_data())))
        check(f"{style.name}, {big} over {small}: the markers keep their size", markers(m.text_edit) == markers(te) == [float(big), float(small)], (markers(te), markers(m.text_edit)))
        check("…and the note looks exactly the same", picture(m) == picture(n))
        check("…no undo step, and the same once more", not m.text_edit.document().isUndoAvailable() and markers(again(m)) == markers(te), markers(again(m)))
n, te = item("prvo"); key(te, K.Key_Return); typ(te, "voda"); select(te, 5, 9); n._apply_font_size(20, te.textCursor()); pump(); te.moveCursor(QTextCursor.MoveOperation.End)
key(te, K.Key_Return); key(te, K.Key_Tab); typ(te, "sok"); select(te, 10, 13); n._apply_font_size(13, te.textCursor()); pump()
check("a big item further down keeps its marker too", markers(again(n)) == markers(te) == [13.0, 20.0, 13.0], (markers(te), markers(again(n))))
m = load('<ul><li style=" margin-top:0px;"><span style=" font-size:20pt;">voda</span><ul><li>sok</li><li></li></ul></li></ul>')
check("a note already saved with the small marker is put right", markers(m.text_edit)[:2] == [20.0, 13.0], markers(m.text_edit))
# Plain text typed after a link keeps "FontUnderline" although it is not underlined
# (TextUnderlineStyle 0), and Enter hands both to the next item (tester, seed 542).
n, te = item(); c = QTextCursor(te.document()); c.select(QTextCursor.SelectionType.Document); f = c.charFormat()
f.setProperty(0x2005, True); f.setProperty(0x2023, 0); c.setCharFormat(f); QTextCursor(te.document().begin()).setBlockCharFormat(f)
check("setup: the text is not underlined", not look(te)[0][2][0][4][1], look(te))
same("a leftover underline property underlines nothing", n, te)
n, te = item("debela"); te.selectAll(); n._fmt_bold(); pump(); te.moveCursor(QTextCursor.MoveOperation.End); n._fmt_bold(); typ(te, " pa ne")
same("an item partly bold", n, te)
n, te = item(); te.selectAll(); n._apply_text_color("#c62828"); pump(); a = te.document().begin().charFormat(); b = again(n).document().begin().charFormat()
check("a marker that matches its text keeps its colour", a.foreground() == b.foreground(), (a.foreground().color().name(), b.foreground().color().name()))
# Qt puts a sub-list — and an ordinary line after it — INSIDE the parent's <li>.
n, te = item(); te.selectAll(); n._apply_text_color("#c62828"); n._fmt_bold(); pump(); te.moveCursor(QTextCursor.MoveOperation.End)
key(te, K.Key_Return); typ(te, "roditelj"); key(te, K.Key_Return); key(te, K.Key_Tab); typ(te, "dijete"); key(te, K.Key_Return); typ(te, "zadnje")
p = te.toPlainText().index("dijete"); select(te, p, p + 13); te.clear_foreground_preserving_links(); pump()
check("setup: the parent is red, its sub-items are not", [r[2][0][1] for r in look(te)] == ["#c62828", "#c62828", "", ""], look(te))
same("sub-items of a red item", n, te)
m = load('<ul><li style=" font-size:24pt;" style=" margin-top:0px;"><span style=" font-size:24pt;">velika</span><ul><li>mala</li></ul></li></ul><p>iza</p>'); t = m.text_edit
for b in (1, 2):                       # text with no size of its own, inside and after the sub-list
    c = QTextCursor(t.document().findBlockByNumber(b)); c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
    f = c.charFormat(); f.clearProperty(0x2001); f.clearProperty(0x1FE1); c.setCharFormat(f)
same("a sub-item and the line after the sub-list keep their size", m, t)
n, te = item(); te.selectAll(); n._apply_text_color("#c62828"); te.moveCursor(QTextCursor.MoveOperation.End); key(te, K.Key_Return); typ(te, "roditelj")
key(te, K.Key_Return); key(te, K.Key_Tab); typ(te, "dijete"); key(te, K.Key_Return); key(te, K.Key_Backtab, SH); typ(te, "susjed")
p = te.toPlainText().index("susjed"); select(te, p, p + 6); te.clear_foreground_preserving_links(); pump()
levels = [te.document().findBlockByNumber(i).textList().format().indent() for i in range(4)]
marker = lambda t: t.document().findBlockByNumber(1).charFormat().foreground().color().name()
check("setup: item, item, sub-item, item; the second one's marker is red", levels == [1, 1, 2, 1] and marker(te) == "#c62828", (levels, marker(te)))
same("the next item on the same level", n, te)
check("…it does not cost the red one its marker's colour", marker(again(n)) == "#c62828", marker(again(n)))
n, te = item(); te.selectAll(); n._apply_text_color("#c62828"); te.moveCursor(QTextCursor.MoveOperation.End); key(te, K.Key_Return); typ(te, "druga")
select(te, 5, 10); te.clear_foreground_preserving_links(); pump(); ids = set(app.notes); n._copy_note(); pump()
copy = [app.notes[i] for i in app.notes if i not in ids]
check("Duplicate gives the same look", copy and look(copy[0].text_edit) == look(te), copy and look(copy[0].text_edit))
te.selectAll(); key(te, K.Key_C, CT); m, t2 = new(); key(t2, K.Key_V, CT)
check("so does copying the items", look(t2) == look(te), look(t2))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
