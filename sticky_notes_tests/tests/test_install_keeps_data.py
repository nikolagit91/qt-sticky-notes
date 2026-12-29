"""install.sh never deletes notes, nor its own code, and an update takes over
from the running app (review 2026-12 K-265, K-266, K-268); somebody else's
broken package source doesn't stop it (O-137).

K-266: the step before copying was `rm -rf "$INSTALL_DIR/sticky_notes"`. With
INSTALL_DIR=~/.local/share that IS the data folder: all notes and all backups
were gone and the script reported success.
K-265: run from inside the installation folder, it deleted its own source and
then had nothing to copy from.
K-268: with the app running, the freshly started copy found the old one on the
bus and exited — the old version stayed on while the script reported success.

Real install.sh, sandboxed HOME, fake sudo, and a private bus for everything:
the script asks the RUNNING app to quit, so it must never see the user's bus.
The package it installs is a two-file stub.
"""
import os, sys, shutil, signal, subprocess, tempfile, time, atexit

if "SN_PRIVATE_BUS" not in os.environ:       # own bus, also when run by hand
    os.execvpe("dbus-run-session", ["dbus-run-session", "--", sys.executable, "-u", os.path.abspath(__file__)],
               dict(os.environ, SN_PRIVATE_BUS="1"))

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SB = tempfile.mkdtemp(prefix="sn_instdata_")
atexit.register(lambda: shutil.rmtree(SB, ignore_errors=True))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

def read(p):
    try: return open(p).read()
    except OSError: return None

def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(text)

# The stub app: owns the app's bus name like the real one (or, finding it taken,
# exits like the real one), logs which version stayed, saves for a moment on TERM.
STUB = '''import os, signal, sys, time
from gi.repository import Gio, GLib
VERSION = "%s"
log = lambda t: open(os.path.expanduser("~/run.log"), "a").write(t + "\\n")
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
got = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
                    GLib.Variant("(su)", ("org.stickynotes.StickyNotes", 4)), None, 0, -1, None).unpack()[0]
if got != 1:
    log(VERSION + " secondary"); sys.exit(0)
log(VERSION + " running")
def term(*a):
    if VERSION == "STUBBORN": return
    time.sleep(0.5); log(VERSION + " saved"); os._exit(0)
signal.signal(signal.SIGTERM, term)
while True: time.sleep(0.1)
'''

def package(folder, version="NEW"):
    shutil.rmtree(folder + "/sticky_notes", ignore_errors=True)
    write(folder + "/sticky_notes/__init__.py", "")
    write(folder + "/sticky_notes/__main__.py", STUB % version)
    shutil.copy(os.path.join(ROOT, "install.sh"), folder)

n = 0
def home():
    global n; n += 1
    h = f"{SB}/{n}/home"; os.makedirs(h); os.makedirs(f"{SB}/{n}/bin")
    write(f"{SB}/{n}/bin/sudo", f'#!/bin/sh\necho "$*" >> "{h}/sudo.log"\n'); os.chmod(f"{SB}/{n}/bin/sudo", 0o755)
    return h

def install(h, folder, install_dir=None, graphical=False):
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "INSTALL_DIR", "PYTHONPATH")}
    env.update(HOME=h, PATH=os.path.dirname(h) + "/bin:" + env["PATH"])
    if install_dir: env["INSTALL_DIR"] = install_dir
    env["QUIT_WAIT"] = "4"                                 # seconds; 30 by default
    if graphical: env["DISPLAY"] = ":no-such-display"      # the stub opens no window
    out = open(h + "/out.log", "w")                        # a file: the started app keeps the pipe open
    r = subprocess.run(["bash", "./install.sh"], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                       stdout=out, stderr=out, timeout=60)
    return r.returncode, read(h + "/out.log")

def code(folder):
    return read(folder + "/sticky_notes/__main__.py")

# ── K-266: never the data folder ─────────────────────────────────────────────
def with_notes():
    h = home(); d = h + "/.local/share/sticky_notes"
    write(d + "/notes.json", "MY NOTES"); write(d + "/backups/notes-1.bak", "MY BACKUP")
    package(f"{h}/pkg"); return h, d
def intact(d): return (read(d + "/notes.json"), read(d + "/backups/notes-1.bak")) == ("MY NOTES", "MY BACKUP")

h, d = with_notes()
rc, out = install(h, h + "/pkg", h + "/.local/share")
check("INSTALL_DIR=~/.local/share: notes and backups survive", intact(d))
check("…refused with an explanation, not reported as success", rc != 0 and h + "/.local/share" in out, (rc, out[-300:]))
check("…before asking for the password", read(h + "/sudo.log") is None, read(h + "/sudo.log"))

h, d = with_notes()
os.symlink(h + "/.local/share", h + "/link")
rc, out = install(h, h + "/pkg", h + "/link/")
check("…also through a link to it", intact(d) and rc != 0, rc)

h = home(); package(h + "/pkg"); os.makedirs(h + "/.local/share")
rc, out = install(h, h + "/pkg", h + "/.local/share")
check("…also before there are any notes (they would land among the code)",
      rc != 0 and code(h + "/.local/share") is None, rc)

h, d = with_notes()
rc, out = install(h, h + "/pkg", d)
check("INSTALL_DIR=the data folder itself: notes survive", intact(d))

h = home(); package(h + "/pkg"); write(h + "/other/sticky_notes/mine.txt", "MINE")
rc, out = install(h, h + "/pkg", h + "/other")
check("a folder of that name that isn't the app is not deleted",
      read(h + "/other/sticky_notes/mine.txt") == "MINE" and rc != 0, rc)

# ── K-265: from inside the installation folder ───────────────────────────────
h = home(); inst = h + "/.local/share/sticky-notes-app"; os.makedirs(inst); package(inst)
rc, out = install(h, inst)
check("run from the installation folder: the code is still there", rc == 0 and code(inst) == STUB % "NEW", (rc, out[-300:]))
h = home(); inst = h + "/apps/notes"; os.makedirs(inst); package(inst)
rc, out = install(h, inst, ".")
check("…with INSTALL_DIR=.", rc == 0 and code(inst) == STUB % "NEW", (rc, out[-300:]))
h = home(); src = h + "/src"; os.makedirs(src); package(src); os.makedirs(h + "/.local/share")
os.symlink(src, h + "/.local/share/sticky-notes-app")
rc, out = install(h, src)
check("…with the installation folder linked to the source", rc == 0 and code(src) == STUB % "NEW", (rc, out[-300:]))

# ── an ordinary update ───────────────────────────────────────────────────────
h = home(); inst = h + "/.local/share/sticky-notes-app"; os.makedirs(inst)
package(inst, "OLD"); write(inst + "/sticky_notes/removed_module.py", ""); package(h + "/pkg")
rc, out = install(h, h + "/pkg")
check("update replaces the code", rc == 0 and code(inst) == STUB % "NEW", (rc, out[-300:]))
check("…and leaves no module of the old version", not os.path.exists(inst + "/sticky_notes/removed_module.py"))
check("…nor anything else next to it", sorted(os.listdir(inst)) == ["install.sh", "sticky_notes"], os.listdir(inst))

# ── O-137: `apt-get update` fails when ANY source on the computer is broken ──
def apt_fails(word):
    h = home(); package(h + "/pkg"); write(h + "/../bin/sudo", f'#!/bin/sh\necho "$*" >> "{h}/sudo.log"\ncase "$*" in *"{word}"*) exit 100;; esac\n')
    rc, out = install(h, h + "/pkg")
    return rc, out, code(h + "/.local/share/sticky-notes-app"), read(h + "/sudo.log")
rc, out, got, sudo = apt_fails("apt-get update")
check("a broken package source: installed all the same", rc == 0 and got == STUB % "NEW", (rc, out[-300:]))
check("…the packages are still asked for", "apt-get install" in sudo, sudo)
rc, out, got, sudo = apt_fails("apt-get install")
check("packages that can't be installed do stop it", rc != 0 and got is None, (rc, out[-300:]))

rc, out, got, sudo = apt_fails("")                       # O-142: a wrong password
check("a wrong password stops it at once, without blaming the package sources",
      rc != 0 and got is None and len(sudo.splitlines()) == 1 and out.count("▸") == 1, (rc, sudo, out))

# ── K-268: the app is running ────────────────────────────────────────────────
def running_update(old):
    h = home(); inst = h + "/.local/share/sticky-notes-app"; os.makedirs(inst); package(inst, old); package(h + "/pkg")
    p = subprocess.Popen([sys.executable, "-m", "sticky_notes"], cwd=inst, env=dict(os.environ, HOME=h))
    for _ in range(100):
        if read(h + "/run.log"): break
        time.sleep(0.05)
    rc, out = install(h, h + "/pkg", graphical=True)
    want = 3 if old == "OLD" else 2
    for _ in range(100):
        if len((read(h + "/run.log") or "").splitlines()) >= want: break
        time.sleep(0.05)
    return p, inst, rc, out, (read(h + "/run.log") or "").splitlines()

def stop_stubs():
    """Only processes whose working directory is inside this test's sandbox."""
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.readlink(f"/proc/{pid}/cwd").startswith(SB + "/"): os.kill(int(pid), signal.SIGKILL)
        except OSError: pass

p, inst, rc, out, log = running_update("OLD")
check("update while running: the old one saves and quits, the new one runs",
      rc == 0 and log == ["OLD running", "OLD saved", "NEW running"], (rc, log, out[-300:]))
p.kill(); p.wait(); stop_stubs(); time.sleep(0.3)

p, inst, rc, out, log = running_update("STUBBORN")
check("one that won't quit is left alone", p.poll() is None and "STUBBORN running" in log, log)
check("…the script doesn't report success", rc != 0 and "✗" in out, (rc, out[-400:]))
check("…and doesn't swap the code under it", code(inst) == STUB % "STUBBORN" and not os.path.exists(inst + "/.sticky_notes.new"))
p.kill(); p.wait(); stop_stubs()

from_config = [l for l in open(os.path.join(ROOT, "sticky_notes", "config.py")) if l.startswith("DBUS_SERVICE")][0].split('"')[1]
check("the script looks for the app's real bus name", from_config in read(os.path.join(ROOT, "install.sh")), from_config)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
