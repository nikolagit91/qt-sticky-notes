"""Guard (K-157, review 2026-12 prolaz 3 češalj 9): a paste over a selection
takes the inline-code branch by the selection's FIRST character, as a key typed
over it does (K-151) — not by the character left of the selection's moving end.

"abc `code` def": " def" selected right to left (its moving end right after
"code") and pasted over — the pasted text became inline code, plain and HTML
alike; selected left to right it stayed plain (p3c9/probe_paste_over_sel_after_inline.log).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k157_")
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
def check(name, cond, info=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}" + (f"   {info}" if info and not cond else ""))
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QMimeData, QEvent, QPointF, QPoint
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QMouseEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(460, 300); n.show(); app.processEvents(); te.setFocus()

def settle():
    for _ in range(3):
        app.processEvents()

def build():
    te.clear(); settle(); te.setCurrentCharFormat(QTextCharFormat())
    QTest.keyClicks(te, "abc ")
    n._toggle_inline_code(); QTest.keyClicks(te, "code"); n._toggle_inline_code()
    QTest.keyClicks(te, " def"); settle()

def inline_runs():
    out, it = [], te.document().begin().begin()
    while not it.atEnd():
        f = it.fragment(); it += 1
        if te._is_inline_code(f.charFormat()):
            if out and out[-1][1] == f.position():
                out[-1] = (out[-1][0] + f.text(), f.position() + f.length())
            else:
                out.append((f.text(), f.position() + f.length()))
    return [t for t, _ in out]

def select(a, p):
    c = te.textCursor(); c.setPosition(a); c.setPosition(p, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)

def paste(kind):
    md = QMimeData(); md.setText("XY")
    if kind == "html":
        md.setHtml("<b>XY</b>")
    te.insertFromMimeData(md); settle()

build()
check("set-up: one chip \"code\"", inline_runs() == ["code"], inline_runs())
S, E = len("abc code"), len("abc code def")
for kind in ("plain", "html"):
    for name, (a, p) in (("left to right", (S, E)), ("right to left", (E, S))):
        build(); select(a, p); paste(kind)
        check(f"\" def\" selected {name}, {kind} paste: XY is not code",
              te.toPlainText() == "abc codeXY" and inline_runs() == ["code"],
              (te.toPlainText(), inline_runs()))
    # A selection INSIDE the chip stays code, whichever way it was made
    for name, (a, p) in (("left to right", (5, 7)), ("right to left", (7, 5))):
        build(); select(a, p); paste(kind)
        check(f"\"od\" in the chip selected {name}, {kind} paste: stays code",
              inline_runs() == ["cXYe"], (te.toPlainText(), inline_runs()))
# No selection: at the chip's end the paste goes on as code (Qt's typing rule, kept)
build(); c = te.textCursor(); c.setPosition(S); te.setTextCursor(c)
QTest.keyClick(te, Qt.Key.Key_Left); QTest.keyClick(te, Qt.Key.Key_Right); settle()
paste("plain")
check("caret at the chip's end, no selection: the paste goes on as code (unchanged)",
      inline_runs() == ["codeXY"], inline_runs())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
