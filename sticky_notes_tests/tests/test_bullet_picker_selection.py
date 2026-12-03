"""Guard (review 2026-11 K-41, GNOME 2026-11-24): the bullet button and its
picker judge the SAME lines — the whole selection.

Measured: three rules looked at three different lines. The button's enabled
state at the FIRST selected line (K-37), the picker's "Remove list" at the
CARET's line (the selection's end), and removing itself at the whole
selection. Ctrl+A over a bullet item + a code block: with a plain line on
top everything was greyed out; with the item on top the button was live but
its picker offered no "Remove list" (the caret sat in the code) and every
style was refused (K-37) — a live button that could do nothing.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_bps_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication, QDialog, QPushButton
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

# The picker is a modal popup: record what it offers instead of showing it.
offered = []
def fake_exec(dlg):
    offered[:] = [b.text() for b in dlg.findChildren(QPushButton)]
    return QDialog.DialogCode.Rejected
QDialog.exec = fake_exec

app = StickyNotesApp(sys.argv[:1])
app._code_blocks = True
K = Qt.Key
REMOVE = "✕  Remove list"


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def build(n, te, plain_on_top, code=True):
    if plain_on_top:
        QTest.keyClicks(te, "naslov"); QTest.keyClick(te, K.Key_Return)
    QTest.keyClicks(te, "stavka"); n._fmt_bullet(QTextListFormat.Style.ListDisc)
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
    QTest.keyClick(te, K.Key_Return); QTest.keyClick(te, K.Key_Return)    # out of the list
    QTest.keyClicks(te, "kod")
    if code:
        n._toggle_code_block()
    QApplication.processEvents()


def ctrl_a(n, te):
    QTest.keyClick(te, K.Key_A, Qt.KeyboardModifier.ControlModifier); QApplication.processEvents()


def picker(n):
    offered.clear(); n._open_bullet_picker(); return list(offered)


def any_list(te):
    b = te.document().begin()
    while b.isValid():
        if b.textList() is not None:
            return True
        b = b.next()
    return False


for top in (True, False):
    where = "a plain line on top" if top else "the item on top"
    n, te = fresh(); build(n, te, top); ctrl_a(n, te)
    check(f"Ctrl+A over a bullet item + code ({where}): the bullet button is live",
          n.btn_bullet.isEnabled())
    got = picker(n)
    check(f"…its picker offers Remove list", REMOVE in got, got)
    check(f"…and no list style (it would turn the code into a list, K-37)",
          got == [REMOVE], got)
    n._fmt_bullet(None); QApplication.processEvents()
    check(f"…Remove list takes the bullet off and leaves the code", not any_list(te)
          and te._is_code_block(te.document().lastBlock()), te.toPlainText())

# no code: a selection over a bullet item and plain text, caret on the plain line
n, te = fresh(); build(n, te, True, code=False); ctrl_a(n, te)
got = picker(n)
check("bullet item + plain lines selected: styles AND Remove list",
      REMOVE in got and len(got) > 1, got)
# controls
n, te = fresh(); build(n, te, False)
c = QTextCursor(te.document().begin()); c.setPosition(2); te.setTextCursor(c)
got = picker(n)
check("caret in the item: styles and Remove list", REMOVE in got and len(got) > 1, got)
n, te = fresh(); QTest.keyClicks(te, "obican red")
got = picker(n)
check("plain line: styles only", REMOVE not in got and len(got) > 1, got)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
