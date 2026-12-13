"""Guard (review 2026-12 O-51, user decision A 2026-12-11): closing a note's
window from outside the app (Alt+F4, the WM's close) does exactly what the
note's own ✕ button does — hide it, remember that, save.

Before: closeEvent stopped every timer and let Qt hide the window. Text typed
within 0.6 s was not written until the 30 s autosave (the pending save was
cancelled), and _hidden stayed False: the Manager showed the note as visible
and it reappeared at the next start.
Path: the note's closeEvent with a SPONTANEOUS close event — what the WM's
close request (WM_DELETE_WINDOW, Alt+F4) delivers on real xcb (measured:
probe_close_origin_xcb.py). A headless test can't get the window system to
send one, so the event's spontaneous() is the one faked thing; the text is
typed with real key clicks.
A NON-spontaneous close (Qt's quit() closing every window) must be accepted —
refusing it kept the app running and hid a note per Quit (regression found on
GNOME 2026-12-11; test_quit_with_visible_notes.py guards the whole Quit).
K-165: on a LOCKED note ✕ is disabled, so Alt+F4 does nothing either.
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
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtTest import QTest
from PyQt6 import sip
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False

def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()

def on_disk(nid):
    return next(d for d in json.load(open(DATA_FILE, encoding="utf-8")) if d["id"] == nid)

note = app.create_new_note(); pump(1500)
nid = note.note_id
note.text_edit.setFocus()
QTest.keyClicks(note.text_edit, "IZMJENA")           # real typing
pump(100)
class WmClose(QCloseEvent):
    """A close event as the window system delivers it (Alt+F4)."""
    def spontaneous(self):
        return True

# quit()'s close (not spontaneous) is accepted and leaves the note alone
ev = QCloseEvent()
note.closeEvent(ev)
check("zatvaranje iz aplikacije (quit) prihvaceno, biljeska ne postaje skrivena",
      ev.isAccepted() and note._hidden is False and note.isVisible())

ev = WmClose()
note.closeEvent(ev)                                  # = Alt+F4 / WM close request
check("Alt+F4: zatvaranje odbijeno (widget ostaje)", not ev.isAccepted())
check("O-51: biljeska nije vidljiva", not note.isVisible())
check("O-51: biljeska zapamcena kao skrivena (_hidden)", note._hidden is True)
check("O-51: widget ziv i biljeska i dalje aktivna", not sip.isdeleted(note) and nid in app.notes)
pump(2000)                                           # well under the 30 s autosave
d = on_disk(nid)
check("O-51: utipkano spremljeno za ~1 s (spremanje nije ponisteno)", "IZMJENA" in d["content"])
check("O-51: skrivenost spremljena (vrijedi i nakon ponovnog pokretanja)", d.get("hidden") is True)

# same as the ✕ button
other = app.create_new_note(); pump(200)
other.btn_close.click(); pump(1500)
check("gumb ✕ i Alt+F4 isti ishod", other._hidden is True and not other.isVisible()
      and on_disk(other.note_id).get("hidden") is True)

# un-hiding works as for ✕ (Show All brings it back)
app.show_all_notes(); pump(200)
check("Show All vrati biljesku zatvorenu s Alt+F4", note.isVisible() and note._hidden is False)

# K-165: a LOCKED note's ✕ is disabled — Alt+F4 (= ✕) must not hide it either
locked = app.create_new_note(); pump(200)
locked.toggle_lock(True)
locked.btn_close.click(); pump(100)
check("K-165: zakljucana — ✕ je ne sakrije (polaziste)", locked.isVisible() and not locked._hidden)
ev = WmClose()
locked.closeEvent(ev)
pump(1500)
check("K-165: zakljucana — Alt+F4 je ne sakrije (isto kao ✕)",
      locked.isVisible() and locked._hidden is False and not ev.isAccepted())
check("K-165: zakljucana — na disku nije skrivena", on_disk(locked.note_id).get("hidden") is not True)
ev = QCloseEvent()
locked.closeEvent(ev)
check("K-165: zakljucana — zatvaranje iz aplikacije (quit) i dalje prihvaceno", ev.isAccepted())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
