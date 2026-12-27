"""Guard (review 2026-12 K-185): text around a stray U+FFFC survives a restart.

U+FFFC stands for a picture in plain text (Qt and many programs put it there when
text with a picture is copied as text). In a note it was an ordinary character,
and Qt's toHtml() leaves out the WHOLE run of text around one that is no picture:
everything was on the screen, and after a restart it was gone, without a word.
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
from PyQt6.QtGui import QInputMethodEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
K, CT = Qt.Key, Qt.KeyboardModifier.ControlModifier
CTSH = CT | Qt.KeyboardModifier.ShiftModifier

def pump():
    for _ in range(4): app.processEvents()
def new():
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump(); return n, n.text_edit
def key(te, k, m=Qt.KeyboardModifier.NoModifier): QTest.keyClick(te, k, m); pump()
def clip(text=None, html=None):
    m = QMimeData()
    if html is not None: m.setHtml(html)
    if text is not None: m.setText(text)
    app.clipboard().setMimeData(m)
def after_restart(n):
    """What the saved file gives back."""
    app._do_save()
    rec = next(d for d in json.load(open(os.path.join(_DATA, "notes.json"))) if d["id"] == n.note_id)
    m = StickyNote(app, "again", rec); t = m.text_edit.toPlainText(); m.stop_timers(); m.deleteLater()
    return t
def same(label, n, words):
    t, r = n.text_edit.toPlainText(), after_restart(n)
    check(f"{label}: the text is there after a restart", r == t and all(w in r for w in words), (t, r))

# ── plain text from another program ──────────────────────────────────────────
n, te = new(); clip("prije \ufffc poslije"); key(te, K.Key_V, CT)
same("plain text with U+FFFC", n, ("prije", "poslije"))
check("…and only that character goes", te.toPlainText() == "prije  poslije", te.toPlainText())
key(te, K.Key_Z, CT)
check("…one Ctrl+Z takes the paste back", te.toPlainText() == "", te.toPlainText())
n, te = new(); clip(html="<p>prije <b>\ufffc</b> poslije</p><p>\ufffcdrugi red\ufffc</p>"); key(te, K.Key_V, CT)
same("HTML with U+FFFC", n, ("prije", "poslije", "drugi red"))
n, te = new(); clip("\U0001f600 pr\ufffcije \U0001f600\ufffc\U0001f600 iza"); key(te, K.Key_V, CT)
same("among emoji (two UTF-16 units each)", n, ("prije", "iza"))
check("…the emoji stay whole", te.toPlainText() == "\U0001f600 prije \U0001f600\U0001f600 iza", te.toPlainText())

# ── the same into a code block and a checklist row ───────────────────────────
clip("lijevo \ufffc desno")
n, te = new(); QTest.keyClicks(te, "vazno "); key(te, K.Key_V, CTSH); QTest.keyClicks(te, " kraj")
same("Ctrl+Shift+V", n, ("vazno", "lijevo", "desno", "kraj"))
n, te = new(); te.toggle_code_block(); QTest.keyClicks(te, "kod "); key(te, K.Key_V, CT)
same("into a code block", n, ("kod", "lijevo", "desno"))
n, te = new(); n._toggle_checklist(); QTest.keyClicks(te, "kupi "); key(te, K.Key_V, CTSH)
same("into a checklist row", n, ("kupi", "lijevo", "desno"))

# ── an input method, and a note from a file ──────────────────────────────────
n, te = new(); QTest.keyClicks(te, "ab"); ev = QInputMethodEvent(); ev.setCommitString("x\ufffcy"); app.sendEvent(te, ev); pump()
same("an input method", n, ("abxy",))
for kind, content in (("plain", "prije \ufffc poslije"), ("html", "<p>prije \ufffc poslije</p>")):
    m = StickyNote(app, "f", {"id": "f", "content": content, "content_type": "html" if kind == "html" else ""})
    app.notes["f"] = m
    same(f"a note from a file ({kind})", m, ("prije", "poslije"))
    check("…and loading is no undo step", not m.text_edit.document().isUndoAvailable())
    app.notes.pop("f"); m.stop_timers(); m.deleteLater()

# ── a key that carries it (automatic typing: xdotool, XTest, a keymap) ─────────
# Not every character comes through the input method: a key event with text
# went straight in (review 2026-12 K-193).
from PyQt6.QtCore import QEvent
from PyQt6.QtGui import QKeyEvent
def typed(te, text):
    for t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        app.sendEvent(te, QKeyEvent(t, 0, Qt.KeyboardModifier.NoModifier, text))
    pump()
n, te = new(); QTest.keyClicks(te, "prije "); typed(te, "\ufffc"); QTest.keyClicks(te, " poslije")
same("a key with U+FFFC", n, ("prije", "poslije"))
check("…the key brings nothing", te.toPlainText() == "prije  poslije", te.toPlainText())
n, te = new(); typed(te, "a\ufffcb")
check("a key with U+FFFC among letters: the letters come", te.toPlainText() == "ab", te.toPlainText())

print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
