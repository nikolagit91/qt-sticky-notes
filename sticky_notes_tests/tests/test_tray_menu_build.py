"""Tray: both menus (Ayatana on GNOME, Qt fallback elsewhere), the tray icon
per theme, the "scroll up" setting, and Lock All / Unlock All (review 2026-12,
pass 2, gap T34 and untested sites).

Measured, each passing the whole suite: a menu built with every separator and
item swapped (an exception there silently drops GNOME to the invisible
fallback tray), scroll-up raising notes with the setting off (or never), the
light tray icon on a dark theme, a theme switch updating the wrong tray.
Lock All / Unlock All had no test at all.

Ayatana/Gtk can't run headless, so `gi` is replaced by small fakes that record
what the app builds; the Qt fallback is built for real.
"""
import sys, os, types, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_traymenu_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.icons import create_tray_icon
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
notes = [app.create_new_note(content=f"note {i}") for i in range(2)]
app.processEvents()

SEP = None
MENU = [tr("New Note"), tr("Show All"), tr("Hide All"), tr("Lock All"), tr("Unlock All"),
        tr("Search Notes…"), SEP, tr("Notes Manager"), tr("Settings"), tr("Toggle theme"),
        tr("Keyboard shortcuts…"), tr("About"), SEP, tr("Quit")]

def img(icon):
    return icon.pixmap(64, 64).toImage()

# ── Qt fallback tray ────────────────────────────────────────────────────────
app.tray = None; app._indicator = None
app._theme = "dark"
app._build_tray_qt()
check("Qt tray on a dark theme starts with the dark icon",
      img(app.tray.icon()) == img(create_tray_icon(dark=True)))
acts = app.tray.contextMenu().actions()
got = [SEP if a.isSeparator() else a.text() for a in acts]
check("Qt tray menu: items and separators in order", got == MENU, got)

by_text = {a.text(): a for a in acts if not a.isSeparator()}
app._global_save_timer.stop()
by_text[tr("Lock All")].trigger(); app.processEvents()
check("Lock All: every note locked", all(n.locked for n in notes))
check("…read-only, with the toolbar toggle disabled",
      all(n.text_edit.isReadOnly() and not n.btn_toolbar_toggle.isEnabled() for n in notes))
check("…and a save is scheduled", app._global_save_timer.isActive())
app._global_save_timer.stop()
by_text[tr("Unlock All")].trigger(); app.processEvents()
check("Unlock All: every note unlocked and editable",
      all(not n.locked and not n.text_edit.isReadOnly() and n.btn_toolbar_toggle.isEnabled() for n in notes))
check("…and a save is scheduled", app._global_save_timer.isActive())

app._update_tray_icon(False)
check("theme → light: the Qt tray gets the light icon", img(app.tray.icon()) == img(create_tray_icon(dark=False)))
app._update_tray_icon(True)
check("theme → dark: the Qt tray gets the dark icon", img(app.tray.icon()) == img(create_tray_icon(dark=True)))
app.tray.hide(); app.tray = None

# ── Ayatana (faked) ─────────────────────────────────────────────────────────
class _Indicator:
    made = []
    @classmethod
    def new(cls, name, path, cat):
        i = cls(); i.path = path; i.menu = None; i.signals = {}; i.icons = []
        cls.made.append(i); return i
    def set_status(self, s): pass
    def set_menu(self, m): self.menu = m
    def connect(self, sig, fn): self.signals[sig] = fn
    def set_icon_full(self, path, desc): self.icons.append(path)

AI = types.SimpleNamespace(
    Indicator=_Indicator,
    IndicatorCategory=types.SimpleNamespace(APPLICATION_STATUS=0),
    IndicatorStatus=types.SimpleNamespace(ACTIVE=1))

class _Item:
    def __init__(self, label=None): self.label = label; self.slots = []
    def connect(self, sig, fn): self.slots.append((sig, fn))
    def show(self): pass
class _Sep(_Item): pass
class _Menu:
    def __init__(self): self.items = []
    def append(self, it): self.items.append(it)

UP, DOWN = "up", "down"
repo = types.ModuleType("gi.repository")
repo.Gtk = types.SimpleNamespace(Menu=_Menu, MenuItem=_Item, SeparatorMenuItem=_Sep)
repo.Gdk = types.SimpleNamespace(ScrollDirection=types.SimpleNamespace(UP=UP, DOWN=DOWN))
gi = types.ModuleType("gi"); gi.require_version = lambda *a: None; gi.repository = repo
sys.modules["gi"], sys.modules["gi.repository"] = gi, repo

app._theme = "dark"
app._build_tray_ayatana(AI, None)
ind = _Indicator.made[-1]
check("Ayatana on a dark theme: the dark icon file", os.path.basename(ind.path) == "tray_icon_dark.png", ind.path)
got = [SEP if isinstance(i, _Sep) else i.label for i in ind.menu.items]
check("Ayatana menu: items and separators in order (same as the Qt menu)", got == MENU, got)
check("every Ayatana item is wired to 'activate'",
      all(i.slots and i.slots[0][0] == "activate" for i in ind.menu.items if not isinstance(i, _Sep)))

called = []
app.lock_all_notes = lambda: called.append("lock")
item = next(i for i in ind.menu.items if i.label == tr("Lock All"))
item.slots[0][1](item); app.processEvents()
check("Ayatana 'Lock All' runs lock_all_notes (on the Qt loop)", called == ["lock"], called)

check("scroll on the icon is connected", ind.signals.get("scroll-event") == app._on_tray_scroll)
raised = []
app.raise_visible_notes = lambda: raised.append(1)
app._tray_scroll_enabled = True
app._on_tray_scroll(ind, 1, UP); app.processEvents()
check("scroll up with the setting on raises the notes", raised == [1], raised)
app._on_tray_scroll(ind, 1, DOWN); app.processEvents()
check("scroll down does nothing", raised == [1], raised)
app._tray_scroll_enabled = False
app._on_tray_scroll(ind, 1, UP); app.processEvents()
check("scroll up with the setting OFF does nothing", raised == [1], raised)

app._indicator = ind
app._update_tray_icon(False)
app._update_tray_icon(True)
check("theme switch updates the Ayatana icon (light, then dark)",
      [os.path.basename(p) for p in ind.icons] == ["tray_icon.png", "tray_icon_dark.png"], ind.icons)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
