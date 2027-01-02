"""A damaged newest backup does not count as "nothing changed" (review 2026-12 T67).

An automatic backup is skipped when the notes equal the newest generation. If a
file of that generation is gone or cannot be read, nobody knows that: a new,
whole generation has to be made.
"""
import sys, os, tempfile, atexit, shutil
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._code_blocks = True
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6): app.processEvents()

n = app.create_new_note(); n.text_edit.setPlainText("important"); app._do_save(daily_backup=False)
newest = lambda: app.list_backups()[0]["files"]
def automatic(tag): return app._new_backup_generation(tag=tag, skip_if_unchanged=True)

check("the first backup is made", automatic("2026-01-01_10-00-00"))
count = len(newest())
check("nothing changed: the next one is skipped", automatic("2026-01-01_11-00-00") is None)

for member in sorted(newest()):                 # each file in turn
    day = 2 + 2 * sorted(newest()).index(member)
    os.remove(newest()[member])
    check(f"{member} is gone: not the same", not app._same_as_newest_backup())
    made = automatic(f"2026-01-{day:02d}_10-00-00")
    check("…a new backup is made, whole", made and len(newest()) == count, newest())

    path = newest()[member]; os.remove(path); os.mkdir(path)      # opening it fails, also for root
    check(f"{member} cannot be read: not the same", not app._same_as_newest_backup())
    made = automatic(f"2026-01-{day + 1:02d}_10-00-00")
    check("…a new backup is made, whole", made and len(newest()) == count and os.path.isfile(newest()[member]), newest())

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
