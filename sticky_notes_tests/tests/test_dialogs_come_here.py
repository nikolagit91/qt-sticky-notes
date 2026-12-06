"""Postavke, About, Prečaci (F1) i Backupi dolaze k tebi — 2026-12-05 (N2).

Kao Manager (test_manager_pulls_here.py): ponovno otvaranje prozora koji je već
otvoren na DRUGOM radnom prostoru išlo je kroz _raise_if_open → raise_ +
activateWindow, a aktivacija prozora s drugog radnog prostora prebaci korisnika
tamo (izmjereno za bilješke, spike4_pull.py). Sad se prozor prvo premjesti na
trenutni radni prostor, pa tek onda podigne. Nepoznato (nema X-a, nemapiran)
ili „na svima” = ništa se ne premješta, kao dosad.

Pravi ulazi: app.show_settings / show_about / show_shortcuts / show_backups
(isto što zovu stavke tray izbornika, F1 i gumb u Postavkama). Radni prostori
se glume.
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
from sticky_notes.i18n import tr
from sticky_notes import x11

def pump(ms=80):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

ALL = 0xFFFFFFFF
desk = {}                                 # winId -> radni prostor prozora
current = [0]
x11.get_desktop     = lambda wid: desk.get(wid)
x11.current_desktop = lambda: current[0]
events = []
x11.move_to_desktop = lambda wid, d: events.append(("move", wid, d)) or True

ENTRIES = [
    ("Postavke", app.show_settings,  tr("Settings")),
    ("About",    app.show_about,     tr("About Sticky Notes")),
    ("Prečaci",  app.show_shortcuts, tr("Keyboard shortcuts")),
    ("Backupi",  app.show_backups,   tr("Backups")),
]

def window(title):
    return next((w for w in app._open_windows
                 if w.windowTitle() == title and w.isVisible()), None)

def spy(w):
    wid = int(w.winId())
    w.raise_          = lambda: events.append(("raise", wid))
    w.activateWindow  = lambda: events.append(("activate", wid))
    return wid

for label, open_it, title in ENTRIES:
    open_it(); pump()
    w = window(title)
    check(f"{label}: otvoren", w is not None)
    if w is None:
        continue
    wid = spy(w)

    # ── ostavljen na drugom radnom prostoru → dolazi ovamo, PRVO premještanje ──
    desk[wid] = 1
    events.clear()
    open_it(); pump()
    check(f"{label}: s drugog prostora premješten na trenutni",
          ("move", wid, 0) in events)
    i_move = next((i for i, e in enumerate(events) if e[0] == "move"), None)
    i_act  = next((i for i, e in enumerate(events) if e[0] == "activate"), None)
    check(f"{label}: PRVO premjesti, pa aktiviraj (inače GNOME prebaci tebe)",
          i_move is not None and i_act is not None and i_move < i_act)
    check(f"{label}: isti prozor, ne novi", window(title) is w)

    # ── već ovdje / na svima / nepoznato → bez premještanja, ali podignut ──────
    for where, d in (("već ovdje", 0), ("na svima", ALL), ("nepoznat", None)):
        desk[wid] = d
        events.clear()
        open_it(); pump()
        check(f"{label} {where}: bez premještanja, podignut",
              not any(e[0] == "move" for e in events)
              and ("activate", wid) in events)

    # ── trenutni radni prostor nepoznat → kao dosad ────────────────────────────
    desk[wid] = 1; current[0] = None
    events.clear()
    open_it(); pump()
    check(f"{label}, trenutni nepoznat: bez premještanja, podignut",
          not any(e[0] == "move" for e in events) and ("activate", wid) in events)
    current[0] = 0

for w in list(app._open_windows):
    w.close()
pump()
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
