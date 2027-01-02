"""Kutija koda zaobljena je samo na svom pocetku i kraju (review 2026-12 K-276).

Vrh kutije drzao se ruba VIDLJIVOG dijela, ne biljeske: skrolana kutija dobila je
zaobljen vrh usred koda, a PNG (slaze se od komada visokih kao prozor) lom na
svakom spoju. Dno na kraju biljeske islo je ispod zadnjeg reda koji se moze
vidjeti, pa su donji kutovi bili odrezani.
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
from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QImage
QMessageBox.information = staticmethod(lambda *a, **k: None)
from sticky_notes.app import StickyNotesApp
from sticky_notes.export import render_note_png, PNG_SCALE

app = StickyNotesApp(sys.argv[:1])
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
n = app.create_new_note()
te = n.text_edit
bar = te.verticalScrollBar()
def settle():
    for _ in range(6):
        QApplication.sendPostedEvents(None, 0); app.processEvents()
def fill(before, code, after, height=300):
    rows = [f"red {i}" for i in range(before)] + [f"kod {i}" for i in range(code)] + [f"red {i}" for i in range(after)]
    n.resize(420, height)
    te.setHtml("".join(f"<p style='background-color:#333333'>{r}</p>" if r[0] == "k" else f"<p>{r}</p>" for r in rows))
    settle()

def box_rows(im, scale=1):
    """For each row of the image: how far in from its usual left edge the box
    starts (0 = straight edge), None where there is no box."""
    box = te.code_bg_color.name()
    starts = [next((x for x in range(im.width() // 2) if im.pixelColor(x, y).name() == box), None)
              for y in range(im.height())]
    edge = min(s for s in starts if s is not None)
    return [None if s is None else (s - edge) / scale for s in starts]
def ends(rows, scale=1):
    """(rounded top, rounded bottom, rows cut in between) of the only box."""
    inside = [i for i, r in enumerate(rows) if r is not None]
    a, z = inside[0], inside[-1]
    mid = [i for i in range(a + 10 * scale, z - 10 * scale) if rows[i] != 0]
    return rows[a] >= 3, rows[z] >= 3, mid
def screen():
    return ends(box_rows(te.viewport().grab().toImage()))

te.paper_alpha = 255
# ── 1. kutija dulja od prozora, kod od prvog do zadnjeg reda ──────────────────
fill(0, 40, 0)
check("biljeska se skrola", bar.maximum() > 200)
bar.setValue(0);                   check("pocetak: vrh zaobljen, dno ravno",  screen() == (True, False, []))
bar.setValue(bar.maximum() // 2);  check("sredina: ravno i gore i dolje",      screen() == (False, False, []))
bar.setValue(bar.maximum());       check("kraj: vrh ravan, dno zaobljeno",     screen() == (False, True, []))

# Gumb za kopiranje ostaje malo ispod ruba i kad vrh kutije nije na ekranu
for v in (0, bar.maximum() // 2, bar.maximum()):
    bar.setValue(v)
    te._update_copy_btn(QPoint(60, 60))
    check(f"gumb za kopiranje na skrolu {v}: y={te._copy_btn.y()}",
          te._copy_btn.isVisibleTo(te) and te._copy_btn.y() == 4)
te._hide_copy_btn()

# ── 2. PNG: jedna kutija, bez loma na spojevima ──────────────────────────────
png = os.path.join(_SB, "n.png")
for name, doc in {"samo kod": (0, 40, 0), "tekst oko koda": (3, 40, 3), "kod na kraju": (30, 5, 0)}.items():
    for height in (300, 190):
        fill(*doc, height=height)
        strips = bar.maximum() / te.viewport().height()
        render_note_png(n, png)
        rows = box_rows(QImage(png), PNG_SCALE)
        top, bottom, mid = ends(rows, PNG_SCALE)
        check(f"PNG, {name}, visina {height} ({strips:.1f} spojeva): vrh {top}, dno {bottom}, lomova {len(mid)}",
              strips > 0.5 and top and bottom and not mid)

# ── 3. kad ima mjesta, kutija je ista kao prije: 8 px ispod zadnjeg reda ─────
fill(0, 3, 0)
box = te._code_region_rect(0, 2)
last = te._caret_rect(te.document().characterCount() - 1)
check(f"kratka biljeska: {box.bottom() - last.bottom():g} px ispod teksta, bez skrola",
      bar.maximum() == 0 and box.top() == 0 and box.bottom() - last.bottom() == 8
      and screen() == (True, True, []))

print("\nSVE OK" if not fails else f"\nPALO: {fails}")
sys.stdout.flush()
os._exit(1 if fails else 0)
