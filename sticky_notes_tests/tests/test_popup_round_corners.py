"""The note's small pop-ups have really rounded corners (review 2026-12 O-134).

Three of the five put `border-radius` on the QDialog itself: that rounds only the
drawn border, the window stays a filled rectangle — an arc inside a square corner
(user report 2026-12-27). A pixel outside the arc must be see-through, the middle
must not.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_corners_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QMessageBox, QDialog
from PyQt6.QtGui import QImage, QColor
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.theme import UI
app = StickyNotesApp(sys.argv[:1])
n = app.create_new_note(); n.show()

seen = []
def look(self):
    self.show(); app.processEvents()
    img = self.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()
    seen.append(([img.pixelColor(x, y).alpha() for x in (0, w - 1) for y in (0, h - 1)],
                 img.pixelColor(w // 2, 9), (w, h)))
    self.hide(); return 0
QDialog.exec = look

for theme in ("light", "dark"):
    app._set_theme_mode(theme); app.processEvents()
    for name in ("_open_color_palette", "_open_text_color_picker", "_open_font_picker",
                 "_open_bullet_picker", "_open_font_size_entry"):
        seen.clear(); getattr(n, name)()
        corners, inside, size = seen[-1]
        check(f"{theme} {name[6:]}: all four corners see-through", corners == [0, 0, 0, 0], corners)
        check(f"{theme} {name[6:]}: the box itself is filled with the theme's surface",
              inside.alpha() == 255 and inside == QColor(UI.SURFACE), (inside.name(), UI.SURFACE, size))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS", flush=True)
os._exit(1 if fails else 0)
