"""Guard: restart-only settings (UI scale, language) are STAGED, not applied live.
Changing them in Settings updates only a pending value + shows the restart button;
it must NOT mutate the applied value, must NOT save, and must NOT change the active
language. Restart commits (applies + saves); closing and reopening discards.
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

from PyQt6.QtWidgets import QMessageBox, QDialog, QPushButton, QComboBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
from sticky_notes import i18n
from sticky_notes.config import SETTINGS_FILE

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app._ui_scale = 1.0
app._language = "en"; i18n.set_language("en")

def settings_dlg():
    return next(w for w in app._open_windows
                if isinstance(w, QDialog) and w.windowTitle() == "Settings" and w.isVisible())

# ── open Settings, bump scale with the "+" button ────────────────────────────
app.show_settings()
dlg = settings_dlg()
plus = next(b for b in dlg.findChildren(QPushButton) if b.text() == "+")
plus.click()   # change_scale(+0.1)

check("scale staged (pending = 1.1)", abs((app._pending_ui_scale or 0) - 1.1) < 1e-9)
check("applied scale unchanged (1.0)", app._ui_scale == 1.0)
check("restart pending flag set", app._pending_restart is True)

# ── change language via the combo ────────────────────────────────────────────
combo = next(c for c in dlg.findChildren(QComboBox)
             if any(c.itemData(i) == "hr" for i in range(c.count())))
hr_idx = next(i for i in range(combo.count()) if combo.itemData(i) == "hr")
combo.setCurrentIndex(hr_idx)

check("language staged (pending = hr)", app._pending_language == "hr")
check("applied language unchanged (en)", app._language == "en")
check("active tr() language NOT switched", i18n.get_language() == "en")

# ── settings.json on disk must NOT carry the staged values ───────────────────
saved = json.load(open(SETTINGS_FILE)) if os.path.exists(SETTINGS_FILE) else {}
check("disk scale not written (still 1.0/absent)", saved.get("ui_scale", 1.0) == 1.0)
check("disk language not written (still en/absent)", saved.get("language", "en") == "en")

# ── close without restart → reopen discards the staged change ────────────────
dlg.accept()
app.show_settings()
check("reopen: pending scale discarded", app._pending_ui_scale is None)
check("reopen: pending language discarded", app._pending_language is None)
check("reopen: restart flag cleared", app._pending_restart is False)
settings_dlg().accept()

# ── O-75 / T36: Restart button tracks a REAL difference ─────────────────────
# Changing scale/language and then changing it BACK used to leave "Restart now"
# (and the scale message) showing — a restart that would change nothing.
from PyQt6.QtWidgets import QLabel
app.show_settings()
dlg = settings_dlg()
btns = dlg.findChildren(QPushButton)
restart_b = next(b for b in btns if b.text() == "Restart now")
plus  = next(b for b in btns if b.text() == "+")
minus = next(b for b in btns if b.text() == "−")
# the scale label is the "%" label the "+" button changes (opacity has one too)
_pct_before = {l: l.text() for l in dlg.findChildren(QLabel) if l.text().endswith("%")}
combo = next(c for c in dlg.findChildren(QComboBox)
             if any(c.itemData(i) == "hr" for i in range(c.count())))
idx = {combo.itemData(i): i for i in range(combo.count())}
SCALE_MSG = "Restart Sticky Notes to apply the new scale."
def scale_msg_shown():
    return any(l.text() == SCALE_MSG for l in dlg.findChildren(QLabel))
check("open: Restart hidden", not restart_b.isVisibleTo(dlg))
check("open: combo shows the applied language (en)", combo.currentData() == "en")

plus.click()
pct = next((l for l, t in _pct_before.items() if l.text() != t), None)
check("open: scale label read 100%", pct is not None and _pct_before[pct] == "100%")
check("scale +: Restart shown, label 110%, message shown",
      restart_b.isVisibleTo(dlg) and pct.text() == "110%" and scale_msg_shown())
minus.click()
check("scale back to 100%: Restart hidden, message cleared",
      not restart_b.isVisibleTo(dlg) and pct.text() == "100%" and not scale_msg_shown())
check("scale back: nothing pending", app._pending_restart is False and app._pending_ui_scale is None)

combo.setCurrentIndex(idx["hr"])
check("language hr: Restart shown", restart_b.isVisibleTo(dlg) and app._pending_restart is True)
combo.setCurrentIndex(idx["de"])
check("language hr -> de: still pending (de)", restart_b.isVisibleTo(dlg) and app._pending_language == "de")
combo.setCurrentIndex(idx["en"])
check("language back to en: Restart hidden, nothing pending",
      not restart_b.isVisibleTo(dlg) and app._pending_restart is False and app._pending_language is None)

# one of the two still changed -> Restart stays
combo.setCurrentIndex(idx["hr"]); plus.click(); minus.click()
check("language still changed after scale round-trip: Restart stays",
      restart_b.isVisibleTo(dlg) and app._pending_restart is True)
combo.setCurrentIndex(idx["en"]); plus.click()
check("scale still changed after language round-trip: Restart stays",
      restart_b.isVisibleTo(dlg) and app._pending_restart is True)
minus.click()
check("both back: Restart hidden", not restart_b.isVisibleTo(dlg) and app._pending_restart is False)
dlg.accept()

# the combo opens on the APPLIED language even when it isn't the list's first
app._language = "de"
app.show_settings()
dlg = settings_dlg()
combo = next(c for c in dlg.findChildren(QComboBox)
             if any(c.itemData(i) == "hr" for i in range(c.count())))
check("open: combo shows applied language de (not list's first)", combo.currentData() == "de")
check("open on de: nothing pending", app._pending_restart is False and app._pending_language is None)
dlg.accept()
app._language = "en"

# ── O-77: a live retheme rebuilds the content — the staged scale keeps its
# message (it used to come back empty while 110% and "Restart now" stayed) ───
app.show_settings()
dlg = settings_dlg()
next(b for b in dlg.findChildren(QPushButton) if b.text() == "+").click()
app._toggle_theme()                       # tray "Toggle theme": rebuild deferred
for _ in range(5):
    app.processEvents()
rb = next(b for b in dlg.findChildren(QPushButton) if b.text() == "Restart now")
check("retheme with staged scale: message still shown", scale_msg_shown())
check("retheme with staged scale: 110% and Restart still shown",
      any(l.text() == "110%" for l in dlg.findChildren(QLabel)) and not rb.isHidden())
app._toggle_theme()
for _ in range(5):
    app.processEvents()
dlg.accept()

# a hand-edited scale between steps reads as its own percentage: 1.15 is not
# "114%" (int() cut 114.999…), and + from it reads 125%
app._ui_scale = 1.15
app.show_settings()
dlg = settings_dlg()
check("scale 1.15 shows 115%", any(l.text() == "115%" for l in dlg.findChildren(QLabel)))
next(b for b in dlg.findChildren(QPushButton) if b.text() == "+").click()
check("scale 1.15 + → 125%", any(l.text() == "125%" for l in dlg.findChildren(QLabel)))
dlg.accept()
app._ui_scale = 1.05        # + lands on 1.15, which int() also read as 114%
app.show_settings()
dlg = settings_dlg()
next(b for b in dlg.findChildren(QPushButton) if b.text() == "+").click()
check("scale 1.05 + → 115%", any(l.text() == "115%" for l in dlg.findChildren(QLabel)))
dlg.accept()
app._ui_scale = 1.0

# ── Restart commits (apply + save); stub restart() to avoid relaunch ─────────
# The stub still runs the commit restart() hands over — it applies the staged
# values only after its "Close anyway?" question (K-167).
restart_kw = {}
app.restart = lambda commit=None, **k: (restart_kw.update(k), commit and commit())
app.show_settings()
dlg = settings_dlg()
next(b for b in dlg.findChildren(QPushButton) if b.text() == "+").click()   # scale → 1.1
combo = next(c for c in dlg.findChildren(QComboBox)
             if any(c.itemData(i) == "hr" for i in range(c.count())))
combo.setCurrentIndex(next(i for i in range(combo.count()) if combo.itemData(i) == "hr"))
app._apply_pending_and_restart()

check("Restart reopens Settings after the relaunch", restart_kw.get("reopen_settings") is True)
check("restart commits scale (1.1)", abs(app._ui_scale - 1.1) < 1e-9)
check("restart commits language (hr)", app._language == "hr" and i18n.get_language() == "hr")
saved = json.load(open(SETTINGS_FILE))
check("restart saved scale to disk", abs(saved.get("ui_scale", 0) - 1.1) < 1e-9)
check("restart saved language to disk", saved.get("language") == "hr")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
