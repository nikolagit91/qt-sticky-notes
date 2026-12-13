"""Guard (review 2026-12 T16, T17): the safety nets around saving.

T16 — the periodic autosave (30 s) really runs and writes. It is the only thing
      that saves an edit nothing else scheduled; mutating it away (no start /
      no connect) went unnoticed by the whole suite.
T17 — SIGTERM and SIGINT (logout, `kill`, Ctrl+C) save everything and END the
      event loop; Quit's own quit() call was not guarded either.
      Each signal runs in a child process: a real os.kill() on a running app.
"""
import sys, os, json, tempfile, atexit, shutil, signal, subprocess

CHILD = len(sys.argv) > 1 and sys.argv[1] == "child"
# the child gets its own sandbox from the parent (SN_TEST_CHILD_HOME)
_SB = os.environ["SN_TEST_CHILD_HOME"] if CHILD else tempfile.mkdtemp(prefix="sn_test_")
if not CHILD:
    atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE

def on_disk(nid, path=DATA_FILE):
    for d in json.load(open(path, encoding="utf-8")):
        if d["id"] == nid:
            return d["content"]
    return ""

if CHILD:
    # type, then send ourselves the signal 100 ms later — before any scheduled save
    sig = getattr(signal, sys.argv[2])
    app = StickyNotesApp(sys.argv[:1])
    note = next(iter(app.notes.values()))
    # a second visible note: with ONE, Qt's quit() ends the loop whatever the
    # notes do — with two, a note refusing quit()'s close kept the app running
    # (O-51 regression, user on GNOME 2026-12-11)
    app.create_new_note()
    def go():
        note.text_edit.setFocus()
        QTest.keyClicks(note.text_edit, "PRIJE-SIGNALA")
        QTimer.singleShot(100, lambda: os.kill(os.getpid(), sig))
    QTimer.singleShot(1500, go)
    # A Python signal handler runs when Python code next runs; keep a tick going
    # so the test doesn't depend on which timer comes first (O-40).
    tick = QTimer(); tick.timeout.connect(lambda: None); tick.start(50)
    QTimer.singleShot(10000, lambda: (print("CHILD: petlja nije zavrsila"), os._exit(3)))
    app.exec()
    print("CHILD-ID", note.note_id, flush=True)
    os._exit(0)

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

# ── T16: autosave ────────────────────────────────────────────────────────────
app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
note = next(iter(app.notes.values()))
pump(1500)
check("T16: autosave timer radi, svakih 30 s",
      app._autosave_timer.isActive() and app._autosave_timer.interval() == 30000)
# An edit nothing else will save (the per-note debounce cancelled, as a closed
# window used to do): only the autosave can write it. Shorten its period —
# setInterval keeps a running timer running and never starts a stopped one.
note.text_edit.setPlainText("SAMO-AUTOSAVE")
note._save_timer.stop(); app._global_save_timer.stop()
app._autosave_timer.setInterval(300)
pump(900)
check("T16: autosave zapisao izmjenu koju nista drugo nije zakazalo",
      "SAMO-AUTOSAVE" in on_disk(note.note_id))

# ── T17: SIGTERM / SIGINT in a real running app ──────────────────────────────
for sig in ("SIGTERM", "SIGINT"):
    home = os.path.join(_SB, "child_" + sig)
    os.makedirs(os.path.join(home, ".local", "share", "sticky_notes"))
    env = dict(os.environ, SN_TEST_CHILD_HOME=home)
    # its own session bus: on ours the child would be a "second instance" and
    # forward to this (blocked) process instead of running
    p = subprocess.run(["dbus-run-session", "--", sys.executable, "-u",
                        os.path.abspath(__file__), "child", sig],
                       env=env, capture_output=True, text=True, timeout=30)
    out = p.stdout
    nid = next((l.split()[1] for l in out.splitlines() if l.startswith("CHILD-ID")), None)
    check(f"T17: {sig} zavrsi petlju (izlaz 0, ne istek vremena)", p.returncode == 0 and nid is not None)
    if p.returncode != 0:
        print("        ", (out + p.stderr)[-400:])
    child_file = os.path.join(home, ".local", "share", "sticky_notes", "notes.json")
    check(f"T17: {sig} spremi utipkano prije izlaza",
          nid is not None and "PRIJE-SIGNALA" in on_disk(nid, child_file))
    saved = json.load(open(child_file, encoding="utf-8")) if os.path.exists(child_file) else []
    check(f"T17: {sig} s 2 vidljive biljeske ne sakrije nijednu",
          len(saved) == 2 and not any(d.get("hidden") for d in saved))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
