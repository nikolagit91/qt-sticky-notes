"""Guard (review 2026-12 K-261, K-262): the note's font is the one picked in it, not the one the caret stands in.

What is typed always takes the note's font. The toolbar shows the font of the text at the caret, but it
wrote that font down as the note's own too: a click in text pasted from a web page (Arial) and the note
was saved with Arial. After it was opened again, or its colour or the theme changed, everything typed
came in Arial, even in the user's own lines. And Copy Note did not hand the picked font on at all.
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


F, WEB = "Noto Serif", "Arial"          # picked in the note, the web page's
def fonts(te):
    """(text, its font) of every piece of the note."""
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); out.append((f.text(), (f.charFormat().fontFamilies() or ["-"])[0])); it += 1
        b = b.next()
    return out
def typed(te, word):
    """The font `word` comes out in, typed at the end of the first line."""
    key(te, K.Key_Home, CT); key(te, K.Key_End); typ(te, word)
    return next((fam for text, fam in fonts(te) if word in text), None)
def note_with_web_text():
    n, te = new(); n._apply_font_family(F); pump(); typ(te, "mine"); key(te, K.Key_Return)
    paste(te, f'<p><span style="font-family:\'{WEB}\'">from web</span></p>', "from web")
    return n, te
def in_web_text(te):
    b = te.document().begin()
    while "from web" not in b.text(): b = b.next()
    at = b.position() + b.text().index("web"); select(te, at, at)

# ── the caret in the web text: shown, not taken over ─────────────────────────
WAYS = {"click": in_web_text,
        "arrow": lambda te: key(te, K.Key_Left),
        "selection": lambda te: (in_web_text(te), key(te, K.Key_Right, SH))}
for name, go in WAYS.items():
    n, te = note_with_web_text(); go(te)
    check(f"{name} in web text: the button shows its font", n.btn_font_family.text() == WEB.split()[0][:6], n.btn_font_family.text())
    check(f"{name}: the note is saved with the picked font", n.get_data()["font_family"] == F, n.get_data()["font_family"])
    n._set_color("#E3F2FD"); pump()
    check(f"{name}: after a new colour typing keeps the picked font", typed(te, "xq") == F, fonts(te))
    n, te = note_with_web_text(); go(te); te = again(n); te.setFocus()
    check(f"{name}: opened again, typing keeps the picked font", typed(te, "xq") == F, fonts(te))

# a note nobody picked a font in keeps the app's
n, te = new("mine"); own = n.get_data()["font_family"]; key(te, K.Key_Return)
paste(te, f'<p><span style="font-family:\'{WEB}\'">from web</span></p>', "from web"); in_web_text(te)
check("no font picked: the note keeps the app's", n.get_data()["font_family"] == own, (own, n.get_data()["font_family"]))

# a bullet put into the emptied note starts in the note's font too
n, te = note_with_web_text(); in_web_text(te)
key(te, K.Key_A, CT); key(te, K.Key_Delete); n._fmt_bullet(QTextListFormat.Style.ListDisc); pump(); typ(te, "item")
check("emptied, then a bullet: the picked font", fonts(te) == [("item", F)], fonts(te))

# ── the font list still opens at the font the button shows ───────────────────
from PyQt6.QtWidgets import QFontDialog
seen = []
QFontDialog.getFont = staticmethod(lambda start, *a, **k: (seen.append(start.family()), (start, False))[1])
n, te = note_with_web_text(); in_web_text(te); n._open_full_font_picker()
key(te, K.Key_Home, CT); key(te, K.Key_Right); n._open_full_font_picker()
check("the font dialog opens at the text's font", seen == [WEB, F], seen)
from PyQt6.QtWidgets import QDialog, QPushButton
def lit_font(n):
    """The font marked in the button's list."""
    got = []
    was, QDialog.exec = QDialog.exec, lambda d: got.extend(b.text() for b in d.findChildren(QPushButton) if b.property("current") == "true")
    try: n._open_font_picker()
    finally: QDialog.exec = was
    return got
n, te = new(); n._apply_font_family("Ubuntu Mono"); pump(); typ(te, "mine"); key(te, K.Key_Return)
paste(te, "<p><span style=\"font-family:'DejaVu Sans'\">from web</span></p>", "from web")
in_web_text(te); check("the list marks the text's font", lit_font(n) == ["DejaVu Sans"], lit_font(n))
key(te, K.Key_Home, CT); key(te, K.Key_Right); check("the list marks the note's font in own text", lit_font(n) == ["Ubuntu Mono"], lit_font(n))
# …also where the text has no say: nothing typed yet, right after a pick or opening
n, te = new(); n._apply_font_family("Ubuntu Mono"); check("just picked: marked", lit_font(n) == ["Ubuntu Mono"], lit_font(n))
m = StickyNote(app, "again", json.loads(json.dumps(n.get_data()))); check("just opened: marked", lit_font(m) == ["Ubuntu Mono"], lit_font(m))

# ── a pick is still the note's, also one over the web text ───────────────────
n, te = note_with_web_text(); in_web_text(te); n._apply_font_family("DejaVu Sans"); pump()
check("a pick in the web text is the note's font", n.get_data()["font_family"] == "DejaVu Sans", n.get_data()["font_family"])

# ── Copy Note (K-262) ────────────────────────────────────────────────────────
def copy_of(n):
    before = set(app.notes); n._copy_note(); pump()
    return next(app.notes[i] for i in app.notes if i not in before)
n, te = new(); n._apply_font_family(F); pump(); typ(te, "mine"); m = copy_of(n)
check("the copy: the button shows the picked font", m.btn_font_family.text() == F.split()[0][:6], m.btn_font_family.text())
check("the copy is saved with it", m.get_data()["font_family"] == F, m.get_data()["font_family"])
check("the copy: typing goes on in it", typed(m.text_edit, "xq") == F, fonts(m.text_edit))
n, te = note_with_web_text(); in_web_text(te); m = copy_of(n)
check("a copy made with the caret in web text has the picked font", typed(m.text_edit, "xq") == F, fonts(m.text_edit))
n, te = new("mine"); m = copy_of(n)
check("no font picked: the copy has the app's", m.get_data()["font_family"] == own, m.get_data()["font_family"])

# ── typing right after opening, before any click or key: the first letter too ─
STARTS = {"an empty note": lambda n, te: None,
          "an empty first line": lambda n, te: (key(te, K.Key_Return), typ(te, "below")),
          "web text first": lambda n, te: paste(te, f'<p><span style="font-family:{WEB}">from web</span></p>', "from web"),
          "own text": lambda n, te: typ(te, "mine")}
for name, fill in STARTS.items():
    for how, get in (("opened", lambda n: again(n)), ("copied", lambda n: copy_of(n).text_edit)):
        n, te = new(); n._apply_font_family(F); pump(); fill(n, te); te = get(n); te.show(); te.setFocus()
        check(f"{name}, {how}: nothing to undo yet", not te.document().isUndoAvailable())
        typ(te, "xq")
        check(f"{name}, {how}: both first letters in the note's font", fonts(te)[0][0][:2] == "xq" and fonts(te)[0][1] == F, fonts(te))
        key(te, K.Key_Z, CT)
        check(f"{name}, {how}: one Ctrl+Z takes them away", "xq" not in te.toPlainText() and not te.document().isUndoAvailable(), te.toPlainText())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush(); os._exit(1 if fails else 0)
