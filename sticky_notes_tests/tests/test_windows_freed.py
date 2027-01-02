"""Nista sto se otvori i zatvori ne ostaje u memoriji (review 2026-12 T59).

Aplikacija radi danima: prozor bez brisanja (deleteLater / WA_DeleteOnClose) ostane
skriven do gasenja, i tako pri svakom otvaranju. Mjerenje prolaza 8 nije naslo
curenje, ali nijedan test ga ne bi primijetio (mutanti iz prolaza 1). Svaka radnja
se ponovi nekoliko puta; broj zivih widgeta nakon toga mora biti isti kao prije.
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
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

import gc, json
from PyQt6.QtWidgets import QApplication, QDialog, QMenu, QPushButton, QFileDialog, QMessageBox
from PyQt6.QtGui import QContextMenuEvent
from PyQt6.QtCore import QTimer, QPoint, QCoreApplication, QEvent
from PyQt6.QtTest import QTest
import sticky_notes.app as A, sticky_notes.app_storage as S

QMessageBox.information = QMessageBox.warning = staticmethod(lambda *a, **k: None)

app = A.StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
note = app.create_new_note(content="abc")
app.create_new_note(content="def")

def settle():
    for _ in range(3):
        QCoreApplication.sendPostedEvents(None, 0)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
        app.processEvents()

def alive():
    settle(); gc.collect(); settle()
    return len(app.allWidgets())

seen = [0]
def close_open(keep=()):
    """Zatvori sve dijaloge i izbornike koji su sad otvoreni, kao Esc."""
    for w in app.topLevelWidgets():
        if isinstance(w, (QDialog, QMenu)) and w.isVisible() and w not in keep:
            seen[0] += 1
            w.close()

def modal(opener, keep=lambda: ()):
    """opener stoji u exec(): zatvori ga iz petlje."""
    def run():
        QTimer.singleShot(0, lambda: close_open(keep()))
        opener()
    return run

def window(opener):
    """opener se odmah vrati, prozor ostaje."""
    def run():
        opener(); settle(); close_open()
    return run

def new_and_trash():
    n = app.create_new_note(content="x"); seen[0] += 1
    app.move_note_to_trash(n.note_id)

def archive_and_back():
    n = app.create_new_note(content="x"); seen[0] += 1
    app.archive_note(n.note_id); app.unarchive_note(app.archived_notes[0])
    app.move_note_to_trash(list(app.notes)[-1])

def at_limit():
    was, A.ACTIVE_LIMIT = A.ACTIVE_LIMIT, 0
    try: app.create_new_note()
    finally: A.ACTIVE_LIMIT = was

imp = os.path.join(_SB, "uvoz.json")
json.dump([{"content": "a"}, {"content": "b"}], open(imp, "w"))
def import_over_limit():
    was, S.ACTIVE_LIMIT = S.ACTIVE_LIMIT, len(app.notes) + 1
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (imp, ""))
    try: app._import_notes(note)
    finally: S.ACTIVE_LIMIT = was

def manager():
    app.show_manager(); settle(); seen[0] += 1
    app._manager.refresh(); app._manager.close()

def context_menu():
    te = note.text_edit
    te.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), te.mapToGlobal(QPoint(5, 5))))

def saving_failed():
    app._warn_once("proba", "t", "x", "y"); settle(); close_open()
    app._write_ok("proba")

def restore():
    seen[0] += 1
    app.restore_backup(app.list_backups()[0]["tag"])

def cycle(name, f, n=3):
    global note
    f(); f()                       # prvi put smije ostaviti trajne stvari
    before, seen[0] = alive(), 0
    for _ in range(n):
        f()
        settle()
    after, used = alive(), seen[0]
    check(f"{name}: {before} -> {after} widgeta (otvoreno {used}x)", after <= before and used >= n)

app._force_backup()
cycle("nova biljeska u smece", new_and_trash)
cycle("arhiva i natrag", archive_and_back)
cycle("Manager", manager)
cycle("Settings", window(app.show_settings))
cycle("About", window(app.show_about))
cycle("popis precaca", window(app.show_shortcuts))
cycle("popis backupa", window(app.show_backups))
cycle("preimenovanje", window(note._open_rename_dialog))
cycle("podsjetnik", window(note._open_reminder_dialog))
cycle("boja biljeske", modal(note._open_color_palette))
cycle("boja teksta", modal(note._open_text_color_picker))
cycle("font", modal(note._open_font_picker))
cycle("velicina", modal(note._open_font_size_entry))
cycle("tockice", modal(note._open_bullet_picker))
cycle("izbornik biljeske", modal(note._open_note_menu))
cycle("izbornik izvoza", modal(note._open_export_menu))
cycle("desni klik u tekstu", modal(context_menu))
cycle("poruka o granici", modal(at_limit))
cycle("upozorenje o spremanju", saving_failed)
cycle("uvoz preko granice", modal(import_over_limit))

app.show_manager(); settle()
m = app._manager
cycle("Manager: isprazni smece, odustani", modal(m._delete_all_trash, lambda: (m,)))
def refresh():
    m.refresh(); seen[0] += 1
cycle("Manager otvoren: osvjezavanje redaka", refresh)
row, _ = m._active_rows[0]
cycle("Manager: desni klik na red", modal(lambda: m._show_note_row_menu(row, QPoint(5, 5), note.get_data()), lambda: (m,)))
m.close(); settle()

app.show_settings(); settle()
settings = app._open_windows[-1]
font = [b for b in settings.findChildren(QPushButton) if b.text() == app._default_font_family][0]
cycle("Settings: izbor fonta", modal(font.click, lambda: (settings,)))
settings.close(); settle()

cycle("vracanje backupa", restore)

print("\nSVE OK" if not fails else f"\nPALO: {fails}")
sys.stdout.flush()
os._exit(1 if fails else 0)
