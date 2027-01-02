"""K-100: the F1 cheat-sheet must show its ROW labels and "↳" hints in the UI
language, not only the tab titles. Rows used to be QLabel(row["label"]) with no
tr(), and the hints went through tr() but had no translation keys, so in every
language the rows stayed English.

Real path: app started with language "hr" in settings.json → show_shortcuts()
→ every visible QLabel text is checked against the English catalog."""
import sys, os, tempfile, atexit, shutil, json
_SB = tempfile.mkdtemp(prefix="sn_f1tr_")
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

from PyQt6.QtWidgets import QMessageBox, QLabel, QApplication, QTabWidget
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes import shortcuts
from sticky_notes.i18n import get_language, tr

app = StickyNotesApp(sys.argv[:1])
check("app runs in Croatian", get_language() == "hr", get_language())

app.show_shortcuts()
dlg = [w for w in app._open_windows if w.isVisible()][-1]
QApplication.processEvents()
shown = {l.text() for l in dlg.findChildren(QLabel)}

labels = [r["label"] for _, rows in shortcuts.sections() for r in rows]
hints  = [r["hint"] for _, rows in shortcuts.sections() for r in rows if r.get("hint")]
eng_labels = sorted(l for l in labels if l in shown)
eng_hints  = sorted(h for h in hints if ("↳ " + h) in shown)
check(f"no English row label among {len(labels)}", not eng_labels, repr(eng_labels[:4]))
check(f"no English hint among {len(hints)}", not eng_hints, repr(eng_hints[:4]))

# T70 (review 2026-12): the tab titles and the notes above the rows too.
tabs = dlg.findChild(QTabWidget)
tab_texts = [tabs.tabText(i).replace("&&", "&") for i in range(tabs.count())]
titles = [t for t, _ in shortcuts.sections()]
check("tab titles in Croatian", tab_texts == [tr(t) for t in titles] and tab_texts != titles, repr(tab_texts))
for title, text in shortcuts.SECTION_NOTES.items():
    check(f"note on the {title} tab in Croatian", tr(text) in shown and text not in shown, text)

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
