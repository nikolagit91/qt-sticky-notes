"""Note chrome: where the toolbar / header animations end up, the lock's effect
on the header buttons, and the note's titles (review 2026-12, pass 2, gaps
T29, T30, T32).

Measured, each passing the whole suite: a toolbar or header that stays on
screen after its collapse animation (or is hidden after the expand), an
animation running the wrong way, a toolbar button left enabled on a locked
note (or `+` disabled), the gray toolbar icon kept after unlocking, a window
title cut at 59 instead of 60, a 60-character title cut anyway, a checklist
box left in the automatic title ("☐Buy milk" → "uy milk"), the done/total
badge never shown, and a reminder preview of 81 characters.
"""
import sys, os, time, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_chrome_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QEvent, QEasingCurve
from PyQt6.QtGui import QTextCursor

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.icons import _make_lock_icon, _SVG_TOOLBAR, _HAS_SVG
from sticky_notes.widgets import CHECK_EMPTY, CHECK_DONE

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

def settle(ms=0):
    t = time.time()
    while True:
        QApplication.processEvents()
        if time.time() - t >= ms / 1000: break
        time.sleep(0.01)

n = app.create_new_note(content="body")
n.show(); settle(100)

# ── animations: values run the right way and end where the state says ───────
def record(anim):
    vals = []
    anim.valueChanged.connect(lambda v: vals.append(v))
    return vals

a_tb, a_hd = n._toolbar_anim, n._header_anim
tb_vals, hd_vals = record(a_tb), record(a_hd)

if not n._toolbar_visible:
    n._toggle_toolbar(); settle(400)
tb_vals.clear()
n._toggle_toolbar(); settle(400)          # manual hide
check("toolbar hide: animates 32 → 0", (a_tb.startValue(), a_tb.endValue()) == (32, 0)
      and tb_vals[-1:] == [0], (a_tb.startValue(), a_tb.endValue(), tb_vals))
check("toolbar hide: eases in", n._toolbar_anim.easingCurve().type() == QEasingCurve.Type.InQuad)
check("toolbar hide: not on screen after the animation", not n.toolbar.isVisible())
tb_vals.clear()
n._toggle_toolbar(); settle(50)
check("toolbar show: on screen from the start of the animation", n.toolbar.isVisible())
settle(350)
check("toolbar show: animates 0 → 32", (a_tb.startValue(), a_tb.endValue()) == (0, 32)
      and tb_vals[-1:] == [32], (a_tb.startValue(), a_tb.endValue(), tb_vals))
check("toolbar show: eases out", n._toolbar_anim.easingCurve().type() == QEasingCurve.Type.OutQuad)
check("toolbar show: after the animation up to 32 px, min height released",
      n.toolbar.isVisible() and n.toolbar.maximumHeight() == 32 and n.toolbar.minimumHeight() == 0,
      (n.toolbar.maximumHeight(), n.toolbar.minimumHeight()))

app._clean_mode = True
n._set_clean_mode(True); hd_vals.clear(); settle(400)
check("header hide: animates 38 → 0", (a_hd.startValue(), a_hd.endValue()) == (38, 0)
      and hd_vals[-1:] == [0], (a_hd.startValue(), a_hd.endValue(), hd_vals))
check("header hide: not on screen after the animation", not n.header.isVisible())
hd_vals.clear()
n._reveal_chrome(); settle(50)
check("header reveal: on screen from the start of the animation", n.header.isVisible())
settle(350)
check("header reveal: animates 0 → 38", (a_hd.startValue(), a_hd.endValue()) == (0, 38)
      and hd_vals[-1:] == [38], (a_hd.startValue(), a_hd.endValue(), hd_vals))
check("header reveal: after the animation up to 38 px, min height released",
      n.header.isVisible() and n.header.maximumHeight() == 38 and n.header.minimumHeight() == 0,
      (n.header.maximumHeight(), n.header.minimumHeight()))
n._set_clean_mode(False); app._clean_mode = False; settle(400)

# ── lock: header buttons ────────────────────────────────────────────────────
if not n._toolbar_visible:
    n._toggle_toolbar(); settle(400)
n.toggle_lock(True); settle(400)
check("locked: the toolbar toggle is disabled", not n.btn_toolbar_toggle.isEnabled())
check("locked: + (new note) stays enabled", n.btn_add.isEnabled())
n.toggle_lock(False); settle(400)
check("unlocked: the toolbar toggle is enabled again", n.btn_toolbar_toggle.isEnabled())
check("unlocked: + still enabled", n.btn_add.isEnabled())
if _HAS_SVG:
    img = lambda ic: ic.pixmap(16, 16).toImage()
    want = img(_make_lock_icon(_SVG_TOOLBAR, 16, fill=n._icon_fill))
    check("unlocked with the toolbar back: its icon is the note-ink one, not the locked gray",
          n._toolbar_visible and img(n.btn_toolbar_toggle.icon()) == want)

# ── titles ──────────────────────────────────────────────────────────────────
t60, t61 = "x" * 60, "y" * 61
n.set_title(t60)
check("window title of exactly 60 characters is kept whole", n.windowTitle() == t60, n.windowTitle())
n.set_title(t61)
check("window title of 61 is cut to 59 + …", n.windowTitle() == "y" * 59 + "…", n.windowTitle())
n.set_title("")

for line, want in ((f"{CHECK_EMPTY} Buy milk", "Buy milk"), (f"{CHECK_DONE}Buy milk", "Buy milk"),
                   (f"  {CHECK_EMPTY}   ", "Second line")):
    n.text_edit.setPlainText(line + "\nSecond line"); settle()
    check(f"automatic title of {line!r} drops the box: {want!r}", n.display_title() == want,
          n.display_title())

n.text_edit.setPlainText("z" * 100); settle()
check("reminder preview is the first 80 characters", n.reminder_preview() == "z" * 80,
      len(n.reminder_preview()))

n.text_edit.setPlainText("task"); settle()
check("no boxes: no done/total badge", n.check_progress.isHidden())
c = n.text_edit.textCursor(); c.movePosition(QTextCursor.MoveOperation.End)
n.text_edit.setTextCursor(c)
n._toggle_checklist(); settle()
check("toolbar checklist button: the badge appears with 0/1",
      not n.check_progress.isHidden() and n.check_progress.text() == "0/1",
      (n.check_progress.isHidden(), n.check_progress.text()))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
