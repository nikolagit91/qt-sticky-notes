"""Spašavanje bilješke izvan svih ekrana PRI POKRETANJU (2026-12-03).

Položaj se sprema kao apsolutna koordinata na cijelom radnom stolu. Bilješka
spremljena na monitoru koji pri sljedećem pokretanju nije spojen (laptop bez
vanjskog monitora) učitala bi se izvan vidljivog. _ensure_on_screen to već
rješava pri podizanju (tray, Show All, podsjetnik), ali učitavanje ga nije
zvalo. Pravilo ostaje isto: djelomično vidljiva bilješka se NE dira; potpuno
nevidljiva se stegne na glavni ekran. Pravi ulaz: notes.json prije pokretanja.
"""
import sys, os, json, tempfile, atexit, shutil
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def rec(i, geo, **kw):
    return {"id": i, "content": f"<p>{i}</p>", "content_type": "html",
            "geometry": geo} | kw

notes = [
    rec("gone",    [6000, 3000, 300, 200]),               # na iskopčanom monitoru desno
    rec("left",    [-5000, 100, 300, 200]),               # na iskopčanom monitoru lijevo
    rec("partial", [-150, 50, 300, 200]),                 # djelomično vidljiva
    rec("inside",  [40, 60, 300, 200]),                   # posve vidljiva
    rec("hidden",  [6000, 3000, 300, 200], hidden=True),  # skrivena, izvan ekrana
]
with open(os.path.join(_DATA, "notes.json"), "w", encoding="utf-8") as f:
    json.dump(notes, f)

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
QApplication.processEvents()

def on_some_screen(n):
    fr = n.frameGeometry()
    return any(s.availableGeometry().intersects(fr) for s in QApplication.screens())

avail = app.primaryScreen().availableGeometry()
print("  primarni ekran:", avail)
check("učitano 5 bilješki", len(app.notes) == 5)
for i in ("gone", "left"):
    n = app.notes.get(i)
    check(f"„{i}” (izvan svih ekrana) spašena na vidljivo",
          n is not None and on_some_screen(n) and avail.contains(n.geometry().topLeft()))
    check(f"„{i}”: veličina netaknuta", n is not None and (n.width(), n.height()) == (300, 200))
h = app.notes.get("hidden")
check("skrivena bilješka izvan ekrana: položaj spašen (vidljiva kad se prikaže)",
      h is not None and on_some_screen(h))
check("skrivena bilješka ostaje skrivena", h is not None and h._hidden and not h.isVisible())
p = app.notes.get("partial")
check("djelomično vidljiva: položaj NE diran",
      p is not None and (p.x(), p.y()) == (-150, 50))
i = app.notes.get("inside")
check("posve vidljiva: položaj NE diran", i is not None and (i.x(), i.y()) == (40, 60))

for n in list(app.notes.values()):
    n.hide(); n.deleteLater()
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
