"""Guard (review 2026-12 K-167): Settings' "Restart now" applies the staged
language / UI scale only once the restart really happens.

While the notes can't be saved, Restart asks "Close Sticky Notes anyway?"
(O-67). The staged language and scale used to be applied — and the language
switched live — BEFORE that question: answering "No" left the app half in the
new language, the question itself came in it, and closing Settings no longer
discarded the change. Now "No" leaves everything as it was; "Yes" applies,
saves and relaunches.
Path: real Settings clicks (language combo, "+", "Restart now"), saving made
to fail with a read-only data folder; the relaunch is intercepted.
"""
import sys, os, json, tempfile, atexit, shutil, subprocess
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: (os.chmod(os.path.join(_SB, ".local", "share", "sticky_notes"), 0o755),
                         shutil.rmtree(_SB, ignore_errors=True)))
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

from PyQt6.QtWidgets import QDialog, QPushButton, QComboBox, QMessageBox
from PyQt6.QtTest import QTest
answer = {"btn": QMessageBox.StandardButton.No}
asked = []
QMessageBox.exec = lambda self, *a, **k: (asked.append(self.text()), answer["btn"])[1]
_Popen = subprocess.Popen
relaunched = []
def _fake_popen(*a, **k):
    if "sticky_notes" in str(a):
        relaunched.append(a); return None
    return _Popen(*a, **k)
subprocess.Popen = _fake_popen

from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_DIR, SETTINGS_FILE
from sticky_notes import i18n
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
quits = []
app.quit = lambda: quits.append(1)
app._language = "en"; i18n.set_language("en"); app._ui_scale = 1.0
QTest.qWait(300)

def settings():
    return [w for w in app._open_windows if isinstance(w, QDialog)
            and w.windowTitle() == tr("Settings")][-1]

def stage_de_and_bigger(dlg):
    lc = next(c for c in dlg.findChildren(QComboBox) if c.findData("de") >= 0)
    lc.setCurrentIndex(lc.findData("de"))
    next(b for b in dlg.findChildren(QPushButton) if b.text() == "+").click()

os.chmod(DATA_DIR, 0o555)                     # the notes can no longer be written
note = next(iter(app.notes.values()))
note.text_edit.insertPlainText("x")
app._do_save()
check("spremanje ne uspijeva", bool(app._failed_writes))

# ── "Restart now" → "No": nothing applied ────────────────────────────────────
app.show_settings(); QTest.qWait(200)
dlg = settings()
stage_de_and_bigger(dlg)
next(b for b in dlg.findChildren(QPushButton) if b.text() == tr("Restart now")).click()
QTest.qWait(100)
check("pitanje „Close anyway?” postavljeno", len(asked) == 1)
check("K-167: pitanje je još na starom jeziku (engleski)",
      asked[-1:] == ["Your latest changes could not be saved. Close Sticky Notes anyway?"])
check("„No”: nema restarta", not relaunched and not quits)
check("K-167: „No”: jezik nije primijenjen", app._language == "en" and i18n.get_language() == "en")
check("K-167: „No”: skala nije primijenjena", app._ui_scale == 1.0)
check("„No”: promjena i dalje čeka u Postavkama",
      app._pending_language == "de" and abs((app._pending_ui_scale or 0) - 1.1) < 1e-9)

dlg.close(); QTest.qWait(200)
app.show_settings(); QTest.qWait(200)
dlg = settings()
lc = next(c for c in dlg.findChildren(QComboBox) if c.findData("de") >= 0)
check("K-167: zatvaranje Postavki odbacuje promjenu (ponovo engleski)",
      dlg.windowTitle() == "Settings" and lc.currentData() == "en")

# ── "Restart now" → "Yes": applied, saved, relaunched ────────────────────────
stage_de_and_bigger(dlg)
os.chmod(DATA_DIR, 0o755)                     # let the settings reach the disk…
answer["btn"] = QMessageBox.StandardButton.Yes
app._failed_writes.add(os.path.join(DATA_DIR, "notes.json"))   # …but still ask
app._do_save = lambda *a, **k: None
next(b for b in dlg.findChildren(QPushButton) if b.text() == tr("Restart now")).click()
QTest.qWait(100)
check("„Yes”: restart pokrenut", bool(relaunched) and bool(quits))
check("„Yes”: jezik i skala primijenjeni",
      app._language == "de" and abs(app._ui_scale - 1.1) < 1e-9)
saved = json.load(open(SETTINGS_FILE, encoding="utf-8"))
check("„Yes”: jezik i skala spremljeni na disk",
      saved.get("language") == "de" and abs(saved.get("ui_scale", 0) - 1.1) < 1e-9)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
