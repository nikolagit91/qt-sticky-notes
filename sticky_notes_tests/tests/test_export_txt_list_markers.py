"""K-131 (review 2026-12, prolaz 3, mjerenje): TXT izvoz oznaka liste.

Lista sa SLOVIMA iza 26. stavke: TXT je pisao „a.” za 27. stavku (`index % 26`),
a bilješka na zaslonu (Qt) pokazuje „aa.”. Sad TXT piše istu oznaku kao zaslon
za sve stilove s brojanjem (brojevi, mala/velika slova, rimski). Do sada
`_roman` / `_marker` nisu imali nijedan test.

Pravi ulaz: lista kroz gumb stila (`_fmt_bullet`), izvoz kroz `_export_as("txt")`
(glumljeni dijalog datoteke). Usporedba: oznaka u TXT-u == Qt-ova oznaka stavke
(`QTextList.itemText`, ono što bilješka crta).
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
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QFileDialog, QApplication
from PyQt6.QtGui import QTextListFormat, QTextCursor
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
OUT = os.path.join(_SB, "lista.txt")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (OUT, ""))
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
S = QTextListFormat.Style
N = 60   # prelazi 26 i 52 (aa…az, ba…bh); rimski do LX

for style in (S.ListDecimal, S.ListLowerAlpha, S.ListUpperAlpha, S.ListLowerRoman, S.ListUpperRoman):
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); te = n.text_edit; te.setFocus(); QApplication.processEvents()
    te.setPlainText("\n".join(f"stavka {i}" for i in range(N)))
    c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
    n._fmt_bullet(style); QApplication.processEvents()
    screen = []
    b = te.document().begin()
    while b.isValid():
        screen.append(b.textList().itemText(b) if b.textList() else "")
        b = b.next()
    n._export_as("txt")
    lines = open(OUT, encoding="utf-8").read().splitlines()
    got = [ln.split(" ", 1)[0] for ln in lines]
    bad = [(i, g, s) for i, (g, s) in enumerate(zip(got, screen)) if g != s]
    check(f"{style.name}: {N} stavki, oznaka u TXT-u = oznaka na zaslonu", len(lines) == N and not bad, bad[:4])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
