"""Guard against the §66 class of bug: a wrong libX11 symbol name (XGetProperty
instead of XGetWindowProperty) made _libx11() raise AttributeError, which every
x11 function swallowed (except -> return False/-1). Detach then silently no-oped
on the REAL machine while looking fine in headless tests (where no DISPLAY makes
everything no-op anyway). This test loads libX11 and declares every signature —
if any symbol name is wrong, _libx11() raises here and the test FAILS.

Note: this does NOT need a display. _libx11() only loads the library + declares
signatures; it does not open a display. So it runs the same headless as on X11.
"""
import sys, os
# Off X11, like every other test. With the session's DISPLAY the helpers below
# talked to the REAL X server about a made-up window 123 → BadWindow, and Xlib's
# default error handler ended the process before the last five checks ran
# (review 2026-11 K-114; run_all.sh used to excuse it as an "environment" fail).
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

import sticky_notes.x11 as x11

# _libx11() must load libX11 and resolve/declare every symbol we use.
err = None
try:
    lib = x11._libx11()
except Exception as e:
    err = e
check(f"_libx11() loads without error (got: {err!r})", err is None)

# Every symbol we declared must actually be resolvable in libX11.
for sym in ("XOpenDisplay", "XInternAtom", "XChangeProperty", "XGetWMHints",
            "XAllocWMHints", "XSetWMHints", "XFree", "XFlush",
            "XDefaultRootWindow", "XSendEvent", "XGetWMProtocols", "XSetWMProtocols",
            "XGetWindowProperty"):
    ok = True
    try:
        getattr(x11._libx11(), sym)
    except Exception:
        ok = False
    check(f"libX11 exports {sym}", ok)

# The public helpers must never raise, even off-X11 (they no-op / return sentinels).
for call, label in [
    (lambda: x11.detach_window_group(123), "detach_window_group"),
    (lambda: x11.set_skip_taskbar(123),    "set_skip_taskbar"),
    (lambda: x11.set_above(123, True),     "set_above"),
    (lambda: x11.restack_below(123),       "restack_below"),
    (lambda: x11.activate(123),            "activate"),
    (lambda: x11.set_focusable(123, False), "set_focusable"),
    (lambda: x11.set_maximizable(123, False), "set_maximizable"),
    (lambda: x11.get_desktop(123),         "get_desktop"),
    (lambda: x11.current_desktop(),        "current_desktop"),
    (lambda: x11.move_to_desktop(123, 0),  "move_to_desktop"),
]:
    ok = True
    try:
        call()
    except Exception:
        ok = False
    check(f"{label}() never raises off-X11", ok)

# Off X11 the workspace helpers report "unknown", which callers treat as the
# old behaviour (raise / show everything) — not a made-up workspace.
check("get_desktop() off-X11 → None", x11.get_desktop(123) is None)
check("current_desktop() off-X11 → None", x11.current_desktop() is None)
check("move_to_desktop() off-X11 → False", x11.move_to_desktop(123, 0) is False)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
