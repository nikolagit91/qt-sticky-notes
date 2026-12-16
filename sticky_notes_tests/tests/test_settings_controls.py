"""Postavke: kvačice, prečaci, hintovi i kartice rade ono što piše (review 2026-12, prolaz 6, T35).

Mutacije su pokazale da nijedan test ne bi primijetio:
- kvačicu Snapping/Tray koja postavi SUPROTNO od onoga što je kliknuto (`s == 2` -> `!=`);
- `_snap_enabled` s `and` umjesto `or` (snap bi radio samo kad su SVA tri uključena);
- prečace kad GNOME prečaci nisu podržani (kvačica mora biti siva i prazna, hint drugačiji)
  i hint koji pokazuje zadani prečac kad GNOME još nema svoj;
- hint rasporeda vidljiv samo u Auto modu; izbor ruba „Off” prikazan kao „Always”;
- redoslijed kartica i karticu s kojom se Postavke otvaraju.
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
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtWidgets import (QMessageBox, QDialog, QCheckBox, QLabel, QComboBox,
                             QTabWidget, QApplication)
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes import hotkey
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import SETTINGS_FILE
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
# GNOME prečaci se u testu ne smiju stvarno registrirati
app._ensure_global_hotkey = lambda *a, **k: None
hotkey.get_state = lambda hk: (False, "")

def pump():
    for _ in range(5): QApplication.processEvents()

def open_settings():
    for w in list(app._open_windows):
        if isinstance(w, QDialog) and w.windowTitle() == tr("Settings"):
            w.accept()
    pump()
    app.show_settings(); pump()
    return next(w for w in app._open_windows
                if isinstance(w, QDialog) and w.windowTitle() == tr("Settings") and w.isVisible())

def chk(dlg, text):
    return next(c for c in dlg.findChildren(QCheckBox) if c.text() == tr(text))

def saved():
    return json.load(open(SETTINGS_FILE, encoding="utf-8"))

# ── 1. kvačice Snapping / Tray: klik postavi i spremi TOČNO to stanje ────────
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
app._tray_scroll_enabled = False
dlg = open_settings()
for text, attr, key in (("Snap to grid", "_snap_to_grid", "snap_to_grid"),
                        ("Snap to other notes", "_snap_to_notes", "snap_to_notes"),
                        ("Scroll the tray icon to bring notes to front",
                         "_tray_scroll_enabled", "tray_scroll_enabled")):
    c = chk(dlg, text)
    check(f"„{text}”: otvara se isključena", not c.isChecked())
    c.setChecked(True); pump()
    check(f"„{text}”: uključi -> True i spremljeno",
          getattr(app, attr) is True and saved().get(key) is True, (getattr(app, attr), saved().get(key)))
    c.setChecked(False); pump()
    check(f"„{text}”: isključi -> False i spremljeno",
          getattr(app, attr) is False and saved().get(key) is False, (getattr(app, attr), saved().get(key)))

# ── 2. _snap_enabled: bilo koji od tri ───────────────────────────────────────
for combo in ((True, False, False), (False, True, False), (False, False, True)):
    app._snap_to_grid, app._snap_to_notes, app._snap_size = combo
    check(f"_snap_enabled uz {combo} -> True", bool(app._snap_enabled()))
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
check("_snap_enabled kad su sva tri isključena -> False", not app._snap_enabled())

# ── 3. globalni prečaci ──────────────────────────────────────────────────────
HOTKEYS = (("Global shortcut for new note", "_hotkey_enabled", "_hotkey_binding"),
           ("Global shortcut for new note from clipboard", "_hotkey_clip_enabled", "_hotkey_clip_binding"),
           ("Global shortcut for searching notes", "_hotkey_search_enabled", "_hotkey_search_binding"))

def hint_after(dlg, c):
    # hint je QLabel odmah iza kvačice u istom rasporedu
    lay = c.parentWidget().layout()
    for i in range(lay.count()):
        if lay.itemAt(i).widget() is c:
            return lay.itemAt(i + 1).widget()

NO_GNOME = tr("Requires GNOME (gsettings). Bind a shortcut manually instead.")
for supported in (False, True):
    hotkey.is_supported = lambda s=supported: s
    for _, en, _b in HOTKEYS:
        setattr(app, en, True)
    dlg = open_settings()
    for text, en, binding in HOTKEYS:
        c = chk(dlg, text); h = hint_after(dlg, c)
        if not supported:
            check(f"bez GNOME-a: „{text}” siva i prazna (iako je uključena u postavkama)",
                  not c.isEnabled() and not c.isChecked())
            check(f"bez GNOME-a: hint „{text}” kaže da treba GNOME",
                  isinstance(h, QLabel) and h.text() == NO_GNOME, h.text() if h else None)
        else:
            label = hotkey.accel_to_label(getattr(app, binding))
            check(f"GNOME: „{text}” aktivna i uključena", c.isEnabled() and c.isChecked())
            check(f"GNOME bez vlastitog prečaca: hint „{text}” pokazuje zadani ({label})",
                  isinstance(h, QLabel) and label in h.text() and h.text() != NO_GNOME,
                  h.text() if h else None)
hotkey.is_supported = lambda: False

# ── 4. Izgled: hint rasporeda samo u Auto; rub „Off” ─────────────────────────
SCHED_HINT = tr("Auto switches to Dark between these times; the theme changes within a "
                "minute of each boundary. The tray's Toggle theme then lasts only until "
                "the next boundary.")
def sched_hint(dlg):
    return next(l for l in dlg.findChildren(QLabel) if l.text() == SCHED_HINT)
def hint_shown(dlg):
    # na kartici Izgled, koja nije otvorena: isVisibleTo je tada uvijek False,
    # pa se mjeri izričita zastavica koju kod postavlja (setVisible)
    return not sched_hint(dlg).isHidden()
def theme_combo(dlg):
    return next(c for c in dlg.findChildren(QComboBox) if c.findData("auto") >= 0
                and c.findData("light") >= 0)

app._set_theme_mode("light"); pump()
dlg = open_settings()
check("način Light: hint rasporeda skriven", not hint_shown(dlg))
tc = theme_combo(dlg); tc.setCurrentIndex(tc.findData("auto")); pump()
dlg = open_settings()
check("način Auto: hint rasporeda vidljiv (pri otvaranju)", hint_shown(dlg))
tc = theme_combo(dlg); tc.setCurrentIndex(tc.findData("light")); pump()
check("Auto -> Light u istom prozoru: hint skriven", not hint_shown(dlg))
# combo ponovno: u tamnim satima (20–07) Auto -> Light stvarno promijeni temu i
# obnovi sadržaj, pa je stari combo obrisan (test je inače ovisio o satu)
tc = theme_combo(dlg); tc.setCurrentIndex(tc.findData("auto")); pump()
check("Light -> Auto u istom prozoru: hint vidljiv", hint_shown(dlg))
app._set_theme_mode("light"); pump()

for mode in ("off", "always", "auto"):
    app._note_border = mode
    dlg = open_settings()
    bd = next(c for c in dlg.findChildren(QComboBox) if c.findData("always") >= 0)
    check(f"rub „{mode}” prikazan kao „{mode}”", bd.currentData() == mode, bd.currentData())

# ── 5. kartice: redoslijed i otvaranje na prvoj ──────────────────────────────
dlg = open_settings()
tabs = dlg.findChildren(QTabWidget)[0]
names = [tabs.tabText(i) for i in range(tabs.count())]
check("redoslijed kartica počinje s General, Note, Appearance",
      names[:3] == [tr("General"), tr("Note"), tr("Appearance")], names)
check("Postavke se otvaraju na prvoj kartici (General)", tabs.currentIndex() == 0, tabs.currentIndex())

dlg.accept(); pump()
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
