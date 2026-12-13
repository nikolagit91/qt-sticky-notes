"""Manager rows: what each row's buttons do, per tab, and the Active / Archive
limits seen from the Manager (review 2026-12, pass 2, gaps T25 + T26 and
untested sites).

Measured: the trash button of an active row calling the Archive's handler (the
note stayed active), an archived row's trash button deleting it for good, a
star drawn filled on every row, "Active Full" never said when a single
Restore found Active full — all passed the whole suite. The star click
(toggle_favorite), the eye button, a partial "Restore All" and archiving into
a full Archive had no test at all.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_mrows_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QApplication, QPushButton
said = []      # (title, text) of every information box
QMessageBox.information = staticmethod(lambda parent, title, text, *a, **k: said.append((title, text)))
from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

import sticky_notes.app as app_mod, sticky_notes.config as cfg_mod
from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import tr
from sticky_notes.icons import _make_lock_icon, _SVG_STAR, _SVG_STAR_O, _HAS_SVG

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

def settle():
    for _ in range(4):
        app.processEvents(); QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

def btn(row, tip):
    return next((b for b in row.findChildren(QPushButton) if b.toolTip() == tip), None)

def click(b):
    QTest.mouseClick(b, Qt.MouseButton.LeftButton); settle()

def label(row):
    from sticky_notes.manager import ElidingLabel
    return row.findChild(ElidingLabel)._full

def set_active_limit(n):
    # the app checks its own imported copy, the Manager re-imports config's
    app_mod.ACTIVE_LIMIT = cfg_mod.ACTIVE_LIMIT = n

def img(icon):
    return icon.pixmap(18, 18).toImage()

a = app.create_new_note(content="alpha")
b = app.create_new_note(content="bravo")
c = app.create_new_note(content="charlie")
settle()
app.show_manager(); settle()
m = app._manager

# ── star: toggle_favorite, favourites first, newest favourite on top ────────
check("setup: nothing is a favourite", not any(n._favorite for n in (a, b, c)))
if _HAS_SVG:
    star_o, star = img(_make_lock_icon(_SVG_STAR_O, 18)), img(_make_lock_icon(_SVG_STAR, 18))
    check("non-favourite rows draw the outline star",
          all(img(btn(r, tr("Favorite")).icon()) == star_o for r, _ in m._active_rows))

row_c = next(r for r, _ in m._active_rows if label(r) == "charlie")
click(btn(row_c, tr("Favorite")))
check("star click makes the note a favourite", c._favorite and c._fav_time > 0)
check("…and moves it to the top of Active", label(m._active_rows[0][0]) == "charlie",
      [label(r) for r, _ in m._active_rows])
if _HAS_SVG:
    stars = {label(r): img(btn(r, tr("Favorite")).icon()) == star for r, _ in m._active_rows}
    check("…its star is filled, the others stay outline",
          stars == {"charlie": True, "alpha": False, "bravo": False}, stars)

row_a = next(r for r, _ in m._active_rows if label(r) == "alpha")
c._fav_time -= 10          # an older favourite, so the order can't come from equal times
click(btn(row_a, tr("Favorite")))
check("the newest favourite sorts above the older one",
      [label(r) for r, _ in m._active_rows][:2] == ["alpha", "charlie"],
      [label(r) for r, _ in m._active_rows])
row_a = next(r for r, _ in m._active_rows if label(r) == "alpha")
click(btn(row_a, tr("Favorite")))
check("star click again: no longer a favourite", not a._favorite and a._fav_time == 0.0)

# ── eye button hides and shows the note ─────────────────────────────────────
row_b = next(r for r, _ in m._active_rows if label(r) == "bravo")
eye = btn(row_b, tr("Hide Note"))
check("visible note: the eye offers Hide Note", eye is not None and b.isVisible())
click(eye)
check("eye click hides the note and marks it hidden", not b.isVisible() and b._hidden)
check("…and the same button now offers Show Note", eye.toolTip() == tr("Show Note"))
click(eye)
check("eye click again shows it", b.isVisible() and not b._hidden)

# ── each row's trash button goes to its own handler ─────────────────────────
row_b = next(r for r, _ in m._active_rows if label(r) == "bravo")
d = btn(row_b, tr("Move to Trash"))
check("active row: trash button says Move to Trash", d is not None)
bid = b.note_id
click(d)
check("…and moves the note to Trash (not active any more)",
      bid not in app.notes and any(x["id"] == bid for x in app.trash_notes))

app.archive_note(a.note_id); settle()
aid = a.note_id
m.tabs.setCurrentIndex(1); settle()
d = btn(m._archived_rows[0][0], tr("Move to Trash"))
check("archive row: trash button says Move to Trash", d is not None,
      [x.toolTip() for x in m._archived_rows[0][0].findChildren(QPushButton)])
if d is not None:
    click(d)
check("…and moves the note from Archive into Trash (not deleted)",
      not any(x["id"] == aid for x in app.archived_notes) and any(x["id"] == aid for x in app.trash_notes))

m.tabs.setCurrentIndex(2); settle()
row_t = next(r for r, _ in m._trash_rows if label(r) == "alpha")
d = btn(row_t, tr("Delete permanently"))
check("trash row: its button says Delete permanently", d is not None)
if d is not None:
    click(d)
check("…and deletes that note for good", not any(x["id"] == aid for x in app.trash_notes)
      and any(x["id"] == bid for x in app.trash_notes))

# ── Active full: single Restore says so; Restore All restores what fits ─────
saved_limit = app_mod.ACTIVE_LIMIT
set_active_limit(len(app.notes))        # Active is now "full"
said.clear()
row_t = m._trash_rows[0][0]
click(next(x for x in row_t.findChildren(QPushButton) if x.text() == tr("Restore")))
check("Restore with Active full: says Active Full once",
      [t for t, _ in said] == [tr("Active Full")], said)
check("…and the note stays in Trash", any(x["id"] == bid for x in app.trash_notes))

set_active_limit(saved_limit)
said.clear()
click(next(x for x in m._trash_rows[0][0].findChildren(QPushButton) if x.text() == tr("Restore")))
check("Restore with room: no message, the note is active again", said == [] and bid in app.notes, said)

# Restore All with room for one of three
for n in [app.create_new_note(content=f"t{i}") for i in range(3)]:
    settle(); app.move_note_to_trash(n.note_id)
settle()
set_active_limit(len(app.notes) + 1)
said.clear()
active_before, trash_before = len(app.notes), len(app.trash_notes)
m._restore_all(); settle()
check("Restore All with room for one: one restored", len(app.notes) == active_before + 1
      and len(app.trash_notes) == trash_before - 1, (len(app.notes), len(app.trash_notes)))
check("…and one 'Partly Restored' message with the counts",
      said == [(tr("Partly Restored"),
                tr("Restored: {}. Not restored: {} — the active limit ({}) was reached.").format(1, 2, len(app.notes)))],
      said)
said.clear()
m._restore_all(); settle()
check("Restore All with Active full: nothing restored, says Active Full",
      len(app.trash_notes) == trash_before - 1 and [t for t, _ in said] == [tr("Active Full")], said)
set_active_limit(saved_limit)

# ── Archive full: the row's archive button says so and keeps the note ───────
saved_alimit = app_mod.ARCHIVE_LIMIT
app_mod.ARCHIVE_LIMIT = cfg_mod.ARCHIVE_LIMIT = len(app.archived_notes)
m.tabs.setCurrentIndex(0); settle()
row0 = m._active_rows[0][0]; nid0 = label(row0)
said.clear()
click(btn(row0, tr("Archive Note")))
check("Archive full: says Archive Full", [t for t, _ in said] == [tr("Archive Full")], said)
check("…and the note stays active", any(label(r) == nid0 for r, _ in m._active_rows))
app_mod.ARCHIVE_LIMIT = cfg_mod.ARCHIVE_LIMIT = saved_alimit

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
