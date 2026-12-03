"""A note record that carries NO colour — an old save, a hand-edited or an
imported JSON — opens yellow in light mode and in the dark default in dark
mode, and its Manager row shows the same fill (review 2026-11 O-31).

The yellow default is written in several places (the loader's NoteData
default, the empty-slot fallback in theme.effective_note_color, the Manager
row's own fallback). Measured: turning any one of them white passed the whole
suite, because every other test builds notes through create_new_note, which
always passes a colour.
"""
import sys, os, json, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_nocolour_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QLabel
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.config import DATA_FILE, ARCHIVE_FILE
YELLOW, DARK = "#fff59d", "#2b2b30"

# Written BEFORE the app starts, so they go through the real loader.
with open(DATA_FILE, "w", encoding="utf-8") as f:
    json.dump([{"id": "nokey", "content": "no colour key"},
               {"id": "empty", "content": "empty colour", "color": ""}], f)
with open(ARCHIVE_FILE, "w", encoding="utf-8") as f:
    json.dump([{"id": "arch", "content": "archived", "display_title": "archived-nocolour"}], f)

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
app.processEvents()


def manager_row_fill():
    """Background of the Manager row titled 'archived-nocolour'."""
    app._refresh_manager(); app.processEvents()
    for lbl in app._manager.findChildren(QLabel):
        if lbl.text() == "archived-nocolour":
            ss = lbl.parentWidget().styleSheet()
            return ss.split("background:", 1)[1].split(";", 1)[0].strip() if "background:" in ss else None
    return None


check("setup: both records loaded", set(app.notes) == {"nokey", "empty"}, sorted(app.notes))
app._set_theme("light")
for nid in ("nokey", "empty"):
    n = app.notes.get(nid)
    check(f"light: '{nid}' opens yellow", n is not None and n.color == YELLOW, n and n.color)
app.show_manager(); app.processEvents()
check("light: archived row without colour is yellow", manager_row_fill() == YELLOW, manager_row_fill())

app._set_theme("dark")
for nid in ("nokey", "empty"):
    n = app.notes.get(nid)
    check(f"dark: '{nid}' shows the dark default", n is not None and n.color == DARK, n and n.color)
check("dark: archived row without colour shows the dark default", manager_row_fill() == DARK, manager_row_fill())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
