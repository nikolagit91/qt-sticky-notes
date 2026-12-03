"""K-102: a literal "&" in a button/checkbox/tab label is read by Qt as a
mnemonic marker — the "&" disappears and the next character is underlined:
"Adjust text & icon colour…" rendered as "Adjust text _icon colour…", the F1
tab "Text & lists" as "Text_lists" (German "Text & Listen" too). Text meant to
show "&" must carry it doubled ("&&", like the "Snapping && Tray" tab).

Real path: Settings (every tab) and the F1 window built in every language;
every QAbstractButton text and QTabBar tab text is checked for a lone "&"."""
import sys, os, re, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_amp_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt6.QtWidgets import QMessageBox, QApplication, QAbstractButton, QTabBar
QMessageBox.information = staticmethod(lambda *a, **k: None)

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{('  — ' + detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import set_language, LANGUAGES

def lone_amp(text):
    return "&" in text.replace("&&", "")

def scan(win):
    bad = [b.text() for b in win.findChildren(QAbstractButton) if lone_amp(b.text())]
    for bar in win.findChildren(QTabBar):
        bad += [bar.tabText(i) for i in range(bar.count()) if lone_amp(bar.tabText(i))]
    return bad

app = StickyNotesApp(sys.argv[:1])
for code, _ in LANGUAGES:
    set_language(code)
    for name in ("show_settings", "show_shortcuts"):
        getattr(app, name)()
        win = [w for w in app._open_windows if w.isVisible()][-1]
        QApplication.processEvents()
        bad = scan(win)
        check(f"[{code}] {name}: no lone '&'", not bad, repr(bad))
        win.close(); QApplication.processEvents()

if fails:
    print(f"\n{len(fails)} FAIL"); sys.exit(1)
print("\nALL PASS"); sys.exit(0)
