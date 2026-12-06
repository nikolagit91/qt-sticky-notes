"""T3 (review 2026-12, prolaz 4): stare bilješke bez `content_type` se učitaju kakve jesu.

Starije verzije spremale su čisti tekst bez `content_type`; loader (note.py)
ga čita kao čisti tekst, osim ako počinje s „<” (stari HTML). Preživjeli
mutant P139 (`== "html"` → `!=`) učitao bi čisti tekst kao HTML: prijelomi
redova nestanu, „<b>” postane podebljanje — nijedan test nije učitavao takvu
bilješku.

Pravi put: notes.json na disku → pokretanje aplikacije (_load_notes).
"""
import sys, os, json, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

PLAIN = "prvi red\ndrugi red  <b>nije podebljano</b> & 5 < 7"
G = [100, 100, 300, 200]
json.dump([
    {"id": "plain-none", "content": PLAIN, "geometry": G},                     # bez ključa
    {"id": "plain-empty", "content": PLAIN, "content_type": "", "geometry": G}, # prazan ključ
    {"id": "old-html", "content": "<p>stari <b>HTML</b></p>", "geometry": G},   # stari HTML
    {"id": "html", "content": "<p>novi <i>HTML</i></p>", "content_type": "html", "geometry": G},
], open(os.path.join(_DATA, "notes.json"), "w", encoding="utf-8"))

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])

def bold_anywhere(note):
    doc = note.text_edit.document(); b = doc.begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            if it.fragment().charFormat().fontWeight() > 500:
                return True
            it += 1
        b = b.next()
    return False

for nid in ("plain-none", "plain-empty"):
    n = app.notes.get(nid)
    check(f"{nid}: učitana", n is not None)
    if n is None: continue
    check(f"{nid}: tekst točno kakav je bio (prijelom reda, < i & doslovno)",
          n.text_edit.toPlainText() == PLAIN)
    check(f"{nid}: „<b>” nije postao podebljan", not bold_anywhere(n))
n = app.notes.get("old-html")
check("stari HTML (počinje s <) učitan kao HTML", n is not None
      and n.text_edit.toPlainText() == "stari HTML" and bold_anywhere(n))
n = app.notes.get("html")
check("content_type html učitan kao HTML", n is not None and n.text_edit.toPlainText() == "novi HTML")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
