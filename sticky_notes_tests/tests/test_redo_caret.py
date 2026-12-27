"""Guard (review 2026-12 K-203): Ctrl+Y leaves the caret where the redone action had left it.

Qt puts it after the LAST thing it redid. Most of our actions end with a change
of a line's format (margins, list, code box), and after one of those Qt goes to
the start of the NEXT line: what was typed then landed in the wrong line.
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


from PyQt6.QtCore import Qt, QMimeData, QPoint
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
S = QTextListFormat.Style
def web(h, t="x"): return lambda n, te: paste(te, h, t)
def k(*a): return lambda n, te: key(te, *a)
def word(te): te.moveCursor(QTextCursor.MoveOperation.StartOfWord, QTextCursor.MoveMode.KeepAnchor)
def lines(n, te): te.setPlainText("jedan\ndva tri\ncetiri\npet")
def start(make): return lambda n, te: (lines(n, te), te.selectAll(), make(n, te))
CONTEXTS = {"text": lines, "a list": start(lambda n, te: n._fmt_bullet(S.ListDisc)),
            "a checklist": start(lambda n, te: te.toggle_checklist()), "code": start(lambda n, te: te.toggle_code_block())}
ACTIONS = {"web text": web("<p>abc</p>"), "a web list": web("<ul><li>a</li><li>b</li></ul>"), "web checklist rows": web("<p>\u2610 a</p><p>\u2610 b</p>", "\u2610 a\n\u2610 b"),
           "web code": web('<pre style="background:#eee">a\nb</pre>', "a\nb"), "two plain lines": lambda n, te: paste(te, None, "a\nb", CT | SH),
           "\u2611 button": lambda n, te: te.toggle_checklist(), "{ } button": lambda n, te: te.toggle_code_block(), "<> button": lambda n, te: te.toggle_inline_code(),
           "bullets on": lambda n, te: n._fmt_bullet(S.ListSquare), "bullets off": lambda n, te: n._fmt_bullet(None), "Tab": k(K.Key_Tab), "Shift+Tab": k(K.Key_Backtab, SH),
           "Enter": k(K.Key_Return), "Ctrl+Enter": k(K.Key_Return, CT), "Backspace": k(K.Key_Backspace), "Delete": k(K.Key_Delete),
           "Alt+Up": k(K.Key_Up, M.AltModifier), "Alt+Down": k(K.Key_Down, M.AltModifier), "a tick": lambda n, te: te.toggle_checkbox(te.textCursor().block().position()),
           "bold": lambda n, te: (word(te), n._fmt_bold()), "size": lambda n, te: (word(te), n._apply_font_size(20, te.textCursor())), "typing": lambda n, te: typ(te, "ab")}
def undo_all(te):
    n = 0
    while te.document().isUndoAvailable() and n < 6: key(te, K.Key_Z, CT); n += 1
    return n
tried = 0
for cn, make in CONTEXTS.items():
    for an, act in ACTIONS.items():
        wrong = []
        for where in ("its start", "the middle", "its end"):
            n, te = new(); make(n, te); pump(); te.document().clearUndoRedoStacks()
            b = te.document().findBlockByNumber(1); a, z = te._text_start(b), b.position() + b.length() - 1
            p = {"its start": a, "the middle": a + 3, "its end": z}[where]; select(te, p, p)
            act(n, te); pump(); text, caret = te.toPlainText(), te.textCursor().position()
            if not te.document().isUndoAvailable(): continue
            tried += 1; steps = undo_all(te)
            for _ in range(steps): key(te, K.Key_Y, CT)
            if te.toPlainText() != text or te.textCursor().position() != caret or te.textCursor().hasSelection(): wrong.append((where, caret, te.textCursor().position()))
        check(f"{an} in {cn}", not wrong, wrong)
check("setup: the actions did something", tried > 180, tried)

def after_paste():
    n, te = new(); lines(n, te); te.document().clearUndoRedoStacks(); select(te, 9, 9); paste(te, "<p>abc</p>"); return n, te
n, te = after_paste(); key(te, K.Key_Z, CT); key(te, K.Key_Y, CT); typ(te, "X")
check("what is typed next lands in that line", te.toPlainText() == "jedan\ndvaabcX tri\ncetiri\npet", te.toPlainText())
n, te = after_paste(); key(te, K.Key_End); typ(te, "Y"); key(te, K.Key_Z, CT); key(te, K.Key_Z, CT); key(te, K.Key_Y, CT); one = te.textCursor().position(); key(te, K.Key_Y, CT)
check("two steps back and forth", (one, te.textCursor().position()) == (12, 17) and te.toPlainText() == "jedan\ndvaabc triY\ncetiri\npet", (one, te.textCursor().position(), te.toPlainText()))
n, te = after_paste(); key(te, K.Key_End, CT); typ(te, "Y"); key(te, K.Key_Home, CT); key(te, K.Key_Z, CT)
check("Ctrl+Z still goes to the change it takes back", te.textCursor().position() == len("jedan\ndvaabc tri\ncetiri\npet"), te.textCursor().position())
n, te = after_paste(); key(te, K.Key_Home, CT); moved = te.textCursor().position(); key(te, K.Key_Z, CT); key(te, K.Key_Y, CT)
check("moved away by a key before Ctrl+Z: Ctrl+Y goes to the change", moved == 0 and te.textCursor().position() == 12, (moved, te.textCursor().position()))
n, te = after_paste(); r = te.cursorRect(QTextCursor(te.document())); QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, pos=r.center()); pump(); moved = te.textCursor().position(); key(te, K.Key_Z, CT); key(te, K.Key_Y, CT)
check("clicked away before Ctrl+Z: Ctrl+Y goes to the change", moved == 0 and te.textCursor().position() == 12, (moved, te.textCursor().position()))
n, te = after_paste(); key(te, K.Key_Z, CT); typ(te, "Q"); key(te, K.Key_Y, CT); p = te.textCursor().position(); key(te, K.Key_Z, CT); key(te, K.Key_Y, CT)
check("a new edit after Ctrl+Z: nothing left to redo, no old place comes back", p == 10 and te.textCursor().position() == 10 and "Q" in te.toPlainText(), (p, te.textCursor().position()))
n, te = after_paste(); key(te, K.Key_Z, CT); before = te.textCursor().position(); n2, t2 = new("drugo"); key(te, K.Key_Y, CT); check("another note in between does not matter", (before, te.textCursor().position()) == (9, 12), te.textCursor().position())
n, te = after_paste(); key(te, K.Key_Home, CT); key(te, K.Key_Y, CT); check("Ctrl+Y with nothing to redo leaves the caret alone", te.textCursor().position() == 0, te.textCursor().position())
n, te = after_paste(); key(te, K.Key_Z, CT); te.setReadOnly(True); select(te, 2, 2); key(te, K.Key_Y, CT)
check("nor does it move in a locked note", te.textCursor().position() == 2 and "abc" not in te.toPlainText(), te.textCursor().position())
# The right-click menu does the same as the keys.
from PyQt6.QtWidgets import QMenu
from PyQt6.QtGui import QContextMenuEvent
def menu(te, name):
    got = []
    def run(self, *a):
        for x in self.actions():
            if x.objectName() == name and x.isEnabled(): x.trigger(); got.append(name)
    real, QMenu.exec = QMenu.exec, run
    try: te.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Keyboard, te.viewport().rect().center(), te.mapToGlobal(te.viewport().rect().center())))
    finally: QMenu.exec = real
    pump(); return bool(got)
n, te = after_paste(); ok = menu(te, "edit-undo"); undone = te.toPlainText(); ok = menu(te, "edit-redo") and ok
check("Undo and Redo in the right-click menu", ok and undone == "jedan\ndva tri\ncetiri\npet" and te.toPlainText() == "jedan\ndvaabc tri\ncetiri\npet" and te.textCursor().position() == 12, (ok, undone, te.textCursor().position()))

# Two toolbar actions in a row, no key or click in the text between (K-208): the
# state between them had no place noted, and Ctrl+Y left the caret in the next
# line; an old note at that number (an edit taken back earlier) sent it further.
BUTTONS = {"\u2611": lambda n: n._toggle_checklist(), "{ }": lambda n: n._toggle_code_block(),
           "bullets": lambda n: n._fmt_bullet(S.ListDisc), "numbers": lambda n: n._fmt_bullet(S.ListDecimal),
           "bullets off": lambda n: n._fmt_bullet(None)}
def caret(te): c = te.textCursor(); return c.blockNumber(), c.position() - c.block().position()
pairs = 0
for old in (False, True):
    for b1, f1 in BUTTONS.items():
        for b2, f2 in BUTTONS.items():
            n, te = new(); lines(n, te); te.document().clearUndoRedoStacks()
            if old:          # typed lower down and taken back: an old note at those numbers
                key(te, K.Key_End, CT)
                for _ in range(4): key(te, K.Key_Return); typ(te, "q")
                while te.document().isUndoAvailable(): key(te, K.Key_Z, CT)
            c = QTextCursor(te.document()); c.setPosition(9); r = te.cursorRect(c)
            QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(r.x() + 1, r.center().y())); pump()
            got = []
            for f in (f1, f2):
                steps = te.document().availableUndoSteps(); f(n); pump()
                got.append((te.document().availableUndoSteps() > steps, caret(te)))
            if not all(g[0] for g in got): continue
            pairs += 1
            key(te, K.Key_Z, CT); key(te, K.Key_Z, CT); key(te, K.Key_Y, CT); one = caret(te); key(te, K.Key_Y, CT)
            check(f"{b1} then {b2}{', an old edit taken back first' if old else ''}: Ctrl+Y each time where the button left the caret",
                  (one, caret(te)) == (got[0][1], got[1][1]), (got, one, caret(te)))
check("setup: button pairs that both changed something", pairs >= 20, pairs)
n, te = new(); lines(n, te); te.document().clearUndoRedoStacks(); select(te, 9, 9)
n._toggle_checklist(); pump(); n._fmt_bullet(S.ListDisc); pump()
key(te, K.Key_Z, CT); key(te, K.Key_Z, CT); key(te, K.Key_Y, CT); typ(te, "X")
check("…and the letter typed then lands in that line", "X" in te.document().findBlockByNumber(1).text(),
      [te.document().findBlockByNumber(i).text() for i in range(4)])

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
