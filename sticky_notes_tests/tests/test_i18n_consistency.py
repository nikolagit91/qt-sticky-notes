"""K-105 / K-106: translation text that is present but wrong.

1. Numbers: every number in the English source must appear in each translation
   (the Japanese UI-scale hint kept "70%" after the range became 100%–200%).
2. English leaking into a translation: a translation must not quote another
   UI label in ENGLISH when that label is translated in the same language
   (Croatian/Polish said „Enable code blocks”, Croatian „Toggle theme iz
   traya”), nor carry English GNOME paths/words ("GNOME Settings → Keyboard →
   Custom Shortcuts", "Niche").
3. K-112: in a non-Latin script (ru/zh/ja) a live text left exactly English is
   untranslated (Chinese export menu "Image (.png)"); only format/brand names
   and key names may stay. German low quotes „…” belong to de/hr/pl only
   (Italian used them in six texts; it writes «…»)."""
import ast, glob, os, re, sys, collections
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)
from sticky_notes.i18n import _TRANSLATIONS
from sticky_notes import shortcuts

# Keys the code actually looks up.
live = set()
for f in glob.glob(os.path.join(_ROOT, "sticky_notes", "*.py")):
    for node in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                and node.args and isinstance(node.args[0], ast.Constant)):
            live.add(node.args[0].value)
for title, rows in shortcuts.sections():
    live.add(title)
    for row in rows:
        live.add(row["label"]); live.add(row.get("hint", ""))
live |= set(shortcuts.SECTION_NOTES.values())

def numbers_ok(en, tr_text):
    want, got = collections.Counter(num.findall(en)), collections.Counter(num.findall(tr_text))
    if got == want:
        return True
    # "a minute" is spelled out in English; a language may write it as a digit.
    return bool(re.search(r"\ba minute\b", en)) and got == want + collections.Counter(["1"])

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

num = re.compile(r"\d+")
ENGLISH_WORDS = ["GNOME Settings", "Custom Shortcuts", "Niche"]
NON_LATIN = {"ru", "zh", "ja"}
MAY_STAY_ENGLISH = {"OpenDocument (.odt)", "PDF (.pdf)", "OpenDocument (*.odt)", "PDF (*.pdf)", "OK",
                    "Ctrl", "Shift", "Enter"}
LOW_QUOTES = {"de", "hr", "pl"}
for code, d in _TRANSLATIONS.items():
    # O-20: a key no code asks for any more (its English text was reworded) is
    # dead weight — 24 of them × 10 languages had piled up, 8 from K-107 alone.
    dead = [k for k in d if k not in live]
    check(f"[{code}] no dead keys (nothing looks them up)", not dead, repr([k[:40] for k in dead[:4]]) + f" … {len(dead)}")
    bad_num = [k for k, v in d.items() if k in live and not numbers_ok(k, v)]
    check(f"[{code}] numbers match the English source", not bad_num, repr([k[:40] for k in bad_num]))
    # labels of at least two words that this language translates differently
    labels = [k for k, v in d.items() if " " in k.strip() and len(k) <= 40 and v != k and "{" not in k]
    leaks = []
    for k, v in d.items():
        for lab in labels:
            if lab != k and lab in v:
                leaks.append(f"{lab!r} in {v[:50]!r}")
        for w in ENGLISH_WORDS:
            if w in v:
                leaks.append(f"{w!r} in {v[:50]!r}")
    check(f"[{code}] no untranslated English label inside a translation", not leaks, "; ".join(leaks[:4]))
    if code in NON_LATIN:
        same = [k for k, v in d.items() if k in live and v == k and k not in MAY_STAY_ENGLISH]
        check(f"[{code}] no live text left in English", not same, repr(same[:4]))
    if code not in LOW_QUOTES:
        low = [v[:50] for k, v in d.items() if k in live and "„" in v]
        check(f"[{code}] no German low quotes „…”", not low, repr(low[:3]))

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
