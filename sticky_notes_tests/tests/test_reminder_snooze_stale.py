"""O-13 (audit „ostavljeno” 2026-12-07): „Snooze 10 min” na STAROJ obavijesti ne smije
tiho zamijeniti noviji podsjetnik.

Bilješka drži jedan podsjetnik. GNOME čuva staru obavijest u popisu; ako korisnik nakon
okidanja postavi novi podsjetnik (npr. sutra) i onda klikne Snooze na staroj obavijesti,
sutrašnji je nestajao i postajao „za 10 min”. Pravilo: Snooze ne zamjenjuje podsjetnik
koji još čeka — djeluje samo kad nijedan ne čeka (stari je potrošen okidanjem).

Pravi put: obavijest se šalje iz `_fire`, Snooze je callback koji je `_fire` predao
notifieru (kao D-Bus ActionInvoked).
"""
import sys, os, time, tempfile, atexit, shutil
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
import sticky_notes.reminders as rem
rem._play_alarm_sound = lambda: None

callbacks = []   # Snooze gumb svake poslane obavijesti, redom
app._reminders._notifier.send = (
    lambda *a, **k: callbacks.append(k["on_action"]) or 1)

note = app.create_new_note("nazovi zubara")
SN = rem._SNOOZE_SECONDS


def fire_now():
    note.set_reminder(time.time() - 1)
    app._reminders._tick()
    return callbacks[-1]


# 1) obično: okine → Snooze → +10 min
snooze = fire_now()
check("okidanje potroši podsjetnik", note._reminder is None)
t0 = time.time(); snooze("snooze")
check("Snooze bez novijeg podsjetnika → +10 min",
      note._reminder is not None and abs(note._reminder - (t0 + SN)) < 5, note._reminder)

# 2) O-13: okine → korisnik postavi sutra → Snooze na staroj obavijesti
note.set_reminder(None)
old = fire_now()
tomorrow = time.time() + 24 * 3600
note.set_reminder(tomorrow)
old("snooze")
check("Snooze na staroj obavijesti NE dira noviji podsjetnik (sutra ostaje)",
      note._reminder == tomorrow, note._reminder)
check("… i spremljeno je sutra", note.get_data()["reminder"] == tomorrow)

# 3) noviji je i sam već okinuo (ništa ne čeka) → Snooze stare opet radi
note.set_reminder(None)
old = fire_now()
newer = fire_now()
t0 = time.time(); old("snooze")
check("ništa ne čeka → Snooze stare obavijesti postavi +10 min",
      note._reminder is not None and abs(note._reminder - (t0 + SN)) < 5, note._reminder)

# 4) dvaput Snooze na istoj obavijesti ne pomiče dalje (prvi je već postavio podsjetnik)
note.set_reminder(None)
s = fire_now()
s("snooze"); first = note._reminder
s("snooze")
check("drugi klik Snooze ne pomiče već odgođeni podsjetnik", note._reminder == first)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
