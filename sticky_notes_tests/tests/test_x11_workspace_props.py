"""Pravi kod čitanja/premještanja radnog prostora u x11.py — 2026-12-05 (N1).

Testovi radnih prostora (test_raise_current_workspace, test_manager_pulls_here)
zamijene x11.get_desktop / current_desktop / move_to_desktop lažnima, pa pravi
_get_cardinal nije izvršavao nijedan test: npr. bez maske `& 0xFFFFFFFF` bilješka
„na svim radnim prostorima” (drugi monitor uz workspaces-only-on-primary) čita
se kao 2**64-1 ≠ ALL_DESKTOPS → tray Show All bi je preskočio, Manager premještao.

Ovdje se libX11 glumi na razini C poziva: svaka lažna funkcija je ctypes
CFUNCTYPE s ISTIM argtypes/restype koje x11._libx11() deklarira za pravu, pa
poziv prolazi kroz pretvorbu argumenata kao na pravom X-u (krivo deklariran tip
= ArgumentError → tiho None, upravo „§66” klasa). Lažni XGetWindowProperty se
ponaša kao Xlib (GetProp.c): nema svojstva → tip 0, data NULL; drugi tip →
n = 0 ali data alociran (1 bajt) pa ga treba osloboditi; format-32 podaci kao
C long — 0xFFFFFFFF stiže predznakom proširen (izmjereno na 64-bit, x11.py).
Bez DISPLAY-a i bez pravog X-a.
"""
import sys, os, ctypes
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

import sticky_notes.x11 as x11

REAL = x11._libx11()            # prava biblioteka: samo za deklarirane argtypes/restype
keep = []                       # CFUNCTYPE objekti i međuspremnici moraju živjeti

def fake(name, py):
    r = getattr(REAL, name)
    f = ctypes.CFUNCTYPE(r.restype, *(r.argtypes or []))(py)
    keep.append(f)
    return f

DPY, ROOT = 0xD15, 0x100
ATOMS = {b"_NET_WM_DESKTOP": 301, b"_NET_CURRENT_DESKTOP": 302}
XA_CARDINAL, XA_ATOM = 6, 4
BAD_WIN = 0xBAD                 # XGetWindowProperty vrati grešku (rc != 0)

props = {}                      # (prozor, atom) -> (tip, format, [vrijednosti])
calls, freed, allocated, sent = [], [], [], []

def intern(dpy, name, only_if_exists):
    return ATOMS.get(name, 399)

def get_prop(dpy, win, atom, off, length, delete, req_type,
             at, fmt, n, after, data):
    calls.append(dict(dpy=dpy, win=win, atom=atom, off=off, length=length,
                      delete=delete, req_type=req_type))
    data[0] = None
    if win == BAD_WIN:
        return 1
    p = props.get((win, atom))
    if p is None:                                   # nema svojstva
        at[0], fmt[0], n[0], after[0] = 0, 0, 0, 0
        return 0
    typ, f, vals = p
    at[0], fmt[0] = typ, f
    if typ != req_type:                             # drugi tip: n = 0, ali alocirano
        n[0], after[0] = 0, len(vals) * 4
        buf = (ctypes.c_char * 1)()
    else:
        k = min(len(vals), length)
        n[0], after[0] = k, (len(vals) - k) * 4
        buf = (ctypes.c_long * max(k, 1))(*vals[:k])
    keep.append(buf)
    allocated.append(ctypes.addressof(buf))
    data[0] = ctypes.addressof(buf)
    return 0

def xfree(ptr):
    freed.append(ptr)
    return 1

def send_event(dpy, win, propagate, mask, ev_ptr):
    ev = ctypes.cast(ev_ptr, ctypes.POINTER(x11._XEvent)).contents.xclient
    sent.append(dict(dest=win, propagate=propagate, mask=mask, type=ev.type,
                     send_event=ev.send_event, window=ev.window,
                     message_type=ev.message_type, format=ev.format,
                     data=list(ev.data)))
    return 1

flushed = []
class FakeLib:
    XInternAtom        = fake("XInternAtom", intern)
    XGetWindowProperty = fake("XGetWindowProperty", get_prop)
    XFree              = fake("XFree", xfree)
    XDefaultRootWindow = fake("XDefaultRootWindow", lambda dpy: ROOT)
    XSendEvent         = fake("XSendEvent", send_event)
    XFlush             = fake("XFlush", lambda dpy: flushed.append(dpy) or 1)

x11._lib, x11._display = FakeLib, DPY

def reset():
    calls.clear(); freed.clear(); allocated.clear(); sent.clear(); flushed.clear()

W = 0x4200001
D = ATOMS[b"_NET_WM_DESKTOP"]

# ── običan radni prostor ──────────────────────────────────────────────────────
reset(); props[(W, D)] = (XA_CARDINAL, 32, [2])
check("get_desktop: pročita indeks radnog prostora (2)", x11.get_desktop(W) == 2)
c = calls[0] if calls else {}
check("get_desktop: pita TAJ prozor za _NET_WM_DESKTOP, tip CARDINAL, od 0, bez brisanja",
      c.get("win") == W and c.get("atom") == D and c.get("req_type") == XA_CARDINAL
      and c.get("off") == 0 and c.get("length", 0) >= 1 and not c.get("delete")
      and c.get("dpy") == DPY)
check("get_desktop: podaci oslobođeni (XFree)", freed == allocated and len(freed) == 1)

reset(); props[(W, D)] = (XA_CARDINAL, 32, [0])
check("get_desktop: radni prostor 0 je 0 (ne None)", x11.get_desktop(W) == 0)

# ── „na svim radnim prostorima” — 0xFFFFFFFF stiže kao C long -1 ──────────────
reset(); props[(W, D)] = (XA_CARDINAL, 32, [-1])
got = x11.get_desktop(W)
check(f"na svim radnim prostorima → ALL_DESKTOPS (dobiveno {got!r})",
      got == x11.ALL_DESKTOPS == 0xFFFFFFFF)

# ── nepoznato → None ──────────────────────────────────────────────────────────
reset(); props.pop((W, D), None)
check("nema svojstva (skrivena = nemapirana) → None", x11.get_desktop(W) is None)
check("nema svojstva: ništa za osloboditi", freed == [])

reset(); props[(W, D)] = (XA_ATOM, 32, [5])
check("svojstvo drugog tipa → None", x11.get_desktop(W) is None)
check("svojstvo drugog tipa: alocirani bajt ipak oslobođen", freed == allocated and len(freed) == 1)

reset(); props[(W, D)] = (XA_CARDINAL, 8, [3])
check("format 8 umjesto 32 → None", x11.get_desktop(W) is None)
check("format 8: podaci oslobođeni", freed == allocated and len(freed) == 1)

reset(); props[(W, D)] = (XA_CARDINAL, 32, [])
check("prazno svojstvo (0 stavki) → None", x11.get_desktop(W) is None)

reset()
check("greška X poziva (rc != 0) → None", x11.get_desktop(BAD_WIN) is None)

reset()
check("prozor 0 → None, bez X poziva", x11.get_desktop(0) is None and calls == [])

# ── trenutni radni prostor: _NET_CURRENT_DESKTOP na rootu ─────────────────────
reset(); props[(ROOT, ATOMS[b"_NET_CURRENT_DESKTOP"])] = (XA_CARDINAL, 32, [1])
check("current_desktop: pročita 1", x11.current_desktop() == 1)
check("current_desktop: pita ROOT prozor za _NET_CURRENT_DESKTOP",
      bool(calls) and calls[0]["win"] == ROOT
      and calls[0]["atom"] == ATOMS[b"_NET_CURRENT_DESKTOP"])
reset(); props.pop((ROOT, ATOMS[b"_NET_CURRENT_DESKTOP"]))
check("current_desktop: bez svojstva → None", x11.current_desktop() is None)

# ── premještanje: EWMH _NET_WM_DESKTOP poruka korijenskom prozoru ─────────────
reset()
check("move_to_desktop: vrati True", x11.move_to_desktop(W, 3) is True)
e = sent[0] if sent else {}
check("move_to_desktop: šalje se ROOT-u, bez propagacije, maska SubstructureRedirect|Notify",
      e.get("dest") == ROOT and not e.get("propagate")
      and e.get("mask") == (1 << 19) | (1 << 20))
check("move_to_desktop: ClientMessage za TAJ prozor, _NET_WM_DESKTOP, format 32",
      e.get("type") == 33 and e.get("send_event") == 1 and e.get("window") == W
      and e.get("message_type") == D and e.get("format") == 32)
check("move_to_desktop: data = [radni prostor 3, izvor 1 (aplikacija), 0, 0, 0]",
      e.get("data") == [3, 1, 0, 0, 0])
check("move_to_desktop: zahtjev odmah poslan (XFlush)", flushed == [DPY])

reset()
check("move_to_desktop: prozor 0 → False, ništa poslano",
      x11.move_to_desktop(0, 1) is False and sent == [])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
