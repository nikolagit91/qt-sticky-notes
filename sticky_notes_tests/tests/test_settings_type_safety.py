"""Krive vrijednosti u settings.json ne smiju sprijeciti pokretanje aplikacije.

Review prolaz 6, C-1. Sve brojcane postavke citale su se sirovo:
    self._note_opacity = data.get("note_opacity", self._note_opacity)
Rucno uredjen (ili iz starije verzije naslijedjen) string umjesto broja proso bi
kroz load bez rijeci, a puknuo bi tek na mjestu upotrebe — _bg_alpha radi
aritmetiku nad njim, pa NIJEDNA nota ne bi mogla nastati i aplikacija se ne bi
pokrenula. Podaci prezive, ali app je neupotrebljiv i uzrok je nevidljiv.

Presedan da se tip mijenja kroz verzije vec postoji: note_border je isao
bool -> str, zbog cega i postoji coerce_border_mode.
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import SETTINGS_FILE

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

# ── neispravni tipovi i vrijednosti izvan raspona ───────────────────────────
json.dump({
    "note_opacity": "80",        # string umjesto broja  -> rusio _bg_alpha
    "grid_size": None,           # null
    "ui_scale": 50,              # daleko izvan raspona 1.0-2.0
    "font_size": "velik",        # nebrojcani string
    "note_width": [500],         # lista
    "note_height": {"a": 1},     # dict
    "backup_interval": -5,       # negativan
}, open(SETTINGS_FILE, "w", encoding="utf-8"))
app._load_backup_settings()

check("opacity krivog tipa -> brojcana vrijednost",
      isinstance(app._note_opacity, (int, float)))
check("opacity unutar raspona kontrole (40-100)", 40 <= app._note_opacity <= 100)
check("grid_size null -> broj", isinstance(app._grid_size, int) and 5 <= app._grid_size <= 100)
check("ui_scale 50 clampan na 1.0-2.0", 1.0 <= app._ui_scale <= 2.0)

# donja granica: vrijednost ispod 100% (stari raspon dopuštao 0.7) migrira na 1.0
json.dump({"ui_scale": 0.7}, open(SETTINGS_FILE, "w", encoding="utf-8"))
app._load_backup_settings()
check("ui_scale 0.7 migrira na donju granicu 1.0", app._ui_scale == 1.0)
check("font_size nebrojcan -> broj u rasponu",
      isinstance(app._default_font_size, int) and 8 <= app._default_font_size <= 72)
check("note_width lista -> broj", isinstance(app._default_note_width, int))
check("note_height dict -> broj", isinstance(app._default_note_height, int))
check("backup_interval nije negativan", app._backup_interval_minutes >= 0)

# ── najvaznije: nota se moze napraviti i nacrtati ──────────────────────────
try:
    n = app.create_new_note()
    ok_note = n is not None
    alpha = n._bg_alpha()
except Exception as e:
    ok_note = False; alpha = None
    print(f"        iznimka: {type(e).__name__}: {e}")
check("nota se moze stvoriti unatoc pokvarenim postavkama", ok_note)
check("_bg_alpha vraca ispravnu alfu", isinstance(alpha, int) and 0 <= alpha <= 255)

# ── POZITIVNA POLOVICA: ispravne vrijednosti se NE diraju ─────────────────
json.dump({"note_opacity": 65, "grid_size": 25, "ui_scale": 1.25,
           "font_size": 15, "note_width": 480, "note_height": 320,
           "backup_interval": 60}, open(SETTINGS_FILE, "w", encoding="utf-8"))
app._load_backup_settings()
check("ispravan opacity prolazi netaknut", app._note_opacity == 65)
check("ispravan grid prolazi netaknut", app._grid_size == 25)
check("ispravan ui_scale prolazi netaknut", abs(app._ui_scale - 1.25) < 1e-9)
check("ispravan font_size prolazi netaknut", app._default_font_size == 15)
check("ispravne dimenzije prolaze netaknute",
      app._default_note_width == 480 and app._default_note_height == 320)
check("ispravan interval prolazi netaknut", app._backup_interval_minutes == 60)

# ── K-171 (review 2026-12, prolaz 6): NE-brojcane postavke ─────────────────
# C-1 je zastitio samo brojeve. font_family / code_blocks / kvacice / prečaci
# citali su se sirovo: null ili krivi tip rusio je pokretanje (font_family.split,
# setVisible(None)) ili otvaranje Postavki (setChecked("false") -> TypeError).
from sticky_notes.i18n import tr
_defaults = {a: getattr(app, a) for a in (
    "_default_font_family", "_code_blocks", "_autostart_enabled", "_snap_to_grid",
    "_snap_to_notes", "_snap_size", "_tray_scroll_enabled", "_auto_contrast",
    "_clean_mode", "_hotkey_enabled", "_hotkey_binding")}
json.dump({
    "font_family": None, "code_blocks": "no", "autostart": "false",
    "snap_to_grid": None, "snap_to_notes": "x", "snap_size": 1,
    "tray_scroll_enabled": "true", "auto_contrast": None, "clean_mode": [],
    "hotkey_enabled": "x", "hotkey_binding": 5,
}, open(SETTINGS_FILE, "w", encoding="utf-8"))
app._load_backup_settings()
for attr, dflt in _defaults.items():
    check(f"{attr} krivog tipa -> zadano", getattr(app, attr) == dflt
          and type(getattr(app, attr)) is type(dflt))
for bad in ("", "   ", 123):
    json.dump({"font_family": bad}, open(SETTINGS_FILE, "w", encoding="utf-8"))
    app._load_backup_settings()
    check(f"font_family {bad!r} -> zadani font",
          app._default_font_family == _defaults["_default_font_family"])

json.dump({"font_family": None, "code_blocks": None, "autostart": "false",
           "snap_size": "no", "hotkey_binding": 7},
          open(SETTINGS_FILE, "w", encoding="utf-8"))
app._load_backup_settings()
try:
    n2 = app.create_new_note(); ok_note2 = n2 is not None
except Exception as e:
    ok_note2 = False; print(f"        iznimka: {type(e).__name__}: {e}")
check("nota nastaje uz pokvaren font_family/code_blocks", ok_note2)
try:
    app.show_settings()
    for _ in range(5): app.processEvents()
    dlgs = [w for w in app.topLevelWidgets()
            if w.isVisible() and w.windowTitle() == tr("Settings")]
    ok_dlg = bool(dlgs)
except Exception as e:
    ok_dlg = False; dlgs = []; print(f"        iznimka: {type(e).__name__}: {e}")
check("Postavke se otvore uz pokvarene kvacice/precac", ok_dlg)
for d in dlgs:
    d.close()
for _ in range(5): app.processEvents()

# Infinity / 1e999: int(inf) baca OverflowError, koji _num nije hvatao — prekinuo
# je CIJELO ucitavanje, pa su postavke iza njega ostale zadane (a prvo sljedece
# spremanje bi ih prepisalo).
json.dump({"backup_interval": float("inf"), "font_size": 17, "note_opacity": 55},
          open(SETTINGS_FILE, "w", encoding="utf-8"))
app._load_backup_settings()
check("Infinity ne prekida ucitavanje (font_size iza njega ucitan)",
      app._default_font_size == 17 and app._note_opacity == 55)
check("Infinity interval -> broj u rasponu", 0 <= app._backup_interval_minutes <= 1440)

# ispravne ne-brojcane vrijednosti prolaze netaknute (pozitivna polovica)
json.dump({"font_family": "DejaVu Serif", "code_blocks": True, "autostart": False,
           "auto_contrast": False, "clean_mode": True, "hotkey_binding": "<Super>k"},
          open(SETTINGS_FILE, "w", encoding="utf-8"))
app._load_backup_settings()
check("ispravne ne-brojcane vrijednosti prolaze netaknute",
      app._default_font_family == "DejaVu Serif" and app._code_blocks is True
      and app._autostart_enabled is False and app._auto_contrast is False
      and app._clean_mode is True and app._hotkey_binding == "<Super>k")

# ── T42: granice _num — rubna vrijednost prolazi, korak preko se steže ─────
_bounds = {"font_size": ("_default_font_size", 8, 72), "grid_size": ("_grid_size", 5, 100),
           "note_width": ("_default_note_width", 240, 1200),
           "note_height": ("_default_note_height", 168, 1000),
           "note_opacity": ("_note_opacity", 40, 100),
           "backup_interval": ("_backup_interval_minutes", 0, 1440)}
for key, (attr, lo, hi) in _bounds.items():
    for val, want in ((lo, lo), (hi, hi), (lo - 1, lo), (hi + 1, hi)):
        json.dump({key: val}, open(SETTINGS_FILE, "w", encoding="utf-8"))
        app._load_backup_settings()
        if getattr(app, attr) != want:
            check(f"{key}={val} -> {want} (dobiveno {getattr(app, attr)})", False)
check("granice brojcanih postavki odgovaraju kontrolama", True)

# ucitavanje NE smije spremati: napola ucitane postavke bi prepisale datoteku
json.dump({"backup_interval": 30, "font_size": 15}, open(SETTINGS_FILE, "w", encoding="utf-8"))
before = open(SETTINGS_FILE, encoding="utf-8").read()
app._load_backup_settings()
check("ucitavanje ne prepisuje settings.json",
      open(SETTINGS_FILE, encoding="utf-8").read() == before)

# backup timer: svaki pozitivan interval ga pokrene, 0 ga zaustavi
for mins, active in ((1, True), (15, True), (0, False)):
    app._set_backup_interval(mins, save=False)
    check(f"interval {mins} -> timer {'radi' if active else 'stoji'}",
          app._backup_timer.isActive() == active
          and (not active or app._backup_timer.interval() == mins * 60000))

# alfa: 100 % = puna (255), 40 % = 102
app._note_opacity = 100
check("opacity 100 -> alfa 255", n._bg_alpha() == 255)
app._note_opacity = 40
check("opacity 40 -> alfa 102", n._bg_alpha() == 102)

# O-78: interval koji izbornik ne nudi (rucno 45) — timer je radio 45, a izbornik
# pokazao "15 minutes" (i "Save" bez promjene postavio 15). Ucitavanje ga svodi na
# najblizi ponudeni (jednako daleko -> cesci); pozitivan nikad ne postaje "Disabled".
for val, want in ((45, 30), (100, 120), (5, 15), (1, 15), (2000, 1440), (0, 0), (-3, 0)):
    json.dump({"backup_interval": val}, open(SETTINGS_FILE, "w", encoding="utf-8"))
    app._load_backup_settings()
    check(f"interval {val} -> {want} (dobiveno {app._backup_interval_minutes})",
          app._backup_interval_minutes == want)
json.dump({"backup_interval": 45}, open(SETTINGS_FILE, "w", encoding="utf-8"))
app._load_backup_settings()
check("interval 45 -> timer radi 30 min", app._backup_timer.interval() == 30 * 60000)

# izbornik intervala backupa: oznaka odgovara vrijednosti (15 minutes == 15, …)
import re
from PyQt6.QtWidgets import QComboBox
app.show_settings()
for _ in range(5): app.processEvents()
combo = None
for w in app.topLevelWidgets():
    if w.isVisible() and w.windowTitle() == tr("Settings"):
        for c in w.findChildren(QComboBox):
            if 1440 in [c.itemData(i) for i in range(c.count())]:
                combo = c
check("izbornik intervala pronaden", combo is not None)
if combo is not None:
    for i in range(combo.count()):
        label, data = combo.itemText(i), combo.itemData(i)
        m = re.match(r"(\d+) (minutes|hour|hours)$", label)
        want = 0 if m is None else int(m.group(1)) * (1 if m.group(2) == "minutes" else 60)
        if data != want:
            check(f"interval '{label}' == {want} (dobiveno {data})", False)
    check("oznake intervala odgovaraju vrijednostima", True)
    # O-78: izbornik pokazuje interval koji stvarno radi (ucitani 45 -> 30)
    check("izbornik pokazuje ucitani interval",
          combo.currentData() == app._backup_interval_minutes == 30)
    from sticky_notes.app_settings import BACKUP_INTERVALS
    check("izbornik nudi upravo BACKUP_INTERVALS (+ Disabled)",
          sorted(combo.itemData(i) for i in range(combo.count())) == sorted((0,) + BACKUP_INTERVALS))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
