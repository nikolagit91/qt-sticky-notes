"""Exporting ODT over an existing file writes into THAT file (review 2026-12 O-130).

The finished file was written beside it as name.odt.tmp and moved over it. So a
symlink became a plain file and its target kept the unfinished export, a private
file (600) became readable by others, somebody's own name.odt.tmp was lost, and
in a folder that can't be written the export failed. TXT, PDF and PNG never did.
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

from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6):
        app.processEvents(); app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

import stat, zipfile
from sticky_notes.export import to_odt
app._code_blocks = True
n = app.create_new_note(); n.show(); te = n.text_edit; te.setFocus(); pump()
QTest.keyClicks(te, "text"); QTest.keyClick(te, Qt.Key.Key_Return); n.btn_code.click(); pump(); QTest.keyClicks(te, "code"); pump()
def finished(p):
    """The code box's padding is what the last step adds."""
    with zipfile.ZipFile(p) as z:
        return z.testzip() is None and z.namelist()[0] == "mimetype" and "fo:padding-left" in z.read("content.xml").decode()
def put(name, text="old"):
    p = os.path.join(_SB, name)
    with open(p, "w") as f: f.write(text)
    return p
new = os.path.join(_SB, "new.odt"); to_odt(te.document(), new)
check("a new file", finished(new))
target, link = put("target.odt"), os.path.join(_SB, "link.odt"); os.symlink(target, link)
to_odt(te.document(), link)
check("a symlink stays a symlink", os.path.islink(link))
check("…and the file it points to is the finished export", finished(target))
private = put("private.odt"); os.chmod(private, 0o600); to_odt(te.document(), private)
check("a private file stays private", stat.S_IMODE(os.stat(private).st_mode) == 0o600, oct(os.stat(private).st_mode))
check("…and holds the finished export", finished(private))
mine = put("a.odt.tmp", "mine"); to_odt(te.document(), os.path.join(_SB, "a.odt"))
check("somebody's own a.odt.tmp is left alone", os.path.exists(mine) and open(mine).read() == "mine")
big = put("big.odt", "x" * 400_000); to_odt(te.document(), big)
check("a longer old file leaves nothing behind", finished(big) and os.path.getsize(big) < 100_000, os.path.getsize(big))
os.makedirs(os.path.join(_SB, "ro")); ro = put("ro/a.odt"); os.chmod(os.path.dirname(ro), 0o555)
try: to_odt(te.document(), ro); failed = ""
except Exception as e: failed = repr(e)
finally: os.chmod(os.path.dirname(ro), 0o755)
check("a folder that can't be written, a file that can: it works", not failed and finished(ro), failed)
check("no .tmp is left", [f for f in os.listdir(_SB) if f.endswith(".tmp")] == ["a.odt.tmp"], os.listdir(_SB))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
