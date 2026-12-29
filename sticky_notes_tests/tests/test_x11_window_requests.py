"""What x11.py really asks of the X server for pin, own group and focus
(review 2026-12 T55). Its numbers come from the X headers and a wrong one makes
no error: the pin just doesn't hold, or the notes stick together again.

libX11 is played at C-call level (as in test_x11_workspace_props): each stand-in has
the argument types x11._libx11() declares for the real one. The expected numbers are
written out here on purpose, not taken from x11.py. No DISPLAY, no X server.
"""
import sys, os, ctypes
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}")
    if not cond: fails.append(name)

import sticky_notes.x11 as x11
REAL, keep = x11._libx11(), []
def fake(name, py):
    """`py` as a C function with the real one's types. ctypes can't return a pointer
    from Python code, so such a function gives its address and is then re-declared."""
    r = getattr(REAL, name); args = r.argtypes or []
    ptr = r.restype not in (None, ctypes.c_int, ctypes.c_ulong, ctypes.c_void_p)
    cb = ctypes.CFUNCTYPE(ctypes.c_void_p if ptr else r.restype, *args)(py)
    keep.append(cb)
    return ctypes.CFUNCTYPE(r.restype, *args)(ctypes.cast(cb, ctypes.c_void_p).value) if ptr else cb

DPY, ROOT, WIN = 0xD15, 0x100, 0x4200001
ATOMS = {n: 300 + i for i, n in enumerate((b"WM_CLIENT_LEADER", b"_NET_WM_STATE", b"_NET_WM_STATE_ABOVE",
         b"_NET_WM_STATE_SKIP_TASKBAR", b"_NET_WM_STATE_SKIP_PAGER", b"WM_TAKE_FOCUS", b"WM_DELETE_WINDOW",
         b"_NET_ACTIVE_WINDOW"))}
changed, sent, hints_set, protocols_set = [], [], [], []
hints = x11._XWMHints()                                 # what Qt has put on the window
protocols = (ctypes.c_ulong * 2)(ATOMS[b"WM_DELETE_WINDOW"], ATOMS[b"WM_TAKE_FOCUS"])
have_hints = [True]

def change(dpy, win, prop, typ, fmt, mode, data, n):
    changed.append((win, prop, typ, fmt, mode, list(ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))[0:n])))
    return 1
def send(dpy, win, propagate, mask, p):
    e = ctypes.cast(p, ctypes.POINTER(x11._XEvent)).contents.xclient
    sent.append((win, mask, e.type, e.window, e.message_type, e.format, list(e.data)))
    return 1
def set_hints(dpy, win, p):
    h = p.contents; hints_set.append((win, h.flags, h.input, h.window_group)); return 1
def get_protocols(dpy, win, arr, n):
    arr[0] = ctypes.cast(protocols, ctypes.POINTER(ctypes.c_ulong)); n[0] = 2; return 1
def set_protocols(dpy, win, arr, n):
    protocols_set.append((win, list(arr[0:n]))); return 1

class Lib:
    XInternAtom        = fake("XInternAtom", lambda d, name, only: ATOMS[name])
    XChangeProperty    = fake("XChangeProperty", change)
    XGetWMHints        = fake("XGetWMHints", lambda d, w: ctypes.addressof(hints) if have_hints[0] else None)
    XAllocWMHints      = fake("XAllocWMHints", lambda: ctypes.addressof(hints))
    XSetWMHints        = fake("XSetWMHints", set_hints)
    XGetWMProtocols    = fake("XGetWMProtocols", get_protocols)
    XSetWMProtocols    = fake("XSetWMProtocols", set_protocols)
    XDefaultRootWindow = fake("XDefaultRootWindow", lambda d: ROOT)
    XSendEvent         = fake("XSendEvent", send)
    XFree              = fake("XFree", lambda p: 1)
    XFlush             = fake("XFlush", lambda d: 1)
x11._lib, x11._display = Lib, DPY

def fresh(flags=0):
    for l in (changed, sent, hints_set, protocols_set): l.clear()
    hints.flags, hints.input, hints.window_group = flags, 0, 0x999      # Qt's shared leader

# Xutil.h: InputHint = 1, StateHint = 2, WindowGroupHint = 64. Xatom.h: XA_ATOM = 4,
# XA_WINDOW = 33. X.h: PropModeReplace = 0, ClientMessage = 33, SubstructureNotify = 1<<19, …Redirect = 1<<20.
# ── own window group ─────────────────────────────────────────────────────────
fresh(flags=1 | 2)
check("own group: done", x11.detach_window_group(WIN) is True)
check("…the note is its own leader: type WINDOW, replaced, not added to",
      changed == [(WIN, ATOMS[b"WM_CLIENT_LEADER"], 33, 32, 0, [WIN])], changed)
check("…and its own group, marked as valid, the other hints kept",
      hints_set == [(WIN, 1 | 2 | 64, 0, WIN)], hints_set)
have_hints[0] = False; fresh()
check("…also on a window without hints", x11.detach_window_group(WIN) and hints_set == [(WIN, 64, 0, WIN)], hints_set)
have_hints[0] = True

# ── hidden from the dock and Alt+Tab ─────────────────────────────────────────
fresh(); x11.set_skip_taskbar(WIN)
check("not in the dock: the state is replaced with these two atoms", changed == [
      (WIN, ATOMS[b"_NET_WM_STATE"], 4, 32, 0, [ATOMS[b"_NET_WM_STATE_SKIP_TASKBAR"], ATOMS[b"_NET_WM_STATE_SKIP_PAGER"]])], changed)

# ── pin: a request to the window manager (EWMH: 0 = remove, 1 = add) ─────────
for on, action in ((True, 1), (False, 0)):
    fresh(); x11.set_above(WIN, on)
    check(f"pin {'on' if on else 'off'}: action {action}, sent to the root window", sent == [
          (ROOT, 1 << 19 | 1 << 20, 33, WIN, ATOMS[b"_NET_WM_STATE"], 32, [action, ATOMS[b"_NET_WM_STATE_ABOVE"], 0, 1, 0])], sent)

# ── to the front (K-274): EWMH source 2 = a taskbar/pager, time 0 = "not known" ──
fresh()
check("activate: done", getattr(x11, "activate", lambda w: None)(WIN) is True)
check("…asked of the root window as a pager, without a time (an old one is refused)", sent == [
      (ROOT, 1 << 19 | 1 << 20, 33, WIN, ATOMS[b"_NET_ACTIVE_WINDOW"], 32, [2, 0, 0, 0, 0])], sent)
fresh(); check("…no window: nothing sent", getattr(x11, "activate", lambda w: None)(0) is False and sent == [], sent)

# ── focus (a note dropped by the tray raise) ─────────────────────────────────
fresh(flags=2 | 64); hints.input = 1
check("no focus: done", x11.set_focusable(WIN, False) is True)
check("…input off and marked as valid, the group kept", hints_set == [(WIN, 1 | 2 | 64, 0, 0x999)], hints_set)
check("…and not offered through WM_TAKE_FOCUS either", protocols_set == [(WIN, [ATOMS[b"WM_DELETE_WINDOW"]])], protocols_set)
fresh(flags=2 | 64); x11.set_focusable(WIN, True)
check("focus again: input on", hints_set == [(WIN, 1 | 2 | 64, 1, 0x999)], hints_set)
check("…WM_TAKE_FOCUS there once", protocols_set == [(WIN, [ATOMS[b"WM_DELETE_WINDOW"], ATOMS[b"WM_TAKE_FOCUS"]])], protocols_set)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
