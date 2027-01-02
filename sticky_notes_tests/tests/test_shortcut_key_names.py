"""K-111: the F1 keycaps always read "Ctrl / Shift / Enter", while the
translations name those keys the way the language does — German "Strg" /
"Umschalt" (tooltips "Fett (Strg+B)", the F1 note "Normales Strg+V"), French
"Maj" / "Entrée", Italian "Invio". One German F1 row showed the caps
"Ctrl + Shift + V" over the note "Normales Strg+V".

Real path: show_shortcuts() per language; every name a language's texts use for
Ctrl, Shift or Enter must be the name on that language's keycap."""
import sys, os, re, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_keynames_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtWidgets import QMessageBox, QLabel, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import set_language, LANGUAGES, _TRANSLATIONS, tr
from sticky_notes import hotkey

# Every name any translation uses for each key (a word glued to "+" or
# standing for the key in "plain Enter").
NAMES = {"Ctrl": ("Ctrl", "Strg"), "Shift": ("Shift", "Umschalt", "Maj", "Mayús"),
         "Enter": ("Enter", "Entrée", "Invio", "Intro", "Eingabe")}

app = StickyNotesApp(sys.argv[:1])
# Settings with the three global shortcuts on, without touching GNOME.
app._ensure_global_hotkey = lambda *a, **k: None
hotkey.get_state = lambda hk: (True, hk.default_binding)
hotkey.is_supported = lambda: True
app._hotkey_enabled = app._hotkey_clip_enabled = app._hotkey_search_enabled = True
for code, _ in LANGUAGES:
    set_language(code)            # tr() is called at build time, so this is enough
    app.show_shortcuts()
    dlg = [w for w in app._open_windows if w.isVisible()][-1]
    caps = {l.text() for l in dlg.findChildren(QLabel) if "border-bottom:3px" in l.styleSheet()}
    texts = list(_TRANSLATIONS.get(code, {}).values()) if code != "en" else []
    for key, names in NAMES.items():
        used = {n for n in names for t in texts if re.search(r"(?<!\w)" + n + r"(?!\w)", t)}
        on_cap = {n for n in names if n in caps}
        check(f"[{code}] {key}: texts say {sorted(used) or '—'}, keycap says {sorted(on_cap)}",
              not used or used == on_cap)
    dlg.close(); QApplication.processEvents()
    # O-159: the hints in Settings named Shift in English while F1 said
    # "Umschalt" / "Maj".
    app.show_settings(); QApplication.processEvents()
    dlg = [w for w in app._open_windows if w.isVisible()][-1]
    hints = " ".join(l.text() for l in dlg.findChildren(QLabel) if "Super+" in l.text())
    want = ["Super+Alt+N", f"Super+{tr('Shift')}+N", f"Super+{tr('Shift')}+F"]
    check(f"[{code}] Settings name the keys as F1 does: {want}", all(k in hints for k in want),
          repr([w for w in hints.split() if w.startswith("Super+")]))
    dlg.close(); QApplication.processEvents()

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
