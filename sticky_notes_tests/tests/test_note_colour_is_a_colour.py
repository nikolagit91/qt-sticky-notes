"""Guard (review 2026-12 K-188): a note's colour from a file is only ever a colour.

It goes into style sheets as text. One with more in it ("#fff59d; background-image:
url(/dev/ptmx)" — an imported or damaged file) made Qt read that file every time
the Manager or the colour palette opened: the app froze for good.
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


import subprocess, time
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QDialog, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
PIPE, COUNT = os.path.join(_SB, "cijev"), os.path.join(_SB, "broj")
os.mkfifo(PIPE); open(COUNT, "w").close()
# A writer stands behind the pipe, so the old code doesn't hang: it is counted.
writer = subprocess.Popen(["sh", "-c", 'while :; do echo x > "$0" && echo r >> "$1"; sleep 0.1; done', PIPE, COUNT])
def reads():
    time.sleep(0.15); n = os.path.getsize(COUNT); open(COUNT, "w").close(); return n // 2
open(PIPE).read()
check("setup: the writer counts a read", reads() == 1)

BAD = f"#fff59d; background-image: url({PIPE})"
def rec(i, **k): return {"id": i, "content": f"<p>{i}</p>", "content_type": "html", "display_title": i, "geometry": [20, 20, 300, 200], **k}
for name, recs in (("notes", [rec("a", color=BAD, color_dark=BAD), rec("pink", color="#FCE4EC", color_dark="#2c3542"), rec("word", color="nije boja")]),
                   ("archived", [rec("b", color=BAD, color_dark=BAD)]), ("closed", [rec("c", color=BAD, color_dark=BAD), rec("num", color=7)])):
    json.dump(recs, open(os.path.join(_DATA, name + ".json"), "w"))
from sticky_notes import config
check("setup: the data files' names", {os.path.basename(p) for p in (config.DATA_FILE, config.ARCHIVE_FILE, config.TRASH_FILE)}
      == {"notes.json", "archived.json", "closed.json"}, (config.DATA_FILE, config.ARCHIVE_FILE, config.TRASH_FILE))
from sticky_notes.app import StickyNotesApp
from sticky_notes.theme import effective_note_color as eff
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
def pump():
    for _ in range(6): app.processEvents()
for theme in ("light", "dark"):
    app._apply_theme_live(theme); pump(); reads()
    app.show_manager(); pump(); app._manager.grab()
    for i in range(3): app._manager.tabs.setCurrentIndex(i); pump(); app._manager.grab()
    check(f"the Manager reads nothing ({theme})", reads() == 0)
    QTimer.singleShot(150, lambda: [w.grab() and w.close() for w in app.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible()])
    app.notes["a"]._open_color_palette(); pump()
    check(f"the colour palette reads nothing ({theme})", reads() == 0)
    app._manager.close()
check("a colour stays as it is", eff("#FCE4EC", "#2c3542", False) == "#FCE4EC" and eff("#FCE4EC", "#2c3542", True) == "#2c3542")
check("what is no colour: the default", [eff(v, v, d) for v in (BAD, "nije boja", 7, None, "") for d in (False, True)] == ["#fff59d", "#2b2b30"] * 5,
      [eff(v, v, False) for v in (BAD, "nije boja", 7, None, "")])
app._apply_theme_live("light"); pump()
check("a note with such a colour shows the default yellow", app.notes["word"].color == "#fff59d", app.notes["word"].color)
writer.kill()

print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
