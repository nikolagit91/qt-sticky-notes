"""Native X11 helpers via ctypes + the system libX11 — no extra dependencies.

Why this exists: Qt puts every top-level window of the application into one
shared X11 window group (they all carry the same WM_CLIENT_LEADER and WM_HINTS
group leader). GNOME/Mutter treats that group as a single stacking unit, so the
moment one note gets "always on top" (_NET_WM_STATE_ABOVE), Mutter lifts the
*whole group* above other applications — every other note then behaves as if it
were pinned too.

`detach_window_group()` gives a window its own group (itself as leader), so
Mutter stops stacking the notes together. Everything here is best-effort: on a
pure-Wayland session, with libX11 missing, or on any error, the functions simply
return False and the caller carries on (the app still works, just without the
fix). This keeps the rest of the codebase free of X11 knowledge.
"""

import ctypes
import ctypes.util

# Predefined X atom for the WINDOW property type (X11/Xatom.h: XA_WINDOW = 33).
_XA_WINDOW = 33
# XUtil.h: WindowGroupHint = (1L << 6). Marks WM_HINTS.window_group as valid.
_WINDOW_GROUP_HINT = 1 << 6
_PROP_MODE_REPLACE = 0
# XUtil.h: InputHint = (1L << 0). Marks WM_HINTS.input as valid.
_INPUT_HINT = 1 << 0
# EWMH _NET_WM_STATE client-message action (root-window message to a mapped win).
_NET_WM_STATE_REMOVE = 0
_NET_WM_STATE_ADD = 1
_CLIENT_MESSAGE = 33                       # Xlib event type
_SUBSTRUCTURE_NOTIFY = 1 << 19
_SUBSTRUCTURE_REDIRECT = 1 << 20


class _XClientMessageEvent(ctypes.Structure):
    """Mirror of Xlib's XClientMessageEvent (data as the long[5] union member)."""
    _fields_ = [
        ("type",         ctypes.c_int),
        ("serial",       ctypes.c_ulong),
        ("send_event",   ctypes.c_int),
        ("display",      ctypes.c_void_p),
        ("window",       ctypes.c_ulong),
        ("message_type", ctypes.c_ulong),
        ("format",       ctypes.c_int),
        ("data",         ctypes.c_long * 5),
    ]


class _XEvent(ctypes.Union):
    """Padded to the full XEvent size so XSendEvent reads a valid event."""
    _fields_ = [
        ("type",    ctypes.c_int),
        ("xclient", _XClientMessageEvent),
        ("pad",     ctypes.c_long * 24),
    ]


class _XWMHints(ctypes.Structure):
    """Mirror of Xlib's XWMHints struct (field order/types must match exactly)."""
    _fields_ = [
        ("flags",         ctypes.c_long),
        ("input",         ctypes.c_int),
        ("initial_state", ctypes.c_int),
        ("icon_pixmap",   ctypes.c_ulong),
        ("icon_window",   ctypes.c_ulong),
        ("icon_x",        ctypes.c_int),
        ("icon_y",        ctypes.c_int),
        ("icon_mask",     ctypes.c_ulong),
        ("window_group",  ctypes.c_ulong),
    ]


_lib = None       # cached CDLL handle for libX11
_display = None   # cached Display* (opened once, reused)


def _libx11():
    """Load libX11 once and declare the signatures we use."""
    global _lib
    if _lib is None:
        name = ctypes.util.find_library("X11")
        if not name:
            raise OSError("libX11 not found")
        lib = ctypes.CDLL(name)
        lib.XOpenDisplay.restype  = ctypes.c_void_p
        lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        lib.XInternAtom.restype   = ctypes.c_ulong
        lib.XInternAtom.argtypes  = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        lib.XChangeProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int,
        ]
        lib.XGetWMHints.restype   = ctypes.POINTER(_XWMHints)
        lib.XGetWMHints.argtypes  = [ctypes.c_void_p, ctypes.c_ulong]
        lib.XAllocWMHints.restype = ctypes.POINTER(_XWMHints)
        lib.XSetWMHints.argtypes  = [ctypes.c_void_p, ctypes.c_ulong,
                                     ctypes.POINTER(_XWMHints)]
        lib.XFree.argtypes        = [ctypes.c_void_p]
        lib.XFlush.argtypes       = [ctypes.c_void_p]
        lib.XDefaultRootWindow.restype  = ctypes.c_ulong
        lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        lib.XSendEvent.restype    = ctypes.c_int
        lib.XSendEvent.argtypes   = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                                     ctypes.c_long, ctypes.c_void_p]
        lib.XGetWMProtocols.restype  = ctypes.c_int
        lib.XGetWMProtocols.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                        ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
                                        ctypes.POINTER(ctypes.c_int)]
        lib.XSetWMProtocols.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                        ctypes.POINTER(ctypes.c_ulong), ctypes.c_int]
        lib.XGetWindowProperty.restype  = ctypes.c_int
        lib.XGetWindowProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long,
            ctypes.c_long, ctypes.c_int, ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_void_p)]
        _lib = lib
    return _lib


def _disp():
    """Open the X display once (uses $DISPLAY) and reuse it."""
    global _display
    if _display is None:
        dpy = _libx11().XOpenDisplay(None)
        if not dpy:
            raise OSError("cannot open X display")
        _display = dpy
    return _display


def detach_window_group(win_id: int) -> bool:
    """Give `win_id` its own X11 window group so Mutter stops stacking it with the
    app's other notes. Sets BOTH WM_CLIENT_LEADER and WM_HINTS.window_group to the
    window itself (the version the user confirmed working on the Tool windows).
    Best-effort: no-op on Wayland / without libX11 / on error.

    NOTE: setting the leader to SELF is not the same as deleting it. Deleting
    WM_CLIENT_LEADER let Mutter fall back to grouping the windows by application
    (they kept stacking together); setting it to self makes each note its own
    leader = its own group. So we set, we don't delete.
    """
    if not win_id:
        return False
    try:
        lib = _libx11()
        dpy = _disp()
        win = ctypes.c_ulong(win_id)

        # WM_CLIENT_LEADER = self  (format 32 => array of C long, even on 64-bit)
        leader_atom = lib.XInternAtom(dpy, b"WM_CLIENT_LEADER", False)
        value = ctypes.c_ulong(win_id)
        lib.XChangeProperty(dpy, win, leader_atom, _XA_WINDOW, 32,
                            _PROP_MODE_REPLACE, ctypes.byref(value), 1)

        # WM_HINTS.window_group = self
        hints_ptr = lib.XGetWMHints(dpy, win)
        if not hints_ptr:
            hints_ptr = lib.XAllocWMHints()
        if hints_ptr:
            hints = hints_ptr.contents
            hints.flags |= _WINDOW_GROUP_HINT
            hints.window_group = win_id
            lib.XSetWMHints(dpy, win, hints_ptr)
            lib.XFree(hints_ptr)

        lib.XFlush(dpy)
        return True
    except Exception:
        return False


def set_skip_taskbar(win_id: int) -> bool:
    """Write _NET_WM_STATE = [SKIP_TASKBAR, SKIP_PAGER] on the window. Notes are
    normal Qt.Window top-levels (so Mutter stops grouping the app's utility windows
    together — the pin-leak); this restores the taskbar / dash / Alt-Tab hiding that
    Qt.Tool used to give for free. Honoured when written BEFORE the window is mapped
    (Mutter reads _NET_WM_STATE at map); post-map calls are best-effort.

    ⚠️ This writes the property with PropModeReplace, i.e. it overwrites the
    ENTIRE _NET_WM_STATE array with [SKIP_TASKBAR, SKIP_PAGER]. Any other state
    already on the window — notably _NET_WM_STATE_ABOVE, which is how pin is
    implemented (set_above) — is dropped. Callers must re-apply the pin after
    calling this. Best-effort; no-op off X11."""
    if not win_id:
        return False
    try:
        lib = _libx11()
        dpy = _disp()
        state = lib.XInternAtom(dpy, b"_NET_WM_STATE", False)
        atoms = [lib.XInternAtom(dpy, b"_NET_WM_STATE_SKIP_TASKBAR", False),
                 lib.XInternAtom(dpy, b"_NET_WM_STATE_SKIP_PAGER", False)]
        arr = (ctypes.c_ulong * len(atoms))(*atoms)
        _XA_ATOM = 4
        lib.XChangeProperty(dpy, ctypes.c_ulong(win_id), state, _XA_ATOM, 32,
                            _PROP_MODE_REPLACE, ctypes.cast(arr, ctypes.c_void_p),
                            len(atoms))
        lib.XFlush(dpy)
        return True
    except Exception:
        return False


def set_maximizable(win_id: int, allowed: bool) -> bool:
    """Tell the WM whether the window may be maximized (_MOTIF_WM_HINTS, the
    `functions` field; the others, like "no frame", stay as Qt set them). For a
    note that is just being shown: Mutter maximizes a window that covers about 80 %
    of the work area when it maps it, unless the window can't be maximized
    (measured, review K-273). Best-effort; no-op off X11 / on error."""
    if not win_id:
        return False
    try:
        lib = _libx11()
        dpy = _disp()
        win = ctypes.c_ulong(win_id)
        atom = lib.XInternAtom(dpy, b"_MOTIF_WM_HINTS", False)
        at, fmt = ctypes.c_ulong(), ctypes.c_int()
        n, after, data = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        hints = (ctypes.c_ulong * 5)()       # flags, functions, decorations, input mode, status
        rc = lib.XGetWindowProperty(dpy, win, atom, 0, 5, False, atom,
                                    ctypes.byref(at), ctypes.byref(fmt), ctypes.byref(n),
                                    ctypes.byref(after), ctypes.byref(data))
        if data.value:
            if rc == 0 and fmt.value == 32 and n.value == 5:
                hints[:] = ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))[0:5]
            lib.XFree(data)
        hints[0] |= 1                        # MWM_HINTS_FUNCTIONS: the field counts
        # MWM_FUNC_ALL, or RESIZE | MOVE | MINIMIZE | CLOSE
        hints[1] = 1 if allowed else 2 | 4 | 8 | 32
        lib.XChangeProperty(dpy, win, atom, atom, 32, _PROP_MODE_REPLACE,
                            ctypes.byref(hints), 5)
        lib.XFlush(dpy)
        return True
    except Exception:
        return False


ALL_DESKTOPS = 0xFFFFFFFF      # _NET_WM_DESKTOP of a window shown on every workspace


def _get_cardinal(win_id: int, name: bytes):
    """First CARDINAL of property `name` on `win_id`, or None if absent/off X11.
    Format-32 data comes back as C longs, so the value is masked to 32 bits:
    measured on 64-bit, 0xFFFFFFFF ("all workspaces") reads as 2**64-1."""
    try:
        lib = _libx11()
        dpy = _disp()
        atom = lib.XInternAtom(dpy, name, False)
        at, fmt = ctypes.c_ulong(), ctypes.c_int()
        n, after, data = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        _XA_CARDINAL = 6
        rc = lib.XGetWindowProperty(dpy, ctypes.c_ulong(win_id), atom, 0, 1, False,
                                    _XA_CARDINAL, ctypes.byref(at), ctypes.byref(fmt),
                                    ctypes.byref(n), ctypes.byref(after),
                                    ctypes.byref(data))
        try:
            if rc != 0 or not data.value or fmt.value != 32 or n.value < 1:
                return None
            return ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))[0] & 0xFFFFFFFF
        finally:
            if data.value:
                lib.XFree(data)
    except Exception:
        return None


def get_desktop(win_id: int):
    """Workspace index of a window (_NET_WM_DESKTOP), ALL_DESKTOPS if it is on
    every workspace, None if unknown — measured on Mutter: an unmapped (hidden)
    window has no such property."""
    if not win_id:
        return None
    return _get_cardinal(win_id, b"_NET_WM_DESKTOP")


def current_desktop():
    """Index of the active workspace (_NET_CURRENT_DESKTOP on the root), or None."""
    try:
        root = _libx11().XDefaultRootWindow(_disp())
    except Exception:
        return None
    return _get_cardinal(root, b"_NET_CURRENT_DESKTOP")


def move_to_desktop(win_id: int, desktop: int) -> bool:
    """Ask the WM to move a window to workspace `desktop` (EWMH _NET_WM_DESKTOP
    client message). Measured on Mutter via XWayland (2026-12-04, spike4_pull):
    the user's view does NOT follow, and activating the window right after the
    move (over Qt's own connection) no longer switches workspaces.
    Best-effort; no-op off X11 / on error."""
    if not win_id:
        return False
    try:
        lib = _libx11()
        dpy = _disp()
        ev = _XEvent()
        ev.xclient.type = _CLIENT_MESSAGE
        ev.xclient.send_event = 1
        ev.xclient.display = dpy
        ev.xclient.window = win_id
        ev.xclient.message_type = lib.XInternAtom(dpy, b"_NET_WM_DESKTOP", False)
        ev.xclient.format = 32
        ev.xclient.data[0] = desktop
        ev.xclient.data[1] = 1          # source indication: normal application
        mask = _SUBSTRUCTURE_REDIRECT | _SUBSTRUCTURE_NOTIFY
        lib.XSendEvent(dpy, lib.XDefaultRootWindow(dpy), False, mask, ctypes.byref(ev))
        lib.XFlush(dpy)
        return True
    except Exception:
        return False


def set_above(win_id: int, enable: bool) -> bool:
    """Add/remove _NET_WM_STATE_ABOVE (always-on-top) on a MAPPED window via the
    EWMH client-message to the root window — the spec-correct way to change a
    live window's state. Used for PIN: unlike Qt's WindowStaysOnTopHint (which
    recreates the native window → flicker + drops skip-taskbar → dock dot), this
    leaves the window untouched, so a pinned note stays hidden from the dock.
    Best-effort; no-op off X11 / on error."""
    if not win_id:
        return False
    try:
        lib = _libx11()
        dpy = _disp()
        state = lib.XInternAtom(dpy, b"_NET_WM_STATE", False)
        above = lib.XInternAtom(dpy, b"_NET_WM_STATE_ABOVE", False)
        root  = lib.XDefaultRootWindow(dpy)
        ev = _XEvent()
        ev.xclient.type = _CLIENT_MESSAGE
        ev.xclient.send_event = 1
        ev.xclient.display = dpy
        ev.xclient.window = win_id
        ev.xclient.message_type = state
        ev.xclient.format = 32
        ev.xclient.data[0] = _NET_WM_STATE_ADD if enable else _NET_WM_STATE_REMOVE
        ev.xclient.data[1] = above
        ev.xclient.data[2] = 0
        ev.xclient.data[3] = 1          # source indication: normal application
        ev.xclient.data[4] = 0
        mask = _SUBSTRUCTURE_REDIRECT | _SUBSTRUCTURE_NOTIFY
        lib.XSendEvent(dpy, root, False, mask, ctypes.byref(ev))
        lib.XFlush(dpy)
        return True
    except Exception:
        return False



def restack_below(win_id: int) -> bool:
    """Send a MAPPED window to the bottom of its stacking layer — behind every
    other application window, just above the desktop — via the EWMH
    _NET_RESTACK_WINDOW client message with pager source indication.

    Why not QWidget.lower(): measured on the user's GNOME (2026-10-13), Mutter
    honours a plain client restack (XConfigureWindow stack_mode=Below) only while
    our app is the active one; once the user has moved to another app it is
    ignored. The pager-sourced EWMH request is honoured in both cases.
    Best-effort; no-op off X11 / on error (caller falls back to lower())."""
    if not win_id:
        return False
    try:
        lib = _libx11()
        dpy = _disp()
        ev = _XEvent()
        ev.xclient.type = _CLIENT_MESSAGE
        ev.xclient.send_event = 1
        ev.xclient.display = dpy
        ev.xclient.window = win_id
        ev.xclient.message_type = lib.XInternAtom(dpy, b"_NET_RESTACK_WINDOW", False)
        ev.xclient.format = 32
        ev.xclient.data[0] = 2          # source indication: pager
        ev.xclient.data[1] = 0          # no sibling → bottom of the layer
        ev.xclient.data[2] = 1          # detail: Below
        ev.xclient.data[3] = 0
        ev.xclient.data[4] = 0
        root = lib.XDefaultRootWindow(dpy)
        mask = _SUBSTRUCTURE_REDIRECT | _SUBSTRUCTURE_NOTIFY
        lib.XSendEvent(dpy, root, False, mask, ctypes.byref(ev))
        lib.XFlush(dpy)
        return True
    except Exception:
        return False


def activate(win_id: int) -> bool:
    """Ask the WM to raise and focus a MAPPED window, as a taskbar does (EWMH
    _NET_ACTIVE_WINDOW, pager source indication, no time).

    Why not just QWidget.activateWindow(): it sends the time of the last X event
    Qt got. While the user works in a Wayland app we get none, so that time is
    older than the user's last action and Mutter refuses — the window is only
    marked "demands attention" (review 2026-12 K-274). Without a time Mutter takes
    the present one. Best-effort; no-op off X11 / on error."""
    if not win_id:
        return False
    try:
        lib = _libx11()
        dpy = _disp()
        ev = _XEvent()
        ev.xclient.type = _CLIENT_MESSAGE
        ev.xclient.send_event = 1
        ev.xclient.display = dpy
        ev.xclient.window = win_id
        ev.xclient.message_type = lib.XInternAtom(dpy, b"_NET_ACTIVE_WINDOW", False)
        ev.xclient.format = 32
        ev.xclient.data[0] = 2          # source indication: pager
        ev.xclient.data[1] = 0          # time: not known
        mask = _SUBSTRUCTURE_REDIRECT | _SUBSTRUCTURE_NOTIFY
        lib.XSendEvent(dpy, lib.XDefaultRootWindow(dpy), False, mask, ctypes.byref(ev))
        lib.XFlush(dpy)
        return True
    except Exception:
        return False


def set_focusable(win_id: int, focusable: bool) -> bool:
    """Make a MAPPED window (un)focusable for the window manager: WM_HINTS.input
    AND the WM_TAKE_FOCUS entry of WM_PROTOCOLS. Used for a note dropped to the
    bottom of the stack.

    Why both (measured on the user's GNOME, 2026-10-14): minimizing the front
    app makes Mutter hand focus to the most-recently-used window — a dropped
    note — and raise it, undoing the drop. With only input=False Mutter stopped
    focusing the note but still raised it (WM_TAKE_FOCUS keeps it a focus
    candidate); with WM_TAKE_FOCUS removed too it skipped the note entirely.
    Restoring both before activating lets the user type in it again.
    Changed in place — NOT via Qt's WindowDoesNotAcceptFocus flag, which would
    recreate the native window. Best-effort; no-op off X11 / on error."""
    if not win_id:
        return False
    try:
        lib = _libx11()
        dpy = _disp()
        hints = lib.XGetWMHints(dpy, win_id)
        if not hints:
            hints = lib.XAllocWMHints()
            if not hints:
                return False
        hints.contents.flags |= _INPUT_HINT
        hints.contents.input = 1 if focusable else 0
        lib.XSetWMHints(dpy, win_id, hints)
        lib.XFree(hints)

        take_focus = lib.XInternAtom(dpy, b"WM_TAKE_FOCUS", False)
        arr = ctypes.POINTER(ctypes.c_ulong)()
        n = ctypes.c_int(0)
        atoms = []
        if lib.XGetWMProtocols(dpy, win_id, ctypes.byref(arr), ctypes.byref(n)):
            atoms = [arr[i] for i in range(n.value)]
            lib.XFree(arr)
        atoms = [a for a in atoms if a != take_focus]
        if focusable:
            atoms.append(take_focus)
        buf = (ctypes.c_ulong * len(atoms))(*atoms)
        lib.XSetWMProtocols(dpy, win_id, buf, len(atoms))
        lib.XFlush(dpy)
        return True
    except Exception:
        return False
