"""Guard (K-230, review 2026-12 pass 7 comb 11): pasted text whose font has a BLANK name
(a web page's font-family:' ').

With the caret in it the toolbar took that name for the note's own font and then failed on
it; the name was saved with the note, and at the next start the same line failed again: the
note did not open. The text stayed in notes.json, out of the user's reach. A blank name is
now no name, both from the caret and from the file.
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
NOTES = os.path.join(_DATA, "notes.json")
errors = []
sys.excepthook = lambda *e: errors.append(repr(e[1]))    # a slot that fails says so here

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

def on_disk(word):
    return next(d for d in json.load(open(NOTES, encoding="utf-8")) if word in d["content"])
def caret(te, word):
    select(te, *(te.document().find(word).selectionStart() + 2,) * 2)

BLANK = ("' '", "'\u00a0'", "'\u2003'", "'  ',serif")
for name in BLANK:
    errors.clear(); n, te = new("mine "); own = n._current_font_family
    paste(te, "ab word cd", f"<p>ab <span style=\"font-family:{name}\">word</span> cd</p>")
    caret(te, "word")
    check(f"{ascii(name)}: the toolbar does not fail on it", not errors, errors)
    check(f"{ascii(name)}: the font the list opens at is a real name", n._shown_font_family.strip() != "", ascii(n._shown_font_family))
    if "serif" not in name:
        check(f"{ascii(name)}: ... the note's", n._shown_font_family == own, ascii(n._shown_font_family))
    check(f"{ascii(name)}: the note keeps its own", n._current_font_family == own, ascii(n._current_font_family))
    app._do_save(); saved = on_disk("word")
    check(f"{ascii(name)}: saved with a real name", saved["font_family"].strip() != "", ascii(saved["font_family"]))
    typ(te, "x"); select(te, 0, 9); check(f"{ascii(name)}: typing and selecting there too", not errors, errors)

# the first name that IS one shows on the button, as it does for an ordinary font
n, te = new(); paste(te, "word", "<p><span style=\"font-family:' ',Arial\">word</span></p>"); caret(te, "word")
check("' ',Arial: the button says Arial", n.btn_font_family.text() == "Arial", n.btn_font_family.text())
n, te = new(); paste(te, "word", "<p><span style=\"font-family:Arial\">word</span></p>"); caret(te, "word")
check("Arial: as before", (n.btn_font_family.text(), n._shown_font_family) == ("Arial", "Arial"))

# a note already saved with a blank name opens again, whole, and is saved with a real one
for name in (" ", "\u00a0", "\t"):
    for old in list(app.notes.values()): app._close_note_widget(old)
    app.notes.clear(); errors.clear()
    json.dump([{"id": "a", "content": "<p>precious <b>text</b></p>", "content_type": "html", "font_family": name,
                "title": "T", "geometry": [10, 10, 300, 250]}, {"id": "b", "content": "other"}],
              open(NOTES, "w", encoding="utf-8"))
    app._load_notes(); pump()
    check(f"{ascii(name)} in the file: both notes open", sorted(app.notes) == ["a", "b"], (list(app.notes), app._unloaded_notes))
    check(f"{ascii(name)} in the file: no message", app._storage_alerts == [], app._storage_alerts); app._storage_alerts.clear()
    if "a" in app.notes:
        check(f"{ascii(name)} in the file: the text is there", app.notes["a"].text_edit.toPlainText() == "precious text")
        app._do_save(); check(f"{ascii(name)} in the file: healed", on_disk("precious")["font_family"].strip() != "")

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
