"""Guard (review 2026-12 K-168): a note's ⋮ menu, its Ctrl+E export menu and
the Manager's row menu are freed once closed.

They were built as QMenu(self) and never deleted: every opening left the menu
(and the ⋮ menu's Export submenu) as a child of the note, which lives for the
whole session — 20 openings of ⋮ left 40 menus behind. The editor's own
context menu already did menu.deleteLater().
Path: the real openers (_open_note_menu, _open_export_menu, the Manager row's
right-click), each closed the way a click elsewhere closes a popup.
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

from PyQt6.QtWidgets import QApplication, QMenu
from PyQt6.QtCore import QTimer, QPoint, QCoreApplication, QEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
QTest.qWait(300)
note = next(iter(app.notes.values()))

def close_popup():
    w = QApplication.activePopupWidget()
    if w is not None:
        w.close()

def settle():
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    QTest.qWait(20)

def menus(obj):
    return len(obj.findChildren(QMenu))

def open_n(opener, n=5):
    for _ in range(n):
        QTimer.singleShot(50, close_popup)
        opener()
        settle()

opened = []
_exec = QMenu.exec
QMenu.exec = lambda self, *a, **k: (opened.append(1), _exec(self, *a, **k))[1]

open_n(note._open_note_menu)
check("izbornik ⋮ se stvarno otvarao", len(opened) == 5)
check(f"K-168: nakon 5× ⋮ na bilješci ne ostaje izbornik (ostalo {menus(note)})",
      menus(note) == 0)
open_n(note._open_export_menu)
check(f"K-168: nakon 5× Ctrl+E ne ostaje izbornik (ostalo {menus(note)})", menus(note) == 0)

app.show_manager(); QTest.qWait(200)
m = app._manager
row, _text = m._active_rows[0]
data = note.get_data()
before = menus(m)
open_n(lambda: m._show_note_row_menu(row, QPoint(5, 5), data))
check(f"K-168: nakon 5× desni klik na red u Manageru ne ostaje izbornik "
      f"(prije {before}, poslije {menus(m)})", menus(m) == before)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.stdout.flush()
os._exit(1 if fails else 0)
