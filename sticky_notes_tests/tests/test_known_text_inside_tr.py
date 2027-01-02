"""T69 (review 2026-12, pass 9): an English text that HAS a translation may
stand in the code only inside tr(). test_ui_literals_translated looks at known
calls (setText, QLabel…), so a tr() dropped from a list, a tuple or a variable
went unnoticed: the whole tray menu, "Untitled", warnings (46 of 334 places).

Not checked: shortcuts.py (data, translated when the cheat-sheet is drawn:
test_shortcuts_translated) and dict keys (looked up, not shown: note colours
have test_note_color_names_translated, key names test_shortcut_key_names)."""
import ast, glob, os, sys
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)
from sticky_notes.i18n import _TRANSLATIONS

known = set().union(*_TRANSLATIONS.values())
found, inside = [], 0
for f in sorted(glob.glob(os.path.join(_ROOT, "sticky_notes", "*.py"))):
    if os.path.basename(f) in ("i18n.py", "shortcuts.py"):
        continue
    tree = ast.parse(open(f, encoding="utf-8").read(), f)
    fine = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr":
            fine |= {id(x) for x in ast.walk(node)}
            inside += 1
        elif isinstance(node, ast.Dict):
            fine |= {id(k) for k in node.keys}
    found += [f"{os.path.basename(f)}:{n.lineno} {n.value[:60]!r}" for n in ast.walk(tree)
              if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in known and id(n) not in fine]

for x in found:
    print("  FAIL   without tr():", x)
if inside < 300:
    found.append("scan"); print(f"  FAIL   the scan sees only {inside} tr() calls")
if found:
    print(f"\n{len(found)} FAIL"); sys.exit(1)
print(f"  PASS   every translated text stands inside tr() ({inside} calls)\n\nALL PASS"); sys.exit(0)
