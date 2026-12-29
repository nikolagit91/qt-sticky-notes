"""Settings → Backup → automatic-backup interval (review 2026-11 K-116, O-35).

1. Every entry of the interval list is shown in the UI language. The last one,
   "Disabled", was a bare literal in the list that addItem() later received as
   a variable — the static tr() guard can't see that — so it stayed English in
   all 10 languages.
2. Picking an interval and pressing Save arms the periodic backup timer, and
   picking "Disabled" + Save stops it and stores 0. Measured: turning the
   "Disabled" value 0 into 1 (a backup every minute) passed the whole suite.
"""
import sys, os, json, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_bkint_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QDialog, QComboBox, QPushButton
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.config import SETTINGS_FILE
from sticky_notes.i18n import set_language, tr, _TRANSLATIONS

app = StickyNotesApp(sys.argv[:1])
app.processEvents()


def open_interval_combo():
    """Open Settings; return (dialog, interval combo, its Save button)."""
    for w in list(app._open_windows):
        if isinstance(w, QDialog):
            w.close()
    app.processEvents()
    app.show_settings(); app.processEvents()
    dlg = next(w for w in app._open_windows if isinstance(w, QDialog) and hasattr(w, "_tabs"))
    combo = next(c for c in dlg.findChildren(QComboBox)
                 if 1440 in [c.itemData(i) for i in range(c.count())])
    save = next(b for b in combo.parentWidget().findChildren(QPushButton) if b.text() == tr("Save"))
    return dlg, combo, save


# 1. every entry translated, in every language
for code in sorted(_TRANSLATIONS):
    set_language(code)
    _, combo, _ = open_interval_combo()
    shown = [combo.itemText(i) for i in range(combo.count())]
    untranslated = [s for s in shown if s not in _TRANSLATIONS[code].values()]
    check(f"{code}: every interval entry is in the UI language", not untranslated, untranslated)
set_language("en")

# 2. Save arms the timer; "Disabled" + Save stops it and stores 0
def pick(combo, minutes):
    combo.setCurrentIndex(combo.findData(minutes))

def stored():
    with open(SETTINGS_FILE, encoding="utf-8") as f:
        return json.load(f).get("backup_interval")

_, combo, save = open_interval_combo()
pick(combo, 60); save.click(); app.processEvents()
check("1 hour + Save → periodic backup armed every 60 min",
      app._backup_timer.isActive() and app._backup_timer.interval() == 60 * 60 * 1000,
      (app._backup_timer.isActive(), app._backup_timer.interval()))
check("…and 60 is stored", stored() == 60, stored())

_, combo, save = open_interval_combo()
check("reopened Settings shows the stored choice", combo.currentData() == 60, combo.currentData())
combo.setCurrentIndex(combo.findText(tr("Disabled")))   # what the user sees and picks
check("the 'Disabled' entry is the last one", combo.currentIndex() == combo.count() - 1, combo.currentIndex())
save.click(); app.processEvents()
check("Disabled + Save → no periodic backup", not app._backup_timer.isActive(),
      app._backup_timer.interval())
check("…and 0 is stored", stored() == 0, stored())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
# Not sys.exit: with no event loop the closed Settings are still alive here, and
# their wheel filter (_TabScroll) runs while PyQt deletes them, which sometimes
# crashed that clean-up (review 2026-12 T57). The app deletes them before it quits.
os._exit(1 if fails else 0)
