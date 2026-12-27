"""Guard (review 2026-12 O-99): a note shows its tooltips when it is not the active one.

Bringing the notes up with the tray scroll makes only the last one active. Qt
shows no tooltip in an inactive window, so the address a link really leads to
could not be seen before a click in the note — and that click opens the link.
"""
import sys, os, time, tempfile, atexit, shutil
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


from PyQt6.QtCore import QMimeData, QPoint
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QToolTip
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
U = "https://example.org/Hoax"

def until(cond, limit=5.0):
    end = time.monotonic() + limit
    while not cond() and time.monotonic() < end: QTest.qWait(10)
    return cond()
def note(x):
    n = app.create_new_note(); n.move(x, 100); n.resize(400, 260); n.show()
    m = QMimeData(); m.setText("x"); m.setHtml(f'<p>a <a href="{U}">hoax</a> b</p>')
    n.text_edit.insertFromMimeData(m)
    return n

a, b = note(50), note(500)
b.activateWindow()
check("setup: the other note is the active one", until(lambda: b.isActiveWindow() and not a.isActiveWindow()))

def hover(w, p):
    """The mouse comes to rest at p; the tooltip that follows, or ''."""
    QToolTip.hideText(); until(lambda: not QToolTip.isVisible())
    QTest.mouseMove(w, p + QPoint(3, 0)); QTest.mouseMove(w, p)
    until(QToolTip.isVisible, 2.5)
    return QToolTip.text() if QToolTip.isVisible() else ""
def link(n):
    te = n.text_edit; c = te.textCursor(); c.setPosition(te.toPlainText().index("hoax") + 2)
    return te.viewport(), te.cursorRect(c).center()

check("a link in the active note shows its address", hover(*link(b)) == U, QToolTip.text())
check("a link in another note does too", hover(*link(a)) == U, QToolTip.text())
check("…and that note's buttons say what they are",
      hover(a.btn_pin, a.btn_pin.rect().center()) == a.btn_pin.toolTip() != "", QToolTip.text())
check("the active note is still the active one", b.isActiveWindow() and not a.isActiveWindow())

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
