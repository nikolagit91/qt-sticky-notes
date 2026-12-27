"""Guard (review 2026-12 K-179, O-93): an export never replaces a file the save
dialog did not ask about.

The dialog asks about the name AS TYPED. The app then added the missing
extension — "report" became report.pdf — and an existing report.pdf was
overwritten without a word. Now the app asks itself when it added the
extension. The JSON exports (Settings, archive, one note) did not add theirs at
all, so the import dialog (*.json) did not list the file (O-93).

Path: the real exports; only the file dialog is faked (returns the typed name),
the question is the real message box, answered with its own buttons.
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtTest import QTest
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
_typed = [None]
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (_typed[0], ""))
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
n = app.create_new_note("sadržaj"); n.show(); QApplication.processEvents()
OLD = "korisnikova stara datoteka"

def run(export, typed, existing=(), answer=None):
    """→ (questions asked, the file names after, the file contents as bytes)"""
    d = tempfile.mkdtemp(dir=_SB)
    for e in existing:
        open(os.path.join(d, e), "w").write(OLD)
    _typed[0] = os.path.join(d, typed)
    asked, box = [], {}
    def reply():
        w = QApplication.activeModalWidget()
        if isinstance(w, QMessageBox):
            asked.append(w.text()); box["default"] = w.defaultButton() is w.button(QMessageBox.StandardButton.No)
            if answer == "Esc":
                QTest.keyClick(w, Qt.Key.Key_Escape)
            else:
                w.button(getattr(QMessageBox.StandardButton, answer or "No")).click()
    t = QTimer(); t.setInterval(50); t.timeout.connect(reply); t.start()
    export(); t.stop()
    return asked, sorted(os.listdir(d)), {f: open(os.path.join(d, f), "rb").read() for f in os.listdir(d)}, box

app.archived_notes.append({"id": "arh", "content": "<p>u arhivi</p>", "content_type": "html"})
rec = n.get_data()
exports = {"pdf": lambda: n._export_as("pdf"), "odt": lambda: n._export_as("odt"),
           "txt": lambda: n._export_as("txt"), "png": lambda: n._export_as("png")}
jsons = {"Settings": lambda: app._export_notes(None), "archive": lambda: app.export_archived_notes(None),
         "one note": lambda: app.export_single_note(rec, None)}
for label, ext, go in ([(f, f, g) for f, g in exports.items()] + [(f"json/{k}", "json", g) for k, g in jsons.items()]):
    full = f"izvjestaj.{ext}"; old = OLD.encode()
    asked, names, data, box = run(go, "izvjestaj", [full], "No")
    check(f"K-179 {label}: typed without extension, {full} exists → asked", len(asked) == 1 and full in asked[0], asked)
    check(f"K-179 {label}: No → the old file is untouched, nothing new", names == [full] and data.get(full) == old, names)
    check(f"K-179 {label}: No is the default button", box.get("default") is True)
    asked, names, data, _ = run(go, "izvjestaj", [full], "Esc")
    check(f"K-179 {label}: Esc = No", data.get(full) == old)
    asked, names, data, _ = run(go, "izvjestaj", [full], "Yes")
    check(f"K-179 {label}: Yes → replaced", names == [full] and data.get(full) not in (None, old), names)
    asked, names, data, _ = run(go, "izvjestaj")
    check(f"{label}: nothing there → saved as {full}, no question", names == [full] and not asked, (names, asked))
    asked, names, data, _ = run(go, full, [full])
    check(f"{label}: full name typed → the dialog already asked, no second question",
          not asked and data.get(full) != old, asked)
    asked, names, data, _ = run(go, f"IZVJESTAJ.{ext.upper()}")
    check(f"{label}: extension in capitals counts", names == [f"IZVJESTAJ.{ext.upper()}"], names)

# The name is plain text in the question, never HTML.
asked, *_ = run(exports["txt"], "<b>x", ["<b>x.txt"], "No")
check("the question shows the name as it is", asked and "<b>x.txt" in asked[0], asked)
shown = []
def fmt():
    w = QApplication.activeModalWidget()
    if isinstance(w, QMessageBox) and not shown: shown.append(w.textFormat())
t = QTimer(); t.setInterval(10); t.timeout.connect(fmt); t.start()
run(exports["txt"], "<b>x", ["<b>x.txt"], "No"); t.stop()
check("…as plain text", shown == [Qt.TextFormat.PlainText], shown)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
