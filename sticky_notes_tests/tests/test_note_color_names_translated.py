"""K-278: the tooltips over the note colour swatches ("Yellow", "Charcoal"…) were
English in every language: the name is a dict key, shown without tr(), and the
literal scan only sees literals.

Real path: open the picker in every language, in light and dark mode, and read
the tooltips."""
import sys, os, tempfile, atexit, shutil, json
_SB = tempfile.mkdtemp(prefix="sn_colname_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
with open(os.path.join(_DATA, "settings.json"), "w") as fh:
    json.dump({"language": "hr"}, fh)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtWidgets import QMessageBox, QDialog, QPushButton
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + str(detail)) if detail != "" and not cond else ''}")
    if not cond: fails.append(name)

shown = []
def fake_exec(self):
    shown.append([b.toolTip() for b in self.findChildren(QPushButton) if b.toolTip()])
    return QDialog.DialogCode.Rejected
QDialog.exec = fake_exec

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import tr, set_language, LANGUAGES, _TRANSLATIONS
app = StickyNotesApp(sys.argv[:1])
n = app.create_new_note("x")

def swatches(theme):
    app._theme = theme
    shown.clear(); n._open_color_palette()
    return list(n._note_palette()), [t for t in shown[0] if t != tr("Click to open colour picker")]

names, tips = swatches("light")
check("Croatian: the yellow swatch says Žuta", tips[0] == "Žuta", tips)
for code, _ in LANGUAGES:
    set_language(code)
    for theme in ("light", "dark"):
        names, tips = swatches(theme)
        want = names if code == "en" else [_TRANSLATIONS[code].get(x) for x in names]
        check(f"[{code}] {theme}: {len(names)} names in the app's language", tips == want, tips)
        check(f"[{code}] {theme}: no two swatches share a name", len(set(tips)) == len(names) == 8, tips)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
