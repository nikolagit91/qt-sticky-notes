"""Guard (review 2026-12 O-91): a save keeps the permissions of the file.

notes.json set to "only me" (600) came back readable by everyone (644) after the
next save: the new text is written to a .tmp that then replaces the file, and
the .tmp had the default permissions. Same for Trash, Archive and a restore.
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

import stat
from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning     = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
from sticky_notes.config import DATA_FILE, TRASH_FILE, ARCHIVE_FILE
from sticky_notes.app_storage import BACKUP_DIR, _write_json

os.umask(0o022)
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
mode = lambda p: oct(stat.S_IMODE(os.stat(p).st_mode))
n = app.create_new_note("prvo")
app._do_save(); app._save_trash_notes(); app._save_archived_notes()
check("a new file gets the usual permissions", mode(DATA_FILE) == "0o644", mode(DATA_FILE))
for p in (DATA_FILE, TRASH_FILE, ARCHIVE_FILE):
    os.chmod(p, 0o600)
n.text_edit.setPlainText("drugo")
app._do_save(); app._save_trash_notes(); app._save_archived_notes()
for p in (DATA_FILE, TRASH_FILE, ARCHIVE_FILE):
    check(f"O-91: {os.path.basename(p)} stays 600 after a save", mode(p) == "0o600", mode(p))
check("…and was really written", "drugo" in open(DATA_FILE).read())
app._force_backup()
gen = app.list_backups()[0]
check("O-91: a backup of it is 600 too", all(mode(p) == "0o600" for p in gen["files"].values()),
      {k: mode(p) for k, p in gen["files"].items()})
check("setup: the backup can be restored", app.restore_backup(gen["tag"]))
check("O-91: …and 600 after a restore", mode(DATA_FILE) == "0o600", mode(DATA_FILE))

# A read-only file must not block the NEXT saves (its .tmp has to stay writable).
p = os.path.join(_SB, "x.json")
_write_json(p, [1]); os.chmod(p, 0o400)
real_replace = os.replace
def broken(*a): raise OSError("crash right before the replace")
os.replace = broken
try: _write_json(p, [2])
except OSError: pass
os.replace = real_replace
check("setup: the .tmp was left behind", os.path.exists(p + ".tmp"))
try: _write_json(p, [3])
except OSError as e: print("   ", e)
check("a read-only file is still saved, also after a save that broke off", json.load(open(p)) == [3])
real = os.chmod
def no_chmod(*a, **k): raise PermissionError("no permissions on this disk")
os.chmod = no_chmod
try: _write_json(p, [4]); ok = json.load(open(p)) == [4]
except OSError: ok = False
finally: os.chmod = real
check("a disk without permissions (USB stick) does not stop a save", ok)
check("no .tmp left", not [f for f in os.listdir(_SB) if f.endswith(".tmp")])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
