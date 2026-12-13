"""O-71 (review 2026-12, prolaz 2): the header's toolbar-toggle button must take
the SAME ink as its neighbours when auto-contrast is OFF. _toggle_toolbar used
note_ink(base) without auto=…, so on a dark note with the setting off, the first
show/hide of the toolbar gave that one button the light-ink hover while the rest
of the header kept the dark one. Driven through the real button click, the lock
toggle and clean-mode reveal — every path that runs _toggle_toolbar."""
import sys, os, re, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_o71_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])   # single app instance (avoids teardown segfault)

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

from sticky_notes.theme import DARK_INK, LIGHT_INK
from sticky_notes.note import StickyNote

def hover(btn):
    m = re.search(r"hover\s*\{\s*background:\s*([^;]+);", btn.styleSheet())
    return m.group(1).strip() if m else None

note = StickyNote(app, "n", {"id": "n", "geometry": [100, 100, 400, 300]})
app.notes["n"] = note
note.color = "#1a2340"; note._apply_color()           # clearly dark note
app._auto_contrast = False; app._apply_auto_contrast()  # the user turns auto-contrast off

lock_h = hover(note.btn_lock)
check("auto off: neighbours use the dark-ink hover", lock_h == DARK_INK.hover_bg)
check("auto off: toggle starts with the dark-ink hover", hover(note.btn_toolbar_toggle) == lock_h)

note.btn_toolbar_toggle.click()                       # hide the toolbar (real button)
check("toolbar really hidden by the click", not note._toolbar_visible)
check("after hiding: toggle hover == neighbours", hover(note.btn_toolbar_toggle) == lock_h)
check("after hiding: dim overlay kept", "rgba(85,85,85,100)" in note.btn_toolbar_toggle.styleSheet())

note.btn_toolbar_toggle.click()                       # show it again
check("toolbar really shown by the click", note._toolbar_visible)
check("after showing: toggle hover == neighbours", hover(note.btn_toolbar_toggle) == lock_h)

note.btn_lock.click(); note.btn_lock.click()          # lock (forces the bar down) + unlock (back up)
check("lock/unlock round trip shows the bar", note._toolbar_visible)
check("after lock/unlock: toggle hover == neighbours", hover(note.btn_toolbar_toggle) == lock_h)

app._clean_mode = True; app._apply_clean_mode()       # clean mode collapses chrome …
note._reveal_chrome()                                 # … and a hover reveal brings the bar back
check("clean-mode reveal shows the bar", note._toolbar_visible)
check("after clean-mode reveal: toggle hover == neighbours", hover(note.btn_toolbar_toggle) == lock_h)
app._clean_mode = False; app._apply_clean_mode()

# Auto-contrast ON again: the same dark note takes the LIGHT ink everywhere.
app._auto_contrast = True; app._apply_auto_contrast()
note.btn_toolbar_toggle.click(); note.btn_toolbar_toggle.click()
check("auto on: neighbours use the light-ink hover", hover(note.btn_lock) == LIGHT_INK.hover_bg)
check("auto on: toggle hover == neighbours", hover(note.btn_toolbar_toggle) == hover(note.btn_lock))

print()
print(f"{len(fails)} FAIL" if fails else "ALL PASS")
os._exit(1 if fails else 0)
