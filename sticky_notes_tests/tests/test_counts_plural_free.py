"""K-107: tr() has one form per sentence, so "{} active", "Exported {} note(s)"
gave wrong grammar in languages with several plural forms — the Manager footer
with one note read "1 aktivnih" (hr), "1 активных" (ru), "1 aktywnych" (pl).
Counts are now written as "label: number", which needs no agreement.

1. Static: no live tr() key uses the English "(s)" plural trick.
2. Real path, every language: with one active note the Manager footer, and the
   search match count, put every number after a colon."""
import sys, os, re, ast, glob, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_plural_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from PyQt6.QtWidgets import QMessageBox, QApplication
from PyQt6.QtCore import QEvent
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

plural = []
for f in glob.glob(os.path.join(_ROOT, "sticky_notes", "*.py")):
    for node in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                and node.args and isinstance(node.args[0], ast.Constant) and "(s)" in node.args[0].value):
            plural.append(f"{os.path.basename(f)}:{node.lineno}")
check("no tr() key uses '(s)'", not plural, ", ".join(plural))

def numbers_after_colon(text):
    nums = re.findall(r"\d+", text)
    return bool(nums) and len(re.findall(r"[:：]\s*\d+", text)) == len(nums)

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import set_language, LANGUAGES
app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app.create_new_note("kruh")
app.show_manager(); m = app._manager
def settle():
    for _ in range(3):
        QApplication.processEvents(); QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
for code, _ in LANGUAGES:
    set_language(code)
    m._search.setText("")
    m.refresh(); settle()
    footer = m._count_lbl.text()
    check(f"[{code}] footer {footer!r}", numbers_after_colon(footer))
    search = getattr(m, "_search", None)
    if search is not None:
        search.setText("kruh"); settle()
        cnt = m._count_lbl.text()
        check(f"[{code}] search count {cnt!r}", numbers_after_colon(cnt))
        search.setText(""); settle()
check("search box found", getattr(m, "_search", None) is not None)

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
