"""O-8 / O-17: user-visible text passed straight to a Qt text API without tr()
stays English in every language — the Manager's "Show Note" tooltip (its pair
"Hide Note" was translated), the colour dialog title "Pick a Colour", the JSON
export/import file dialogs ("Export Notes", "Import Notes", "JSON Files").

Static guard over the package: a string literal used as (part of) the text
argument of a Qt text sink must be inside tr(), unless it is in the short list
of deliberately untranslated strings below."""
import ast, glob, os, sys
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SINKS = {"setToolTip", "setWindowTitle", "setText", "setPlaceholderText", "setInformativeText",
         "QLabel", "QPushButton", "QCheckBox", "QRadioButton", "QAction", "addAction", "addTab",
         "addItem", "getColor", "getSaveFileName", "getOpenFileName", "warning", "information",
         "question", "critical"}
# Deliberately not translated: brand, glyph samples, input mask, unit suffix.
ALLOWED = {"Sticky Notes", "Aa", "Sans", "#RRGGBB", " px"}

def literals(node):
    """String constants that become displayed text: the arg itself, parts of a
    concatenation / f-string, either branch of a conditional. Calls (tr(),
    strftime(), …) and subscripts are not descended into."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node
    elif isinstance(node, ast.JoinedStr):
        for v in node.values:
            yield from literals(v)
    elif isinstance(node, ast.BinOp):
        yield from literals(node.left); yield from literals(node.right)
    elif isinstance(node, ast.IfExp):
        yield from literals(node.body); yield from literals(node.orelse)

found = []
for f in sorted(glob.glob(os.path.join(_ROOT, "sticky_notes", "*.py"))):
    if f.endswith("i18n.py"):
        continue
    for node in ast.walk(ast.parse(open(f, encoding="utf-8").read(), f)):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
        if name not in SINKS:
            continue
        # addItem(text, userData): only the first argument is shown.
        args = node.args[:1] if name == "addItem" else list(node.args) + [k.value for k in node.keywords]
        for a in args:
            for c in literals(a):
                s = c.value
                if not any(ch.isalpha() for ch in s) or s in ALLOWED or s.lstrip().startswith("<") \
                        or "style=" in s or s.startswith(("</", ";")):
                    continue
                found.append(f"{os.path.basename(f)}:{c.lineno} {name}: {s!r}")

for x in found:
    print("  FAIL  ", x)
if found:
    print(f"\n{len(found)} FAIL"); sys.exit(1)
print("  PASS   every literal UI text goes through tr()\n\nALL PASS"); sys.exit(0)
