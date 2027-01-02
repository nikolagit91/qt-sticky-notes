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
   and key names may stay. Low quotes („) belong to de/hr/pl only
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
# Note colour names: dict keys the picker shows through tr(name) (K-278).
for node in ast.walk(ast.parse(open(os.path.join(_ROOT, "sticky_notes", "note.py"), encoding="utf-8").read())):
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in ("NOTE_COLORS", "DARK_NOTE_COLORS"):
        live |= {k.value for k in node.value.keys}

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
        check(f"[{code}] no low quotes („)", not low, repr(low[:3]))

# K-279: the slider is opacity (100 % = solid paper); four languages named it
# by the opposite, transparency ("Prozirnost pozadine 100%").
OPPOSITE = re.compile(r"\bprozirn|transparen|przezroczyst|\bпрозрачн|(?<!不)透明|(?<!不)透過", re.I)
for code, d in _TRANSLATIONS.items():
    check(f"[{code}] \"Background opacity\" doesn't say transparency: {d['Background opacity']!r}",
          not OPPOSITE.search(d["Background opacity"]))

# O-161: one way of addressing the user, one kind of quotation marks per
# language, and a file named in the masculine where the language's word is.
OTHER_ADDRESS = {"hr": r"\bProvjeri\b|\bpovuci\b",   # povuci: O-168
                  "de": r"\b(Prüfen|Legen|Starten|Klicken|Drücken) Sie\b",
                 "es": r"\b(Compruebe|Pulse|Haga|Reinicie|Libere|Mueva)\b"}
for code, pat in OTHER_ADDRESS.items():
    hit = [v[:60] for v in _TRANSLATIONS[code].values() if re.search(pat, v)]
    check(f"[{code}] the user is addressed one way", not hit, repr(hit))
for code, d in _TRANSLATIONS.items():
    # German closes „…“ with U+201C, Croatian and Polish „…” with U+201D (O-164).
    foreign = "“”" if code == "pt" else '"' + ("“”" if code in ("es", "it", "fr", "ru") else
                                               "”" if code == "de" else "“" if code in LOW_QUOTES else "")
    hit = [v[:60] for v in d.values() if any(q in v for q in foreign)]
    check(f"[{code}] one kind of quotation marks", not hit, repr(hit))
DAMAGED = ('"{name}" could not be read and was restored from the backup of {when}.',
           '"{name}" could not be read and no valid backup was found.')
FEMININE = {"pt": r"\b(lida|foi restaurada)\b", "it": r"leggerla|stata ripristinata", "pl": r"\bją\b", "ru": r"\bона\b"}
for code, pat in FEMININE.items():
    hit = [_TRANSLATIONS[code][k][:60] for k in DAMAGED if re.search(pat, _TRANSLATIONS[code][k])]
    check(f"[{code}] the damaged file is masculine", not hit, repr(hit))

# O-162: the F1 tab "Global" is about the GLOBAL shortcuts; ru and ja named it "General".
for code, d in _TRANSLATIONS.items():
    check(f"[{code}] the Global tab is named as the shortcuts are: {d['Global']!r}",
          d["Global"][:4].lower() in d["Global shortcut for new note"].lower())

# O-165: small things written two ways within one language.
curly = [k[:60] for k in live if "“" in k or "”" in k]
check("[en] one kind of quotation marks", not curly, repr(curly))
EXPORT_HINT = next(k for k in live if k.startswith("Export writes a portable JSON"))
for code, d in _TRANSLATIONS.items():
    check(f"[{code}] the export hint names the button as it is: {d['Export All']!r}", d["Export All"] in d[EXPORT_HINT])
pt_all = [_TRANSLATIONS["pt"][k] for k in ("Show All", "Hide All", "Lock All", "Unlock All", "Restore All", "Delete All", "Export All")]
check("[pt] the buttons for all notes say \"todas\"", all(v.endswith(" todas") for v in pt_all), repr(pt_all))
hit = [v[:60] for v in _TRANSLATIONS["hr"].values() if re.search(r"\bponovo\b", v, re.I)]
check("[hr] \"ponovno\", not \"ponovo\"", not hit, repr(hit))
hit = [v[:60] for v in _TRANSLATIONS["hr"].values() if re.search(r"\bpređ", v, re.I)]
check("[hr] \"prijeđite\", not \"pređite\" (O-168)", not hit, repr(hit))
hit = [v[:60] for v in _TRANSLATIONS["zh"].values() if re.search(r"\s“|”\s", v)]
check("[zh] no space around quotation marks", not hit, repr(hit))
# O-167: the question's title is the button that opened it; Chinese and Japanese
# write the full-width colon after their own words.
for code, d in _TRANSLATIONS.items():
    button, title = d["Restore from Backup…"], d["Restore from Backup"]
    check(f"[{code}] \"Restore from Backup\" is named as its button: {title!r}", title + "…" == button, button)
for code in ("zh", "ja"):
    hit = [v[:60] for v in _TRANSLATIONS[code].values() if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]:", v)]
    check(f"[{code}] one kind of colon", not hit, repr(hit))

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
