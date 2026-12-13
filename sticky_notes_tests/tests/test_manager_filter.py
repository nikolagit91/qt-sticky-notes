"""Manager: the search box filters every tab, and each tab shows only its own
bottom buttons (review 2026-12, pass 2, gaps T23 + T24).

Measured: `q in text` → `q not in text` (the filter showing exactly the rows
that do NOT match), wrong tab-count text, a wrong "Matches" sum and the bottom
buttons of the wrong tab all passed the whole suite.

Two notes per list, one of which contains the query word. Visibility is read
with isHidden() — the Manager's tabs are not all on screen at once, so
isVisible() would answer for the current tab only.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_mfilter_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import QEvent

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

def settle():
    for _ in range(4):
        app.processEvents(); QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

# 3 active (1 match), 2 archived (1 match), 2 in Trash (both match) → every
# tab's count differs, so a swapped tab index or a wrong sum shows.
act = [app.create_new_note(content=c) for c in ("plain one", "has KIWI inside", "plain two")]
arc = [app.create_new_note(content=c) for c in ("kiwi in the archive", "nothing here")]
trs = [app.create_new_note(content=c) for c in ("kiwi trash a", "kiwi trash b")]
settle()
for n in arc: app.archive_note(n.note_id)
for n in trs: app.move_note_to_trash(n.note_id)
settle()

app.show_manager(); settle()
m = app._manager

def shown(rows):
    return [not r.isHidden() for r, _ in rows]

# ── no query: everything shown, plain counts ─────────────────────────────────
check("no query: every row shown",
      all(shown(m._active_rows)) and all(shown(m._archived_rows)) and all(shown(m._trash_rows)))
tabs = [m.tabs.tabText(i) for i in range(3)]
check("no query: tab texts carry each list's own count",
      tabs == [tr("Active ({})").format(3), tr("Archive ({})").format(2), tr("Trash ({})").format(2)], tabs)
check("no query: the summary counts all three lists",
      m._count_lbl.text() == tr("Active: {} · Archived: {} · Trash: {}").format(3, 2, 2), m._count_lbl.text())

# ── query: only matches shown, "shown/total" per tab, sum of matches ─────────
m._search.setText("kiwi"); settle()
want_act = [("kiwi" in n.text_edit.toPlainText().lower()) for n in
            sorted(act, key=lambda n: (0 if n._favorite else 1, -getattr(n, "_fav_time", 0.0)))]
check("query: Active shows only the matching row", shown(m._active_rows) == want_act,
      (shown(m._active_rows), want_act))
arc_want = ["kiwi" in d["content"].lower() or "kiwi" in d.get("preview", "").lower()
            for d in app.archived_notes]
check("query: Archive shows only the matching row",
      shown(m._archived_rows) == arc_want and sum(arc_want) == 1, (shown(m._archived_rows), arc_want))
check("query: Trash shows both matching rows", shown(m._trash_rows) == [True, True], shown(m._trash_rows))
tabs = [m.tabs.tabText(i) for i in range(3)]
check("query: tab texts read shown/total for each tab",
      tabs == [tr("Active ({}/{})").format(1, 3), tr("Archive ({}/{})").format(1, 2),
               tr("Trash ({}/{})").format(2, 2)], tabs)
check("query: Matches = sum over all three tabs (1+1+2)",
      m._count_lbl.text() == tr("Matches: {}").format(4), m._count_lbl.text())

m._search.setText("no-such-word"); settle()
check("query with no hit: every row hidden",
      not any(shown(m._active_rows) + shown(m._archived_rows) + shown(m._trash_rows)))
check("query with no hit: Matches: 0", m._count_lbl.text() == tr("Matches: {}").format(0), m._count_lbl.text())

m._search.setText(""); settle()
check("query cleared: every row shown again",
      all(shown(m._active_rows) + shown(m._archived_rows) + shown(m._trash_rows)))

# ── bottom buttons follow the tab ────────────────────────────────────────────
groups = {
    0: (m._btn_show_all, m._btn_close_all, m._btn_refresh),
    1: (m._btn_arch_restore_all, m._btn_arch_export_all),
    2: (m._btn_restore_all, m._btn_delete_all),
}
names = {0: "Active", 1: "Archive", 2: "Trash"}
for tab in (1, 2, 0):          # start away from 0: the Manager opens on Active
    m.tabs.setCurrentIndex(tab); settle()
    own = all(not b.isHidden() for b in groups[tab])
    others = all(b.isHidden() for t, bs in groups.items() if t != tab for b in bs)
    check(f"{names[tab]} tab: its own buttons shown", own,
          [b.text() for b in groups[tab] if b.isHidden()])
    check(f"{names[tab]} tab: the other tabs' buttons hidden", others,
          [b.text() for t, bs in groups.items() if t != tab for b in bs if not b.isHidden()])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
