"""Programs we start get the environment WE got, without our own display
settings (review 2026-12 O-136).

__main__ sets QT_SCALE_FACTOR (UI Scale), QT_QPA_PLATFORM and NO_AT_BRIDGE and
trims GTK_MODULES for our process only, but a program opened from a link in a
note inherited them: with UI Scale 150 % another Qt program would be enlarged
too. Restart has to pass them on clean as well, or the next instance would take
ours for the user's.

Real __main__ in a child process; a fake xdg-open (and a fake python for the
relaunch) writes down the environment it was given.
"""
import os, sys, json, shutil, subprocess, tempfile, time, atexit
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SB = tempfile.mkdtemp(prefix="sn_outenv_")
atexit.register(lambda: shutil.rmtree(SB, ignore_errors=True))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}")
    if not cond: fails.append(name)

CHILD = '''
import os, sys, runpy
runpy.run_module("sticky_notes.__main__", run_name="imported")
os.environ.pop("GONE_SINCE", None)          # as Qt drops a used-up startup id
print("ours", os.environ["QT_SCALE_FACTOR"], os.environ["QT_QPA_PLATFORM"], flush=True)
if sys.argv[1] == "link":
    from sticky_notes.widgets import _open_url
    _open_url("https://example.com/")
elif sys.argv[1] == "about":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QPushButton, QLabel
    from sticky_notes.app import StickyNotesApp
    StickyNotesApp._build_tray = lambda self: None      # GTK's tray menu needs a display
    app = StickyNotesApp(["x"])
    app.show_about()
    dlg = next(w for w in app.topLevelWidgets() if w.findChildren(QLabel) and w.isVisible() and w.isWindow()
               and any("github.com" in l.text() for l in w.findChildren(QLabel)))
    if sys.argv[2] == "donate":
        next(b for b in dlg.findChildren(QPushButton) if "coffee" in b.text()).click()
    else:
        from sticky_notes.config import GITHUB_URL
        next(l for l in dlg.findChildren(QLabel) if "github.com" in l.text()).linkActivated.emit(GITHUB_URL)
    for _ in range(20): app.processEvents()
    sys.stdout.flush(); os._exit(0)
else:
    from sticky_notes.app import StickyNotesApp
    class App:
        _save_backup_settings = _flush_to_disk = quit = lambda self: None
        _confirm_close_unsaved = lambda self: True
    sys.executable = os.environ["HOME"] + "/bin/dump"
    StickyNotesApp.restart(App())
'''
KEYS = ("QT_SCALE_FACTOR", "QT_QPA_PLATFORM", "NO_AT_BRIDGE", "GTK_MODULES")

n = 0
def started(*how, **session):
    """The environment of the program started from a session with these variables."""
    global n; n += 1
    h = f"{SB}/{n}"; data = h + "/.local/share/sticky_notes"
    os.makedirs(data); os.makedirs(h + "/bin"); os.makedirs(h + "/run", mode=0o700)
    json.dump({"ui_scale": 1.5}, open(data + "/settings.json", "w"))
    for name in ("xdg-open", "dump"):
        with open(f"{h}/bin/{name}", "w") as f:
            f.write(f'#!/bin/sh\n(env; echo "SID=$(ps -o sid= -p $$)") > "{h}/part"; mv "{h}/part" "{h}/env.txt"\n')
        os.chmod(f"{h}/bin/{name}", 0o755)
    env = {k: v for k, v in os.environ.items()
           if k not in KEYS + ("DISPLAY", "WAYLAND_DISPLAY") and not k.startswith("XDG_")}
    env.update(HOME=h, XDG_RUNTIME_DIR=h + "/run", PATH=h + "/bin:" + env["PATH"], PYTHONPATH=ROOT,
               GSETTINGS_BACKEND="memory", **session)
    r = subprocess.run(["dbus-run-session", "--", sys.executable, "-c", CHILD, *how], env=env, cwd=h,
                       capture_output=True, text=True, timeout=60)
    for _ in range(100):
        if os.path.exists(h + "/env.txt"): break
        time.sleep(0.05)
    else:
        return r, None
    return r, dict(l.split("=", 1) for l in open(h + "/env.txt").read().splitlines() if "=" in l)
def ours(env): return {k: env[k] for k in KEYS if k in env}

r, env = started("link")
check("our own process does get the UI scale and xcb", "ours 1.5 xcb" in r.stdout, (r.stdout, r.stderr[-300:]))
check("a link starts the program without our settings", env is not None and ours(env) == {}, env and ours(env))
mine = dict(QT_SCALE_FACTOR="2", QT_QPA_PLATFORM="wayland", NO_AT_BRIDGE="0", GTK_MODULES="gail:atk-bridge:mine")
r, env = started("link", GONE_SINCE="1", OTHER="kept", **mine)
check("…with the user's own ones as they were", env is not None and ours(env) == mine, env and ours(env))
check("…and everything else as it is now", env is not None and env.get("OTHER") == "kept" and "GONE_SINCE" not in env)

for what in ("donate", "github"):
    r, env = started("about", what)
    check(f"About → {what}: the browser, without our settings", env is not None and ours(env) == {},
          (env and ours(env), r.stderr[-300:]))

r, env = started("restart")
check("Restart: the next instance starts without our settings", env is not None and ours(env) == {}, env and ours(env))
# In our session it would go down with whatever we were started from (T55).
check("…and in a session of its own", env is not None and int(env["SID"]) != os.getsid(0), env and env["SID"])
r, env = started("restart", **mine)
check("…with the user's own ones as they were", env is not None and ours(env) == mine, env and ours(env))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
