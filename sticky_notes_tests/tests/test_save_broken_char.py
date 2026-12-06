"""K-124 (review 2026-12, prolaz 4, češalj 2): polovica emojija ne smije
zaustaviti spremanje.

Neparni UTF-16 surogat („polovica emojija”) se ne može zapisati u UTF-8:
`json.dump(..., ensure_ascii=False)` je pucao usred pisanja i NIJEDNA bilješka
se više nije spremala, dok je korisnik dobivao „Saving failed — provjeri disk”.
Izmjereno (p4/c2/probe_surogat*.log): lijepljen HTML s `&#55357;`, uvoz JSON-a
s `\\ud83d`; bilješka maknuta u smeće + Quit → nestala posvuda.
Sad (korisnik 2026-12-06, „sve po preporuci”): svi zapisi JSON-a idu kroz jedan
pomoćnik koji takav znak zamijeni s „�” (U+FFFD); ostalo netaknuto.

Pravi ulazi: lijepljenje (`insertFromMimeData`), pravo tipkanje → timer
spremanja, premještanje u smeće/arhivu, „Quit”, uvoz i izvoz (glumljeni
dijalog datoteke).
"""
import sys, os, json, tempfile, atexit, shutil, gc
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication, QFileDialog
from PyQt6.QtCore import QMimeData, QEventLoop, QTimer
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)   # npr. „Export Failed” (modalno bi zaglavilo test)
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
EXPORT = os.path.join(_SB, "izvoz.json")
IMPORT = os.path.join(_SB, "uvoz.json")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (EXPORT, ""))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (IMPORT, ""))
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE, TRASH_FILE, ARCHIVE_FILE

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
app._autosave_timer.stop()

def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
    gc.collect(); QApplication.processEvents()

def warnings():
    out = [w.windowTitle() for w in QApplication.topLevelWidgets()
           if isinstance(w, QMessageBox) and w.isVisible()]
    for w in QApplication.topLevelWidgets():
        if isinstance(w, QMessageBox): w.close()
    return out

def read(path):
    """Datoteka mora biti ispravan UTF-8 JSON (inače je spremanje propalo)."""
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return None

def has(path, text):
    d = read(path)
    return d is not None and any(text in json.dumps(x, ensure_ascii=False) for x in d)

def paste_broken(note, word):
    md = QMimeData(); md.setHtml(f"<p>{word} &#55357; kraj</p>")
    note.text_edit.setFocus(); note.text_edit.insertFromMimeData(md)

for e in list(app.notes.values()):
    app.move_note_to_trash(e.note_id)
app.empty_trash()
good = app.create_new_note("DOBRA")
bad = app.create_new_note("")
pump(1800); warnings()

# ── lijepljenje pokvarenog emojija + tipkanje u DRUGOJ bilješci ───────────────
paste_broken(bad, "LIJEPLJENO")
good.text_edit.setFocus(); good.text_edit.textCursor().insertText(" IZMJENA")
pump(1800)
check("izmjena u drugoj bilješci stigne na disk", has(DATA_FILE, "IZMJENA"))
check("bilješka s polovicom emojija spremljena", has(DATA_FILE, "LIJEPLJENO"))
check("polovica emojija zapisana kao „�”", has(DATA_FILE, "LIJEPLJENO � kraj"))
check("bez upozorenja „Saving failed”", warnings() == [])

# ── smeće, arhiva, Quit ────────────────────────────────────────────────────────
app.move_note_to_trash(bad.note_id)
check("u smeću: bilješka zapisana u closed.json", has(TRASH_FILE, "LIJEPLJENO"))
bad2 = app.create_new_note(""); paste_broken(bad2, "ARHIVIRANO")
app.archive_note(bad2.note_id)
check("u arhivi: bilješka zapisana u archived.json", has(ARCHIVE_FILE, "ARHIVIRANO"))

# ── izvoz ──────────────────────────────────────────────────────────────────────
bad3 = app.create_new_note(""); paste_broken(bad3, "IZVEZENO")
app._export_notes(None)
check("izvoz: ispravan UTF-8 JSON s bilješkom", has(EXPORT, "IZVEZENO"))

# ── uvoz JSON-a s \\ud83d ──────────────────────────────────────────────────────
open(IMPORT, "w", encoding="utf-8").write(
    '[{"id": "u", "content": "UVEZENO \\ud83d kraj", "geometry": [100, 100, 300, 200]}]')
app._import_notes(None)
pump(1800)
check("uvoz: notes.json se i dalje sprema, s uvezenom bilješkom", has(DATA_FILE, "UVEZENO"))

app.quit_app()
check("Quit: sve tri datoteke ispravne i potpune",
      has(DATA_FILE, "DOBRA") and has(DATA_FILE, "IZMJENA") and has(TRASH_FILE, "LIJEPLJENO")
      and has(ARCHIVE_FILE, "ARHIVIRANO"))
check("nema zaostalih .tmp", not any(f.endswith(".tmp") for f in os.listdir(os.path.dirname(DATA_FILE))))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
