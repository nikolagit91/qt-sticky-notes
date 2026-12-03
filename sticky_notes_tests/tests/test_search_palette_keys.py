"""The global search palette is driven from its search box by the keyboard:
↓/↑ move through the results (wrapping), Enter reveals the selected note —
a hidden one comes back — and closes the palette, Esc just closes it
(review 2026-11 O-35, mutant S25).

All four keys live in one eventFilter on the search box. Measured: making that
filter ignore the search box (so none of the keys did anything) passed the
whole suite — only the mouse path was tested.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_palkeys_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

notes = [app.create_new_note(content=f"kiwi {w}") for w in ("one", "two", "three")]
app.create_new_note(content="banana")          # must not be listed
hidden = notes[2]
hidden.set_hidden(True); app.processEvents()
check("setup: the third kiwi note is hidden", not hidden.isVisible() and hidden.get_data().get("hidden") is True)

def key(k):
    QTest.keyClick(p.search, k); app.processEvents()

app.show_search(); app.processEvents()
p = app._search_palette
QTest.keyClicks(p.search, "kiwi"); app.processEvents()
check("typing filters to the three kiwi notes", p.list.count() == 3, p.list.count())
check("first result selected", p.list.currentRow() == 0, p.list.currentRow())

key(Qt.Key.Key_Down)
check("↓ moves to the next result", p.list.currentRow() == 1, p.list.currentRow())
key(Qt.Key.Key_Down); key(Qt.Key.Key_Down)
check("↓ past the last wraps to the first", p.list.currentRow() == 0, p.list.currentRow())
key(Qt.Key.Key_Up)
check("↑ from the first wraps to the last", p.list.currentRow() == 2, p.list.currentRow())
check("arrows don't change the typed text", p.search.text() == "kiwi", p.search.text())

for _ in range(p.list.count()):                             # walk to the hidden note
    if p._row_notes[p.list.currentRow()] is hidden:
        break
    key(Qt.Key.Key_Down)
key(Qt.Key.Key_Return)
check("Enter closes the palette", not p.isVisible())
check("…and reveals the chosen hidden note", hidden.isVisible())
check("…persistently (its hidden flag is cleared)", not hidden.get_data().get("hidden"),
      hidden.get_data().get("hidden"))

app.show_search(); app.processEvents()
QTest.keyClicks(p.search, "kiwi"); app.processEvents()
shown_before = [n.isVisible() for n in notes]
check("palette open again", p.isVisible())
key(Qt.Key.Key_Escape)
check("Esc closes the palette", not p.isVisible())
check("…without touching any note", [n.isVisible() for n in notes] == shown_before)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
