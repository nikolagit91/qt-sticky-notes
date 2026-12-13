"""Guard (review 2026-12 K-166): values typed in Settings but not yet applied
must survive a live theme change.

A live theme change (tray "Toggle theme" or an Auto boundary) rebuilds the
Settings content in place from the APPLIED values. The default font size, the
default note width/height (before "Apply to New Notes") and the auto-backup
interval (before "Save") silently went back to the old values — and "Apply"
then saved the old value. K-164 already kept the font family; its size next to
it did not survive.
Path: real typing into the spin boxes, a pick in the interval combo, the tray's
theme toggle (_toggle_theme), then the real "Apply"/"Save" buttons. Closing
Settings still discards what was not applied.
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

from PyQt6.QtWidgets import QDialog, QPushButton, QSpinBox, QComboBox, QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import SETTINGS_FILE
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
app._snap_size = False                       # width/height steps of 1, no snapping
QTest.qWait(300)

def settings():
    return [w for w in app._open_windows if isinstance(w, QDialog)
            and w.windowTitle() == tr("Settings")][-1]

_RANGES = {(8, 72): "font_size", (240, 1200): "width", (168, 1000): "height"}
def spins(dlg):
    return {_RANGES[(s.minimum(), s.maximum())]: s for s in dlg.findChildren(QSpinBox)
            if (s.minimum(), s.maximum()) in _RANGES}

def interval_combo(dlg):
    return next(c for c in dlg.findChildren(QComboBox) if c.findData(1440) >= 0)

def type_into(spin, value):
    spin.setFocus()
    le = spin.lineEdit()
    QTest.keyClick(le, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(le, str(value))
    QTest.qWait(20)

def saved():
    return json.load(open(SETTINGS_FILE, encoding="utf-8"))

applied0 = (app._default_font_size, app._default_note_width,
            app._default_note_height, app._backup_interval_minutes)
WANT = {"font_size": 20, "width": 600, "height": 400}
WANT_INTERVAL = 60 if app._backup_interval_minutes != 60 else 120
check("polazne vrijednosti se razlikuju od upisanih",
      applied0 != (WANT["font_size"], WANT["width"], WANT["height"], WANT_INTERVAL))

# ── type values, do NOT apply, toggle the theme ──────────────────────────────
app.show_settings(); QTest.qWait(200)
dlg = settings()
for k, v in WANT.items():
    type_into(spins(dlg)[k], v)
ic = interval_combo(dlg)
ic.setCurrentIndex(ic.findData(WANT_INTERVAL)); QTest.qWait(20)
check("upisano u polja", {k: s.value() for k, s in spins(dlg).items()} == WANT)

theme0 = app._theme
old_spin = spins(dlg)["font_size"]
app._toggle_theme(); QTest.qWait(400)
check("tema se promijenila", app._theme != theme0)
from PyQt6 import sip
check("Postavke su obnovljene (stara polja obrisana)", sip.isdeleted(old_spin))
check("upisano još nije primijenjeno",
      (app._default_font_size, app._default_note_width,
       app._default_note_height, app._backup_interval_minutes) == applied0)

dlg = settings()
now = {k: s.value() for k, s in spins(dlg).items()}
for k, v in WANT.items():
    check(f"K-166: nakon promjene teme polje „{k}” i dalje {v} (je {now[k]})",
          now[k] == v)
check(f"K-166: nakon promjene teme interval i dalje {WANT_INTERVAL} "
      f"(je {interval_combo(dlg).currentData()})",
      interval_combo(dlg).currentData() == WANT_INTERVAL)

# ── a second theme change keeps them too ─────────────────────────────────────
app._toggle_theme(); QTest.qWait(400)
dlg = settings()
check("K-166: i nakon druge promjene teme",
      {k: s.value() for k, s in spins(dlg).items()} == WANT
      and interval_combo(dlg).currentData() == WANT_INTERVAL)

# ── the real buttons save what is shown ──────────────────────────────────────
applies = [b for b in dlg.findChildren(QPushButton) if b.text() == tr("Apply to New Notes")]
applies[0].click(); applies[1].click()       # font section, then note-size section
next(b for b in dlg.findChildren(QPushButton) if b.text() == tr("Save")).click()
QTest.qWait(50)
check("K-166: „Apply” spremi upisanu veličinu fonta",
      app._default_font_size == 20 and saved().get("font_size") == 20)
check("K-166: „Apply” spremi upisanu širinu i visinu",
      (app._default_note_width, app._default_note_height) == (600, 400))
check("K-166: „Save” spremi upisani interval",
      app._backup_interval_minutes == WANT_INTERVAL)

# ── closing Settings discards what was not applied ───────────────────────────
type_into(spins(dlg)["font_size"], 30)
dlg.close(); QTest.qWait(200)
app.show_settings(); QTest.qWait(200)
dlg = settings()
check("zatvaranje Postavki odbacuje neprimijenjeno (otvori se primijenjeno 20)",
      spins(dlg)["font_size"].value() == 20)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
