"""Guard (review 2026-12 K-264): a word typed over a selection comes out in ONE font, the note's.

What is typed over a selection takes the look of its first character (K-151): bold, size, colour. It took
the font too, but only the first letter: after it the typing font was the note's again (K-261), so a word
typed over one from a web page was "z" in Arial and "amjena" in Courier. By key and by input method alike.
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
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data()))).text_edit


from PyQt6.QtGui import QInputMethodEvent, QColor, QFont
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
def by_key(te, t): typ(te, t)
def by_ime(te, t):
    for ch in t:
        e = QInputMethodEvent(); e.setCommitString(ch); app.sendEvent(te, e); pump()
def by_preedit(te, t):
    app.sendEvent(te, QInputMethodEvent(t[0], [])); pump(); by_ime(te, t)
def pieces(te, word): return [p for p in fonts(te) if set(p[0]) & set(word)]
def web(n, te): paste(te, f'<p><span style="font-family:{WEB}">from web here</span></p>', "from web here")
def own_two(n, te): n._apply_font_family("Ubuntu Mono"); typ(te, "from web"); n._apply_font_family(F); typ(te, " here")
def no_font(n, te): paste(te, None, "from web here")
def item(n, te): n._fmt_bullet(QTextListFormat.Style.ListDisc); web(n, te)
def check_item(n, te): n.btn_check.click(); pump(); web(n, te)
def over_word(te): at = te.toPlainText().index("web"); select(te, at, at + 3)
def over_all(te): key(te, K.Key_A, CT)

TEXTS = {"web text": web, "own text in another picked font": own_two, "text with no font": no_font,
         "web text in a bullet": item, "web text in a checklist": check_item}
for name, fill in TEXTS.items():
    for over, sel in (("a word", over_word), ("everything", over_all)):
        for how, put in (("keys", by_key), ("input method", by_ime), ("composing", by_preedit)):
            for state in ("same", "opened"):
                n, te = new(); n._apply_font_family(F); pump(); fill(n, te)
                if state == "opened": te = again(n); te.show(); te.setFocus(); pump()
                before = te.toPlainText(); sel(te); put(te, "XYZ")
                got = pieces(te, "XYZ")
                check(f"{name}, over {over}, {how}, {state}: one font, the note's", {f for _, f in got} == {F} and "XYZ" in te.toPlainText(), fonts(te))

# one Ctrl+Z more than the letters' own is not needed: the first one brings the word back
n, te = new(); n._apply_font_family(F); pump(); web(n, te); over_word(te); typ(te, "X"); key(te, K.Key_Z, CT)
check("Ctrl+Z after one letter: the word is back in its font", fonts(te)[0] == ("from web here", WEB), fonts(te))

# ── the rest of the look still comes from what was selected (K-151) ──────────
n, te = new(); n._apply_font_family(F); pump()
paste(te, f'<p>x <span style="font-family:{WEB};font-size:24pt;font-weight:700;color:#e53935">web</span> y</p>', "x web y")
over_word(te); typ(te, "XYZ"); c = te.document().find("XYZ"); f = c.charFormat()
check("bold, size and colour stay", f.fontWeight() >= QFont.Weight.Bold and f.fontPointSize() == 24 and f.foreground().color() == QColor("#e53935"),
      (f.fontWeight(), f.fontPointSize(), f.foreground().color().name()))
check("...in the note's font, all of it", pieces(te, "XYZ") == [("XYZ", F)], fonts(te))

# ── code stays code ──────────────────────────────────────────────────────────
from sticky_notes.widgets import CODE_FONT_FAMILY as MONO
n, te = new(); n._apply_font_family(F); pump(); n._toggle_code_block(); pump(); typ(te, "from web here"); over_word(te); typ(te, "XYZ")
check("over a word in a code block: monospace", {f for _, f in fonts(te)} == {MONO}, fonts(te))
n, te = new(); n._apply_font_family(F); pump(); typ(te, "a "); n._toggle_inline_code(); typ(te, "from web"); over_word(te); typ(te, "XYZ")
check("over a word of inline code: monospace", {f for _, f in pieces(te, "XYZ")} == {MONO}, fonts(te))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush(); os._exit(1 if fails else 0)
