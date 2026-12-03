"""Without D-Bus the app still starts as a normal, lone instance (review
2026-11 O-35, mutant S17).

D-Bus only adds single-instance and the global-hotkey route (ipc.py). It can be
missing on another distro: no session bus (a bare X session, some containers),
or QtDBus not installed (a separate apt package, python3-pyqt6.qtdbus). Then
SingleInstance must report "primary", or the app takes itself for a second copy,
forwards to nobody and starts with no notes and no tray. Measured: flipping
that default passed the whole suite, because every test runs on a real bus.

Each case needs a fresh process (the bus / the import is decided at start-up),
so this file re-runs itself once per case.
"""
import sys, os, subprocess, tempfile, atexit, shutil

CASES = {
    "no session bus": "nobus",
    "QtDBus not installed": "noqtdbus",
}


def child(mode):
    _SB = tempfile.mkdtemp(prefix="sn_nodbus_")
    atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
    os.environ["HOME"] = _SB
    os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
    os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
    os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
    os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if mode == "nobus":        # a session bus address that nothing listens on
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=" + os.path.join(_SB, "no-bus-here")
        os.environ.pop("DBUS_STARTER_ADDRESS", None)
    else:                      # `import PyQt6.QtDBus` raises ImportError
        sys.modules["PyQt6.QtDBus"] = None

    from PyQt6.QtWidgets import QMessageBox
    QMessageBox.information = staticmethod(lambda *a, **k: None)
    from sticky_notes import ipc
    from sticky_notes.app import StickyNotesApp

    fails = []
    def check(name, cond, detail=""):
        print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
        if not cond: fails.append(name)

    if mode == "noqtdbus":
        check("setup: QtDBus really unavailable", ipc._HAS_DBUS is False)
    app = StickyNotesApp(sys.argv[:1])
    if mode == "nobus":
        check("setup: really no bus", app._ipc._connected is False)
    check("starts as the primary (not a forwarding second copy)",
          app._ipc.is_primary and not app._is_secondary)
    n = app.create_new_note(content="works without D-Bus") if hasattr(app, "notes") else None
    check("…and is a working app: a new note opens", n is not None and n.note_id in app.notes)
    check("…sending to 'another instance' fails quietly", app._ipc.send_new_note() is False)
    sys.exit(1 if fails else 0)


if len(sys.argv) > 1 and sys.argv[1] in CASES.values():
    child(sys.argv[1])

failed = []
for label, mode in CASES.items():
    print(f"── {label}")
    p = subprocess.run([sys.executable, os.path.abspath(__file__), mode],
                       capture_output=True, text=True, timeout=60)
    print("\n".join(l for l in p.stdout.splitlines() if l.strip()))
    if p.returncode != 0:
        failed.append(label)
        print(f"  FAIL   {label}: exit {p.returncode}\n{p.stderr[-600:]}")

print(f"\n{len(failed)} FAIL" if failed else "\nALL PASS")
sys.exit(1 if failed else 0)
