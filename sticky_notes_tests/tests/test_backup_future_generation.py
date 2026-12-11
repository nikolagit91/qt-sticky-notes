"""O-43 (audit „ostavljeno” 2026-12-07): generacija backupa s vremenom u BUDUĆNOSTI
(sat je bio krivo namješten unaprijed) ne smije zaustaviti dnevni backup.

Dnevni backup gleda starost najnovije generacije; generacija iz budućnosti ima
negativnu starost → „mlađa od dana” → dnevni backup se preskakao dok sat ne stigne do
nje (može biti i godina dana), bez ikakve poruke. Pravilo: generacija iz budućnosti
ne računa se kao nedavna.

Pravi put: spremanje (`_do_save`) poziva dnevni backup.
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
from sticky_notes import app_storage as st
app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()

DAY = 86400


def set_gen_mtime(tag, epoch):
    for prefix, _s in st._BACKUP_MEMBERS:
        os.utime(os.path.join(st.BACKUP_DIR, f"{prefix}-{tag}.bak"), (epoch, epoch))


def tags():
    return [g["tag"] for g in app.list_backups()]


n = app.create_new_note("prva verzija"); app._global_save_timer.stop()
app._do_save(daily_backup=False)
shutil.rmtree(st.BACKUP_DIR, ignore_errors=True)

now = time.time()
app._new_backup_generation(tag="prosla"); set_gen_mtime("prosla", now - 2 * DAY)
app._new_backup_generation(tag="buduca"); set_gen_mtime("buduca", now + 365 * DAY)
check("priprema: dvije generacije, buduća na vrhu", tags() == ["buduca", "prosla"], tags())

n.text_edit.setPlainText("izmjena nakon zadnjeg pravog backupa")
app._do_save()                                   # spremanje → dnevni backup
t = tags()
check("generacija iz budućnosti NE zaustavlja dnevni backup (nova generacija)",
      len(t) == 3 and "buduca" in t and "prosla" in t, t)

# bez regresije: prava generacija mlađa od dana i dalje preskače dnevni backup
shutil.rmtree(st.BACKUP_DIR, ignore_errors=True)
app._new_backup_generation(tag="jutros"); set_gen_mtime("jutros", time.time() - 3600)
n.text_edit.setPlainText("još jedna izmjena")
app._do_save()
check("generacija od prije 1 h → dnevni backup preskočen", tags() == ["jutros"], tags())

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
