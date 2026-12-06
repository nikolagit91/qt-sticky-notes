"""Manager ima zadnju riječ: Show All IZ MANAGERA dovlači sve bilješke na
radni prostor na kojem jesi, a Manager dolazi k tebi (2026-12-04, korisnik).

Show All iz traya / IPC i tray scroll ostaju „samo trenutni radni prostor”
(test_raise_current_workspace.py).

Izmjereno na pravom X-u (~/Pictures/sticky-probe/workspaces/spike4_pull.py):
  * aktivacija prozora s drugog radnog prostora PREBACI korisnika tamo;
  * _NET_WM_DESKTOP poruka „premjesti na trenutni” pa odmah aktivacija
    (Qt-ova veza) — korisnik OSTAJE; redoslijed dviju X veza ne smeta.
Zato: prvo premjesti, pa tek onda podigni. Nepoznato (nema X-a, skrivena =
nemapirana) = ništa se ne premješta, staro ponašanje. Radni prostori se ovdje
glume. Pravi ulazi: gumb Show All u Manageru, app.show_manager (tray stavka).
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
S  = app.create_new_note()   # na svim radnim prostorima (npr. drugi monitor)
U  = app.create_new_note()   # nepoznato
H  = app.create_new_note()   # skrivena (nemapirana → nema svojstva)
P1 = app.create_new_note()   # pinana, drugi radni prostor
pump()
H.set_hidden(True)
P1._pinned = True
app.show_manager(); pump()
M = app._manager
names = {id(n): k for k, n in dict(A=A, B=B, S=S, U=U, H=H, P1=P1, M=M).items()}

desk = {A: 0, B: 1, S: ALL, U: None, H: None, P1: 1, M: 0}
by_wid = lambda: {int(n.winId()): d for n, d in desk.items()}
current = [0]
x11.get_desktop     = lambda wid: by_wid().get(wid)
x11.current_desktop = lambda: current[0]

events = []                                    # redoslijed: ("move", ime, prostor) / ("front", ime)
def fake_move(wid, d):
    who = next((k for n, k in ((n, names[id(n)]) for n in desk) if int(n.winId()) == wid), "?")
    events.append(("move", who, d)); return True
x11.move_to_desktop = fake_move
app._bring_to_front = lambda n: events.append(("front", names.get(id(n), "?")))

def moved():   return {(e[1], e[2]) for e in events if e[0] == "move"}
def fronted(): return {e[1] for e in events if e[0] == "front"} - {"M"}

# ── Show All iz Managera: sve dolazi ovamo ───────────────────────────────────
events.clear()
M._btn_show_all.click(); pump()
check("Manager Show All: bilješke s drugog prostora premještene na trenutni",
      moved() == {("B", 0), ("P1", 0)})
check("Manager Show All: trenutni, „na svima”, nepoznati i skrivena se NE premještaju",
      not {e[1] for e in events if e[0] == "move"} & {"A", "S", "U", "H"})
check("Manager Show All: podiže SVE bilješke (i pinanu s drugog prostora)",
      fronted() == {"A", "B", "S", "U", "H", "P1"})
iB_move  = next((i for i, e in enumerate(events) if e[:2] == ("move", "B")), None)
iB_front = next((i for i, e in enumerate(events) if e == ("front", "B")), None)
check("Manager Show All: PRVO premjesti, pa podigni (inače GNOME prebaci tebe)",
      iB_move is not None and iB_front is not None and iB_move < iB_front)
check("Manager Show All: skrivena otkrivena", H._hidden is False)
check("Manager Show All: sesija spuštanja = sve nepinane",
      {names[id(n)] for n in app._tray_raised} == {"A", "B", "S", "U", "H"})

# ── trenutni nepoznat → ništa se ne premješta, sve se podiže (kao dosad) ─────
current[0] = None
H.set_hidden(True); pump()
events.clear()
M._btn_show_all.click(); pump()
check("Manager Show All, trenutni nepoznat: bez premještanja", moved() == set())
check("Manager Show All, trenutni nepoznat: podiže sve kao dosad",
      fronted() == {"A", "B", "S", "U", "H", "P1"})
current[0] = 0

# ── Show All iz traya i dalje NE premješta i NE podiže s drugog prostora ─────
events.clear()
app.show_all_notes(); pump()
check("tray Show All: bez premještanja", moved() == set())
check("tray Show All: bilješka s drugog prostora se ne podiže", "B" not in fronted())

# ── Manager dolazi k tebi ────────────────────────────────────────────────────
desk[M] = 1                                   # Manager otvoren na drugom radnom prostoru
events.clear()
app.show_manager(); pump()
check("Manager na drugom prostoru: premješten na trenutni", ("M", 0) in moved())
iM_move  = next((i for i, e in enumerate(events) if e[:2] == ("move", "M")), None)
iM_front = next((i for i, e in enumerate(events) if e == ("front", "M")), None)
check("Manager: PRVO premjesti, pa podigni",
      iM_move is not None and iM_front is not None and iM_move < iM_front)
desk[M] = 0
events.clear()
app.show_manager(); pump()
check("Manager već ovdje: bez premještanja", moved() == set())
check("Manager već ovdje: podignut", ("front", "M") in events)
desk[M] = None
events.clear()
app.show_manager(); pump()
check("Manager nepoznat: bez premještanja (kao dosad)", moved() == set())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
