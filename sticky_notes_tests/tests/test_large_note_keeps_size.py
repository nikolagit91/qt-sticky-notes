"""A very large note keeps its size (review 2026-12 K-273, O-145).

GNOME maximizes a window by itself when it is SHOWN covering about 80 % of the
work area or more (org.gnome.mutter auto-maximize; measured in a real Mutter: 81 %
yes, 78 % no). So hiding such a note with its X and showing it again, or simply
logging in, left it maximized, and the first drag of its header gave it GNOME's
own 75 % size instead of moving it — and that was saved. A window that says it
can't be maximized is left alone, so a note says that while it is being shown,
and only until the window manager has taken it over: Alt+F10 must go on working.
A note hidden WHILE maximized came back maximized, its old size lost.
O-145: a copy of a maximized note was as large as the screen.

There is no window manager here: what is guarded is what the note tells one, and
when. The behaviour itself was measured with p5/gs/a4.py.
"""
import sys, os, ctypes, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_large_")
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from sticky_notes import x11
set_maximizable = getattr(x11, "set_maximizable", None)
check("x11 can say whether a window may be maximized", set_maximizable is not None)
if set_maximizable is None:
    set_maximizable = lambda w, a: False

# ── the property: _MOTIF_WM_HINTS = [flags, functions, decorations, mode, status] ──
check("off X11: False, no exception", set_maximizable(123, False) is False)
check("no window: False", set_maximizable(0, False) is False)

REAL, keep = x11._libx11(), []
def fake(name, py):
    r = getattr(REAL, name); f = ctypes.CFUNCTYPE(r.restype, *r.argtypes)(py); keep.append(f); return f
ATOM, store, answer = 77, {}, {"rc": 0, "fmt": 32}
def get_prop(d, win, atom, off, length, delete, typ, at, fmt, n, after, data):
    """As Xlib: `length` items from item `off` on; deleted once read to the end (T56)."""
    v = store.get(win); data[0] = None; at[0] = fmt[0] = n[0] = after[0] = 0
    if v is None or atom != ATOM: return 0
    part = v[off:off + length]; left = len(v) - off - len(part)
    buf = (ctypes.c_long * 5)(*part); keep.append(buf)
    at[0], fmt[0], n[0], after[0], data[0] = ATOM, answer["fmt"], len(part), left * 4, ctypes.addressof(buf)
    if delete and not left: deleted.append(win)
    return answer["rc"]
deleted = []
def change(d, win, prop, typ, fmt, mode, data, n):
    if (prop, typ, fmt, mode, n) == (ATOM, ATOM, 32, 0, 5):
        store[win] = list(ctypes.cast(data, ctypes.POINTER(ctypes.c_long))[0:5])
    return 1
class Lib:
    XInternAtom = fake("XInternAtom", lambda d, name, only: 0 if only else ATOM if name == b"_MOTIF_WM_HINTS" else 1)
    XGetWindowProperty = fake("XGetWindowProperty", get_prop)
    XChangeProperty = fake("XChangeProperty", change)
    XFree = fake("XFree", lambda p: 1)
    XFlush = fake("XFlush", lambda d: 1)
saved = x11._lib, x11._display
x11._lib, x11._display = Lib, 0xD15
RESIZE, MOVE, MINIMIZE, MAXIMIZE, CLOSE = 2, 4, 8, 16, 32
store[5] = [2, 0, 0, 7, 9]                       # frameless: only "decorations: none" is set
ok = set_maximizable(5, False); v = store[5]
check("not allowed: everything but maximize", ok and v[0] & 1 and v[1] == RESIZE | MOVE | MINIMIZE | CLOSE, v)
check("…the frame stays off, the rest as it was", v[0] & 2 and v[2:] == [0, 7, 9], v)
set_maximizable(5, True); v = store[5]
check("allowed again: all of them (1 = MWM_FUNC_ALL)", v == [3, 1, 0, 7, 9], v)
set_maximizable(6, False)
check("a window without the property: decorations not touched", store.get(6, [0] * 5)[0] == 1, store.get(6))
check("read without deleting it: the window manager would see it go", deleted == [], deleted)
# An answer that isn't these five numbers is not taken for them (T56).
for what, rc, fmt, old in (("a failed read", 1, 32, [2, 0, 0, 7, 9]), ("another format", 0, 8, [2, 0, 0, 7, 9]),
                           ("a shorter property", 0, 32, [2, 0, 0, 7])):
    answer.update(rc=rc, fmt=fmt); store[7] = list(old); set_maximizable(7, False)
    check(f"{what}: only our own field is written", store[7] == [1, RESIZE | MOVE | MINIMIZE | CLOSE, 0, 0, 0], store[7])
x11._lib, x11._display = saved

# ── when the note says it ────────────────────────────────────────────────────
from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import QEventLoop, QTimer
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()): e.hide(); e.deleteLater()
app.notes.clear()
def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()

said, desk = [], [None]                          # None: the WM hasn't taken the window yet
x11.set_maximizable = lambda w, allowed: said.append(allowed) or True
x11.get_desktop = lambda w: desk[0]
n = app.create_new_note(); n.setGeometry(100, 100, 440, 300)
timer = getattr(n, "_maximize_timer", None)
check("the note has a timer for it", timer is not None)
if timer is not None: timer.setInterval(20)
n.hide(); said.clear(); n.show()
check("shown: may not be maximized", said == [False], said)
pump(150)
check("…as long as the window manager hasn't taken it over", said == [False], said)
desk[0] = 0; pump(150)
check("…then it may, once", said == [False, True], said)
said.clear(); n._reassert_window_state(spontaneous=True); pump(80)
check("coming back to its workspace: nothing is said", said == [], said)
desk[0] = None; n.hide(); said.clear(); n.show(); n.hide(); desk[0] = 0; pump(100)
check("hidden before that: left until the next show", said == [False], said)
desk[0] = None; said.clear(); n.show(); pump(1500)
check("a window manager that never says so: not forbidden for good", said == [False, True], said)
said.clear(); n.hide(); n.show(); n.stop_timers(); desk[0] = 0; pump(100)
check("stop_timers stops this one too", said == [False], said)

# ── hidden while maximized ───────────────────────────────────────────────────
n.show(); pump(50); old = n.geometry()
n.showMaximized(); pump(50)
check("(setup) it is maximized", n.isMaximized() and n.geometry() != old, n.geometry().getRect())
n._hide_note(); pump(50)
check("hidden while maximized: saved with its own size", n.get_data()["geometry"] == list(old.getRect()), n.get_data()["geometry"])
n.set_hidden(False); pump(50)
check("…and shown again in it, not maximized", not n.isMaximized() and n.geometry() == old, n.geometry().getRect())

# ── O-145 ────────────────────────────────────────────────────────────────────
n.showMaximized(); pump(50)
n._copy_note(); c = list(app.notes.values())[-1]
check("a copy of a maximized note has its ordinary size",
      c is not n and (c.width(), c.height()) == (old.width(), old.height()), c.geometry().getRect())
n.showNormal(); pump(50); n.resize(500, 350); n._copy_note(); c = list(app.notes.values())[-1]
check("…of an ordinary one, the size it has", (c.width(), c.height()) == (500, 350), c.geometry().getRect())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
