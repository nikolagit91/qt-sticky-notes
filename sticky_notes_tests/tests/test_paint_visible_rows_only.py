"""Crtanje kutija i plocica koda prolazi samo vidljive redove (review 2026-12 O-149).

Svako crtanje je obilazilo cijelu biljesku: tipka u biljesci od milijun znakova
~140 ms, PNG od 4000 redova ~20 s. Cuva dvoje: (1) broj pregledanih redova ne
raste s duljinom biljeske; (2) slika je ista kao kad se obide sve — i kad kutija
koda pocinje iznad vidljivog dijela, u tablici (redoslijed teksta ondje nije
redoslijed po visini) i uz plutajucu tablicu.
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

from PyQt6.QtWidgets import QApplication, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
n = app.create_new_note()
n.resize(420, 300)
te = n.text_edit
def settle():
    for _ in range(6):
        QApplication.sendPostedEvents(None, 0); app.processEvents()

looked = [0]
real_block = type(te)._is_code_block
def counted(block):
    looked[0] += 1
    return real_block(block)

# ── 1. posao ne raste s duljinom ─────────────────────────────────────────────
def work(rows):
    te.setPlainText("\n".join(f"red {i}" for i in range(rows)))
    settle()
    te.verticalScrollBar().setValue(te.verticalScrollBar().maximum() // 2)
    settle()
    type(te)._is_code_block = staticmethod(counted)
    looked[0] = 0
    te.viewport().grab()
    type(te)._is_code_block = staticmethod(real_block)
    return looked[0]
short, long_ = work(200), work(3000)
check(f"200 redova: {short} pregleda, 3000 redova: {long_}", long_ <= short + 10)

# ── 2. ista slika kao kad se obide sve ──────────────────────────────────────
CODE = "background-color:#333333"
def code(rows): return "".join(f"<p style='{CODE}'>kod {i}</p>" for i in range(rows))
def text(rows, t="red"): return "".join(f"<p>{t} {i} <span style='background-color:#dddddd'>x{i}</span> kraj</p>" for i in range(rows))
def cell(h): return f"<td>{h}</td>"
DOCS = {
    "kod duzi od prozora": text(10) + code(60) + text(20),
    "dva koda i plocice": text(15) + code(3) + text(3) + code(4) + text(30),
    "tablica, kod lijevo": text(8) + "<table border=1><tr>" + cell(code(30)) + cell(text(4)) + "</tr><tr>" + cell(text(3)) + cell(code(12)) + "</tr></table>" + text(25),
    "tablica u tablici": text(6) + "<table><tr>" + cell("<table><tr>" + cell(code(20)) + cell(text(20)) + "</tr></table>") + cell(text(5)) + "</tr></table>" + text(20),
    "tri razine tablica": text(3) + "<table><tr>" + cell("<table><tr>" + cell("<table><tr>" + cell(code(20)) + "</tr></table>") + cell(text(3)) + "</tr></table>") + cell(text(24)) + "</tr></table>" + text(12),
    "zadnji red je kod": text(25) + code(1),
    "kod izmedu redova (svaki piksel)": text(4) + code(1) + text(2) + "<table cellpadding=9><tr>" + cell(code(1)) + cell("<p>a</p>") + "</tr></table>" + text(16),
    "plutajuca tablica": text(4) + "<table style='float:left' width=150><tr>" + cell(text(25)) + "</tr></table>" + text(30) + code(5) + text(10),
}
def everything(self):
    doc = self.document()
    return doc.begin(), doc.lastBlock()
visible = getattr(type(te), "_visible_blocks", None)
check("crtanje pita koji su redovi vidljivi", visible is not None)
for name, html in DOCS.items():
    te.setHtml(html); settle()
    bar, bad, drawn = te.verticalScrollBar(), [], 0
    step = 1 if "piksel" in name else 37
    for y in list(range(0, bar.maximum(), step)) + [bar.maximum()]:
        bar.setValue(y); app.processEvents()
        now = te.viewport().grab().toImage()
        if visible is not None:
            type(te)._visible_blocks = everything
        whole = te.viewport().grab().toImage()
        if visible is not None:
            type(te)._visible_blocks = visible
        drawn += 1
        if now != whole:
            bad.append(y)
    check(f"{name}: isto na {drawn} mjesta" + (f", RAZLIKA na {bad[:6]}" if bad else ""), not bad and drawn > 5)

# Usporedba gore dijeli petlju, pa ne vidi ako OBA puta izostane zadnji red
te.setHtml(DOCS["zadnji red je kod"]); settle()
te.verticalScrollBar().setValue(te.verticalScrollBar().maximum()); settle()
im, box = te.viewport().grab().toImage(), te.code_bg_color.name()
check("kutija na zadnjem redu biljeske je nacrtana",
      any(im.pixelColor(im.width() // 2, y).name() == box for y in range(im.height())))

print("\nSVE OK" if not fails else f"\nPALO: {fails}")
sys.stdout.flush()
os._exit(1 if fails else 0)
