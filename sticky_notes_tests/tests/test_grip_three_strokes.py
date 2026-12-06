"""Ikona za resize u donjem desnom kutu ima TRI vidljive crtice — 2026-12-04.

Korisnik (screenshot): vide se samo dvije. Uzrok: petlja je crtala crtice od
(w-margin, h-offset) do (w-offset, h-margin) s offset = margin + i*5, pa je prva
imala offset == margin → duljina 0 → Qt ne nacrta ništa. (Handoff iz srpnja je
to pogrešno pripisao zaobljenom uglu.) Sad: rub 5 px, pomaci 8 / 12.5 / 17
(razmak 4.5 px) — izabrano renderom varijanti
(~/Pictures/sticky-probe/grip/variants.py).

Mjeri se na renderu (grab) bilješke: snaga tinte po antidijagonali s = x + y,
broj odvojenih nizova iznad pola maksimuma = broj crtica. I sva tinta mora
ostati unutar aktivnog područja za resize (QSizeGrip), da ikona ne obećava
resize tamo gdje ga nema.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_grip3_")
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtCore import QPoint
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._clean_mode = False
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

n = app.create_new_note(content="")
n.resize(440, 300); n.show(); app.processEvents()

img = n.grab().toImage()
w, h = img.width(), img.height()
bg = img.pixelColor(w - 40, h - 30)          # plain fill, away from the grip
R = 24                                        # corner box examined

def ink(x, y):
    c = img.pixelColor(x, y)
    return abs(c.red() - bg.red()) + abs(c.green() - bg.green()) + abs(c.blue() - bg.blue())

strength, inked = {}, []
for y in range(h - R, h):
    for x in range(w - R, w):
        if img.pixelColor(x, y).alpha() < 255:
            continue                          # outside the rounded corner
        d = ink(x, y)
        s = x + y
        strength[s] = max(strength.get(s, 0), d)
        if d > 0:
            inked.append((x, y))

peak = max(strength.values()) if strength else 0
runs, prev = 0, False
for s in sorted(strength):
    on = strength[s] > peak * 0.5
    runs += on and not prev
    prev = on

check(f"tri odvojene crtice (izmjereno {runs})", runs == 3)

g = n._grip
tl = g.mapTo(n, QPoint(0, 0))
vis = g.visibleRegion().boundingRect()      # grip is clipped by the 17 px bottom bar
gx0, gy0 = tl.x() + vis.left(), tl.y() + vis.top()
gx1, gy1 = gx0 + vis.width(), gy0 + vis.height()
outside = [(x, y) for x, y in inked if not (gx0 - 1 <= x < gx1 and gy0 - 1 <= y < gy1)]
check(f"sva tinta ikone unutar aktivnog područja za resize (izvan: {len(outside)})",
      bool(inked) and not outside)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
