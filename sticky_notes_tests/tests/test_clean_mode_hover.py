"""Clean mode driven by real hover events through the note's event filter
(review 2026-12, pass 2, gap T31 and untested sites).

test_clean_mode calls the reveal/hide methods directly, so the filter that
turns pointer movement into those calls had no guard. Measured, each passing
the whole suite: the hover filter never installed (the header could never be
revealed), Leave ignored, a click on the HEADER treated like a click into the
text, any event to the note window (a resize) collapsing the chrome, the
deactivation hide ignored, and _maybe_hide collapsing the chrome under an
open menu of the note or under a dialog opened from it. The MouseMove branch
and the dialog's parent walk had no test at all.

Events are sent straight to the widgets (offscreen has no real pointer); the
debounce (80 ms) and reveal dwell (60 ms) run on real timers.
"""
import sys, os, time, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_cleanhover_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QApplication, QMenu, QDialog
from PyQt6.QtCore import Qt, QEvent, QPointF, QPoint
from PyQt6.QtGui import QMouseEvent

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

def settle(ms=0):
    t = time.time()
    while True:
        QApplication.processEvents()
        if time.time() - t >= ms / 1000: break
        time.sleep(0.01)

def move(obj, y):
    g = n.mapToGlobal(QPoint(50, y))
    QApplication.sendEvent(obj, QMouseEvent(
        QEvent.Type.MouseMove, QPointF(obj.mapFromGlobal(g)), QPointF(g),
        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

def click(obj):
    for et, btns in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                     (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
        QApplication.sendEvent(obj, QMouseEvent(
            et, QPointF(5, 5), QPointF(obj.mapToGlobal(QPoint(5, 5))),
            Qt.MouseButton.LeftButton, btns, Qt.KeyboardModifier.NoModifier))

def plain(obj, et):
    QApplication.sendEvent(obj, QEvent(et))

n = app.create_new_note(content="line one\nline two\nline three\nline four")
n.resize(300, 300); n.show(); settle(100)
n._toolbar_pref = True
app._clean_mode = True
n._set_clean_mode(True); settle(400)

def reveal():
    move(n, 3); settle(300)
    return n._chrome_revealed

check("setup: clean mode hid the chrome", not n._chrome_revealed and not n.header.isVisible())
check("hover widgets track the mouse (MouseMove without a button held)",
      all(w.hasMouseTracking() for w in n._hover_widgets()))

# ── MouseMove ────────────────────────────────────────────────────────────────
move(n, 30); settle(300)
check("move below the top edge: no reveal (aiming at the first line)", not n._chrome_revealed)
check("pointer in the top edge (3 px) reveals the chrome", reveal())
settle(300)
check("…header and the preferred toolbar on screen",
      n.header.isVisible() and n._toolbar_visible and n.toolbar.isVisible())
move(n, 60); settle(300)
check("move over the toolbar (header 38 + toolbar 32 = 70 px) keeps the chrome", n._chrome_revealed)
move(n.text_edit.viewport(), 150); settle(300)
check("move down into the body hides it", not n._chrome_revealed)
settle(300)
check("…and the header is off screen after the animation", not n.header.isVisible())

n._toolbar_pref = False
reveal(); settle(300)
check("toolbar not wanted: reveal shows the header only", n._chrome_revealed and not n._toolbar_visible)
move(n, 60); settle(300)
check("…then 60 px is below the chrome (38 px): hides", not n._chrome_revealed)
n._toolbar_pref = True

# ── Leave / Enter ────────────────────────────────────────────────────────────
reveal(); settle(300)
plain(n, QEvent.Type.Leave); settle(300)
check("Leave hides the chrome", not n._chrome_revealed)
reveal(); settle(300)
plain(n, QEvent.Type.Leave); plain(n.header, QEvent.Type.Enter); settle(300)
check("Leave followed by Enter on another part of the note keeps it", n._chrome_revealed)

# ── clicks and other events ─────────────────────────────────────────────────
click(n.header); settle(300)
check("click on the header keeps the chrome", n._chrome_revealed)
n.resize(n.width() + 4, n.height()); settle(300)
check("resizing the note keeps the chrome", n._chrome_revealed)
# a real click focuses the editor first (Qt does that in the window's own event
# handling, which a sent event bypasses) — and takes focus off the header
n.text_edit.setFocus(Qt.FocusReason.MouseFocusReason)
click(n.text_edit.viewport()); settle(300)
check("click into the text hides the chrome", not n._chrome_revealed)

# ── deactivation ────────────────────────────────────────────────────────────
reveal(); settle(300)
plain(n, QEvent.Type.WindowDeactivate); settle(300)
check("deactivating the note window hides the chrome", not n._chrome_revealed)
reveal(); settle(300)
plain(n.header, QEvent.Type.WindowDeactivate); settle(300)
check("a WindowDeactivate delivered to a child widget does not", n._chrome_revealed)

# ── _maybe_hide waits for the note's own menu / dialog ──────────────────────
menu = QMenu(n); menu.addAction("x")
menu.popup(n.mapToGlobal(QPoint(10, 10))); settle(50)
check("setup: the note's menu is the active popup", QApplication.activePopupWidget() is menu)
n._maybe_hide(); settle(50)
check("menu open: the chrome stays", n._chrome_revealed)
menu.close(); settle(300)
check("menu closed: the re-check hides it", not n._chrome_revealed)

reveal(); settle(300)
dlg = QDialog(n.text_edit)       # a dialog whose parent is INSIDE the note, 2+ levels down
dlg.show(); dlg.activateWindow(); settle(100)
if QApplication.activeWindow() is dlg:
    n._maybe_hide(); settle(50)
    check("a dialog opened from the note is active: the chrome stays", n._chrome_revealed)
    dlg.close(); settle(50)
    n.activateWindow(); settle(50)
else:
    check("setup: the dialog became the active window", False, QApplication.activeWindow())

other = app.create_new_note(content="another note"); settle(100)
other.activateWindow(); settle(100)
if QApplication.activeWindow() is other:
    n._maybe_hide(); settle(50)
    check("another note is active: the chrome hides", not n._chrome_revealed)
else:
    check("setup: the other note became the active window", False, QApplication.activeWindow())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
