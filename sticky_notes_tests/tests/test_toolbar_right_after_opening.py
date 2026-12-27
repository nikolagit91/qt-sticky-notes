"""Guard (review 2026-12 O-128): the toolbar of a note just opened shows the text the caret stands at.

It showed the note before its text was read: "13" and B off next to a bold 24 pt heading, until the
first click in the text. Now it is the same as after that click.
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
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data())))


def shown(n):
    return dict(size=n.font_size_label.text(), font=n.btn_font_family.text(), colour=n._text_color,
                **{k: getattr(n, "btn_" + k).isChecked() for k in ("bold", "italic", "underline", "strike", "bullet", "check", "code", "inline_code")})
def big(n): n._apply_font_size(24); n._fmt_bold()
WEB = '<p><span style="font-family:Arial;font-size:24pt">from web</span></p>'
NOTES = {
    "a bold 24 pt line":     lambda n, te: (big(n), typ(te, "abc")),
    "a bold 24 pt bullet":   lambda n, te: (big(n), n._fmt_bullet(QTextListFormat.Style.ListDisc), typ(te, "abc")),
    "a 24 pt empty bullet":  lambda n, te: (n._apply_font_size(24), n._fmt_bullet(QTextListFormat.Style.ListDisc)),
    "a 24 pt checklist row": lambda n, te: (n._apply_font_size(24), n.btn_check.click(), typ(te, "abc")),
    "italic red text":       lambda n, te: (n._fmt_italic(), n._apply_text_color("#e53935"), typ(te, "abc")),
    "web text":              lambda n, te: paste(te, WEB, "from web"),
    "a code block":          lambda n, te: (n._toggle_code_block(), typ(te, "abc")),
    "inline code":           lambda n, te: (n._toggle_inline_code(), typ(te, "abc")),
    "plain text":            lambda n, te: typ(te, "abc"),
    "nothing":               lambda n, te: None,
}
for name, fill in NOTES.items():
    for locked in (False, True):
        n, te = new(); fill(n, te); pump(); family = n.get_data()["font_family"]; n.locked = locked
        m = again(n); m.show(); pump(); opened = shown(m); o = m.text_edit
        check(f"{name}{', locked' if locked else ''}: the picked font is still the note's", m.get_data()["font_family"] == family, m.get_data()["font_family"])
        check(f"{name}{', locked' if locked else ''}: nothing to undo", not o.document().isUndoAvailable())
        o.setFocus(); c = o.textCursor(); at = c.position()          # away and back: what a click there shows
        c.movePosition(QTextCursor.MoveOperation.End); o.setTextCursor(c); c.setPosition(at); o.setTextCursor(c); pump()
        check(f"{name}{', locked' if locked else ''}: the toolbar is as after a click", opened == shown(m), (opened, shown(m)))
n, te = new(); big(n); typ(te, "abc"); m = again(n)
check("24 and B are lit", (m.font_size_label.text(), m.btn_bold.isChecked()) == ("24", True), shown(m))
n, te = new(); n._apply_font_size(24); n._fmt_bullet(QTextListFormat.Style.ListDisc); pump(); m = again(n)
check("an empty 24 pt bullet shows 24", m.font_size_label.text() == "24", m.font_size_label.text())
app._default_font_size = 24; n, te = new(); m = again(n)
check("an empty note made with the default size 24 shows 24", m.font_size_label.text() == "24", m.font_size_label.text())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush(); os._exit(1 if fails else 0)
