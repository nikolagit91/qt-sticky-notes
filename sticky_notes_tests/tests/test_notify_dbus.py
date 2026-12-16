"""Obavijesti podsjetnika — pravi D-Bus put (review 2026-12, prolaz 6: T41 + O-74).

notify.py nije imao NIJEDAN test: svi testovi podsjetnika zamijene Notifier.send.
Ovdje ide pravi put preko privatne sabirnice (dbus-run-session iz run_all.sh):
- bez daemona obavijesti: send vrati None odmah, a podsjetnik padne na balon traya;
- s lažnim daemonom (Gio, ugrađen niže): potpis Notify prihvaćen, id vraćen,
  ActionInvoked("snooze") stigne do ReminderSchedulera i odgodi za 10 min;
- O-74: tijelo je prvi red bilješke kao OBIČAN tekst. GNOME (body-markup) tumači
  <b>/<i>/<u> i entitete, pa se tijelo escapea kad daemon prijavi body-markup;
  daemon bez body-markupa dobije tekst netaknut. ☐/☑ na početku reda se skida
  (kao u naslovu bilješke).
"""
import sys, os, json, time, tempfile, atexit, shutil, subprocess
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

# Lažni org.freedesktop.Notifications: bilježi argumente Notify u argv[1], vraća
# id 42 i nakon 300 ms emitira ActionInvoked(42, prvi ključ akcije).
# argv[2] = "markup" | "plain" — prijavljuje li body-markup.
FAKE_DAEMON = r'''
import sys, json
from gi.repository import Gio, GLib
XML = """<node><interface name="org.freedesktop.Notifications">
<method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
<arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
<arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
<method name="GetCapabilities"><arg type="as" direction="out"/></method>
<signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal>
<signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
</interface></node>"""
node = Gio.DBusNodeInfo.new_for_xml(XML)
out, caps = sys.argv[1], (["actions", "body", "body-markup"] if sys.argv[2] == "markup" else ["actions", "body"])
def call(conn, sender, path, iface, method, params, inv):
    if method == "Notify":
        a = params.unpack()
        json.dump({"app": a[0], "replaces": a[1], "icon": a[2], "summary": a[3], "body": a[4],
                   "actions": a[5], "timeout": a[7]}, open(out, "w"), ensure_ascii=False)
        inv.return_value(GLib.Variant("(u)", (42,)))
        if a[5]:
            GLib.timeout_add(300, lambda: (conn.emit_signal(None, "/org/freedesktop/Notifications",
                "org.freedesktop.Notifications", "ActionInvoked", GLib.Variant("(us)", (42, a[5][0]))), False)[1])
    elif method == "GetCapabilities":
        inv.return_value(GLib.Variant("(as)", (caps,)))
def acquired(conn, name):
    conn.register_object("/org/freedesktop/Notifications", node.interfaces[0], call, None, None)
Gio.bus_own_name(Gio.BusType.SESSION, "org.freedesktop.Notifications", 0, acquired,
                 lambda *a: print("NAME OK", flush=True), None)
GLib.MainLoop().run()
'''

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import QEventLoop, QTimer
import sticky_notes.reminders as rem
from sticky_notes.notify import Notifier
rem._play_alarm_sound = lambda: None
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
sched = app._reminders

# ── 1. bez daemona obavijesti ────────────────────────────────────────────────
t0 = time.time()
r = Notifier().send("T", "B")
check("bez daemona: send vrati None", r is None, r)
check("bez daemona: ne visi (< 2 s)", time.time() - t0 < 2.0)

balloons = []
class _Tray:                      # offscreen nema traya; _fire treba samo ova dva
    def icon(self): return None
    def showMessage(self, *a): balloons.append(a[:2])
app.tray = _Tray()
n = app.create_new_note()
n.text_edit.setPlainText("☐ Kupi mlijeko")
n.set_reminder(time.time() - 1)
sched._tick()
check("bez daemona: podsjetnik padne na balon traya", len(balloons) == 1, balloons)
check("balon: naslov i tijelo bez ☐",
      balloons[:1] == [(rem.tr("Sticky Notes — Reminder"), "Kupi mlijeko")], balloons)

# ── 2. s lažnim daemonom ─────────────────────────────────────────────────────
def start_daemon(mode):
    out = os.path.join(_SB, f"notify_{mode}.json")
    p = subprocess.Popen([sys.executable, "-u", "-c", FAKE_DAEMON, out, mode],
                         stdout=subprocess.PIPE, text=True)
    ok = p.stdout.readline().strip() == "NAME OK"
    return p, out, ok

p, out, ok = start_daemon("markup")
check("lažni daemon zauzeo ime na sabirnici", ok)
try:
    sched._notifier = Notifier()
    balloons.clear()
    n.text_edit.setPlainText("<b>Kupi</b> mlijeko & kruh &lt;3")
    n.set_reminder(time.time() - 1)
    t_fire = time.time()
    sched._tick()
    got = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {}
    check("Notify prihvaćen (nema balona)", got != {} and balloons == [], (got, balloons))
    check("Notify: aplikacija, replaces_id 0, timeout -1",
          got.get("app") == "Sticky Notes" and got.get("replaces") == 0 and got.get("timeout") == -1, got)
    check("Notify: akcija Snooze", got.get("actions") == ["snooze", rem.tr("Snooze 10 min")], got)
    check("O-74: body-markup daemon dobije escapeano tijelo (prikaže se doslovno)",
          got.get("body") == "&lt;b&gt;Kupi&lt;/b&gt; mlijeko &amp; kruh &amp;lt;3", got.get("body"))
    pump(1200)                              # ActionInvoked("snooze") stiže nakon 300 ms
    when = n._reminder
    check("Snooze s obavijesti odgodi podsjetnik", when is not None)
    check("Snooze = 10 minuta od okidanja",
          when is not None and abs(when - (t_fire + 600)) < 5, None if when is None else when - t_fire)
finally:
    p.kill(); p.wait()

# daemon BEZ body-markupa prikazuje tijelo doslovno — ne smije dobiti &amp;
p, out, ok = start_daemon("plain")
try:
    sched._notifier = Notifier()
    n.text_edit.setPlainText("Kruh & <mlijeko>")
    n.set_reminder(time.time() - 1)
    sched._tick()
    got = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {}
    check("daemon bez body-markupa dobije tijelo netaknuto", got.get("body") == "Kruh & <mlijeko>",
          got.get("body"))
finally:
    p.kill(); p.wait()

# prazan red s kvadratićem se preskače kao u naslovu bilješke
n.text_edit.setPlainText("☑\n☐ drugi red")
check("pregled preskoči red koji je samo ☑", n.reminder_preview() == "drugi red", n.reminder_preview())
n.text_edit.setPlainText("x" * 200)
check("pregled skraćen na 80 znakova", n.reminder_preview() == "x" * 80)
n.text_edit.setPlainText("   ")
check("prazna bilješka -> (empty note)", n.reminder_preview() == rem.tr("(empty note)"))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
