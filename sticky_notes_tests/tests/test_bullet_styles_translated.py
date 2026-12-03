"""K-101: the list-style picker (Disc / Square / Decimal / Lower alpha / Lower
roman) must be in the UI language. The labels lived in a CLASS attribute,
StickyNote.BULLET_STYLES = [(tr("●  Disc"), …)], so tr() ran when note.py was
imported — before the app read the saved language and called set_language().
The translations existed but were never shown.

Two checks: (1) the real path — app started in Croatian, bullet button's picker
offers the Croatian labels; (2) a guard for the whole class of bug — no tr()
call in the package runs at import time (module or class body, default args)."""
import sys, os, ast, glob, tempfile, atexit, shutil, json
_SB = tempfile.mkdtemp(prefix="sn_bstyles_")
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
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from PyQt6.QtWidgets import QMessageBox, QApplication, QDialog, QPushButton
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

# (2) static guard: every tr() must sit inside a function body (runs at call time).
eager = []
for f in sorted(glob.glob(os.path.join(_ROOT, "sticky_notes", "*.py"))):
    tree = ast.parse(open(f, encoding="utf-8").read(), f)
    lazy = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for stmt in (node.body if isinstance(node.body, list) else [node.body]):
                lazy.update(id(n) for n in ast.walk(stmt))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "tr" and id(node) not in lazy):
            eager.append(f"{os.path.basename(f)}:{node.lineno}")
check("no tr() runs at import time", not eager, ", ".join(eager))

# (1) real path
offered = []
def fake_exec(dlg):
    offered[:] = [b.text() for b in dlg.findChildren(QPushButton)]
    return QDialog.DialogCode.Rejected
QDialog.exec = fake_exec

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import tr
app = StickyNotesApp(sys.argv[:1])
n = app.create_new_note("")
QApplication.processEvents()
n._open_bullet_picker()
want = [tr(s) for s in ("●  Disc", "▪  Square", "1.  Decimal", "a.  Lower alpha", "i.  Lower roman")]
check("Croatian translations differ from English", want[0] != "●  Disc", want[0])
check("picker offers the Croatian style labels", offered[:5] == want, f"offered={offered[:5]}")

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
