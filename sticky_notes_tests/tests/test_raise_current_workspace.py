"""Tray scroll-up i Show All diraju samo bilješke s TRENUTNOG radnog prostora
(i one „na svim radnim prostorima”) — 2026-12-03.

Korisnik (GNOME): s bilješkama na dva radna prostora scroll na tray ikoni
„na tren pokaže drugi desktop i prebaci na prvi”, isto Show All. Uzrok: oba
puta aktiviraju SVAKU bilješku (_bring_to_front → activateWindow), a aktivacija
prozora s drugog radnog prostora prebaci korisnika tamo. Postojalo od srpnja
(🧭 „Show All te vrati na drugi radni prostor”).

Popravak: bilješka s drugog radnog prostora se preskače. Nepoznato (nema X-a,
skrivena = nemapirana → nema svojstva) = ponaša se kao dosad. Čitanje
_NET_WM_DESKTOP / _NET_CURRENT_DESKTOP izmjereno na pravom X-u
(~/Pictures/sticky-probe/workspaces/spike3.py). Ovdje se radni prostori glume.
Pravi ulazi: tray scroll handler; Show All iz traya = app.show_all_notes (isto
što zove stavka tray izbornika i IPC). Show All iz MANAGERA od 2026-12-04
dovlači sve bilješke k sebi — to čuva test_manager_pulls_here.py.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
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

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import QEventLoop, QTimer
from sticky_notes.app import StickyNotesApp
from sticky_notes import x11

def pump(ms=80):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

ALL = 0xFFFFFFFF
A  = app.create_new_note()   # trenutni radni prostor (0)
B  = app.create_new_note()   # drugi radni prostor (1)
S  = app.create_new_note()   # na svim radnim prostorima
U  = app.create_new_note()   # nepoznato (svojstvo nije pročitano)
H  = app.create_new_note()   # skrivena (nemapirana → nema svojstva)
P1 = app.create_new_note()   # pinana, drugi radni prostor
P0 = app.create_new_note()   # pinana, trenutni radni prostor
pump()
H.set_hidden(True)
P1._pinned = True; P0._pinned = True
names = {id(n): k for k, n in dict(A=A, B=B, S=S, U=U, H=H, P1=P1, P0=P0).items()}

desk = {A: 0, B: 1, S: ALL, U: None, H: None, P1: 1, P0: 0}
by_wid = {int(n.winId()): d for n, d in desk.items()}
current = [0]
x11.get_desktop     = lambda wid: by_wid.get(wid)
x11.current_desktop = lambda: current[0]

fronted = []
app._bring_to_front = lambda n: fronted.append(names[id(n)]) if id(n) in names else None  # Manager se ne broji

# ── tray scroll-up (pravi handler) ───────────────────────────────────────────
try:
    from gi.repository import Gdk
    UP = Gdk.ScrollDirection.UP
    def scroll_up():
        app._on_tray_scroll(None, 1, UP); pump()
except Exception:                    # bez gi: handler ionako ne radi ništa
    def scroll_up():
        app.raise_visible_notes(); pump()

fronted.clear(); scroll_up()
check("tray scroll: podiže trenutni, „na svima” i nepoznati",
      set(fronted) == {"A", "S", "U"})
check("tray scroll: bilješka s drugog radnog prostora NE (aktivacija bi te prebacila)",
      "B" not in fronted)
check("tray scroll: sesija spuštanja pamti samo podignute",
      {names[id(n)] for n in app._tray_raised} == {"A", "S", "U"})

current[0] = None                    # trenutni nepoznat (npr. nema X-a) → kao dosad
fronted.clear(); scroll_up()
check("tray scroll, trenutni nepoznat: kao dosad (sve vidljive nepinane)",
      set(fronted) == {"A", "B", "S", "U"})
current[0] = 0

# ── Show All iz traya ────────────────────────────────────────────────────────
fronted.clear()
app.show_all_notes(); pump()
check("Show All: skrivena bilješka otkrivena", H._hidden is False)
check("Show All: podiže trenutni, „na svima”, nepoznati, skrivenu i pinanu ovdje",
      set(fronted) == {"A", "S", "U", "H", "P0"})
check("Show All: bilješka s drugog radnog prostora NE", "B" not in fronted)
check("Show All: pinana s drugog radnog prostora NE", "P1" not in fronted)
check("Show All: preskočene ostaju prikazane (ne skrivaju se)",
      B._hidden is False and P1._hidden is False)
check("Show All: sesija spuštanja ne sadrži preskočene ni pinane",
      {names[id(n)] for n in app._tray_raised} == {"A", "S", "U", "H"})

current[0] = None
H.set_hidden(True); pump()
fronted.clear()
app.show_all_notes(); pump()
check("Show All, trenutni nepoznat: kao dosad (sve)",
      set(fronted) == {"A", "B", "S", "U", "H", "P1", "P0"})

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
