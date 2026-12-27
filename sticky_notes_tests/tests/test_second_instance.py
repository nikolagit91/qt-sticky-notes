"""The global shortcuts reach the running app (review 2026-12 T45).

GNOME starts `python3 -m sticky_notes --new-note` (--new-note-from-clipboard,
--search, or nothing for a plain re-launch): a SECOND process, which has to see
that the app already runs, hand its wish over the session bus and leave without
opening anything itself. Nothing tested that route with two real processes.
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
from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp

# What __main__ does, minus its forced xcb platform. Reports what it became.
CHILD = """
import sys
sys.argv = ["sticky_notes"] + sys.argv[1:]
from sticky_notes import ipc
sent = []
real = ipc.SingleInstance._send
ipc.SingleInstance._send = lambda self, m: sent.append((m, real(self, m))) or sent[-1][1]
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv)
print("SECONDARY" if app._is_secondary else "PRIMARY", sent, flush=True)
"""
ENV = dict(os.environ, PYTHONPATH=sys.path[0])
def second(*args):
    """Run a second instance while this one keeps its event loop going."""
    p = subprocess.Popen([sys.executable, "-c", CHILD, *args], env=ENV, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True)
    end = time.monotonic() + 30
    while p.poll() is None and time.monotonic() < end:
        pump(); time.sleep(0.01)
    if p.poll() is None: p.kill()
    out = p.communicate()[0]
    for _ in range(20): pump()
    return [l for l in out.splitlines() if l.startswith(("SECONDARY", "PRIMARY"))], p.returncode

pump = lambda: None

# Nobody owns the name → an ordinary first start.
out, rc = second("--new-note")
check("nobody runs yet → an ordinary first start", out == ["PRIMARY []"], out)

# Someone owns it but doesn't answer (the app is just closing): step back, know
# that the message was not delivered, don't crash.
owner = subprocess.Popen([sys.executable, "-c", """
import sys
from PyQt6.QtCore import QCoreApplication
from PyQt6.QtDBus import QDBusConnection
from sticky_notes.config import DBUS_SERVICE
a = QCoreApplication([])
print(QDBusConnection.sessionBus().registerService(DBUS_SERVICE), flush=True)
a.exec()
"""], env=ENV, stdout=subprocess.PIPE, text=True)
check("setup: another process owns the name", owner.stdout.readline().strip() == "True")
out, rc = second("--new-note")
check("the owner doesn't answer → steps back, reports it was not delivered",
      out == ["SECONDARY [('NewNote', False)]"] and rc == 0, (out, rc))
owner.kill(); owner.wait()

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
pump = app.processEvents
check("setup: this one is the running app", app._ipc.is_primary and app._ipc._connected and app._ipc._service is not None)
for _ in range(5): app.processEvents()
first = list(app.notes.values())[0]

before = set(app.notes)
out, rc = second("--new-note")
check("--new-note: the second one steps back and its message arrived", out == ["SECONDARY [('NewNote', True)]"] and rc == 0, (out, rc))
check("--new-note: one new note in the running app", len(set(app.notes) - before) == 1, len(app.notes))

app.clipboard().setText("iz međuspremnika")
before = set(app.notes)
out, rc = second("--new-note-from-clipboard")
check("--new-note-from-clipboard: message arrived", out == ["SECONDARY [('NewNoteFromClipboard', True)]"], out)
new = [app.notes[i] for i in set(app.notes) - before]
check("…a new note with the clipboard's text", [n.text_edit.toPlainText() for n in new] == ["iz međuspremnika"])

before = set(app.notes)
out, rc = second("--search")
check("--search: message arrived", out == ["SECONDARY [('Search', True)]"], out)
p = getattr(app, "_search_palette", None)
check("…the search opens, no new note", p is not None and p.isVisible() and set(app.notes) == before)

first.hide_note() if hasattr(first, "hide_note") else first.hide()
check("setup: a note is hidden", not first.isVisible())
out, rc = second()
check("a plain re-launch: message arrived", out == ["SECONDARY [('Raise', True)]"], out)
check("…the running app shows its notes, no new one", first.isVisible() and set(app.notes) == before)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
# Straight out: Python's own teardown crashed in half of the runs, after ALL PASS —
# the last step is a Show All, whose click listener is switched off by aboutToQuit (O-118),
# and this test never runs the event loop that sends it.
sys.stdout.flush(); os._exit(1 if fails else 0)
