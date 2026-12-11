"""T7 (review 2026-12, prolaz 3, mjerenje): izvoz DUGE bilješke — PDF na više
stranica i visoki PNG u kriškama.

Ponašanje je bilo ispravno (izmjereno probama 2026-12-06/07: PDF 399/399 redova,
PNG 1200 traka), ali ga nijedan test nije čuvao: 29/32 mutanta u `to_pdf` i
13/23 u `render_note_png` prošla su cijeli suite (npr. kriška stranice s krivim
pomakom, šav PNG-a koji preskoči ili ponovi red).

Pravi ulaz: `_export_as("pdf"/"png")` (glumljeni dijalog). PDF se čita s
`pdftotext -bbox`/`pdfinfo` (poppler-utils): svaki red VIDLJIV točno jednom,
redom (odrezani tekst ostaje u tekstnom sloju, pa se broje samo riječi unutar
margina), i oko stvarne granice stranice; tekst unutar margina i iznad broja
stranice; dugi redovi prelomljeni unutar desne margine; kratka bilješka bez broja. PNG: svaki red je traka
'█' u boji R/G/B redom → slika mora imati točno toliko traka, istim redom.
"""
import sys, os, re, tempfile, atexit, shutil, subprocess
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
from PyQt6.QtGui import QImage
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
warns = []
QMessageBox.warning = staticmethod(lambda *a, **k: warns.append(str(a[2])))
_target = [None]
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (_target[0], ""))
from sticky_notes.app import StickyNotesApp
from sticky_notes import export

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()


def note(w, h):
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.resize(w, h); n.show(); QApplication.processEvents()
    return n


def export_as(n, fmt, name):
    _target[0] = os.path.join(_SB, name); warns.clear()
    n._export_as(fmt)
    return _target[0]


def visible_rows(path):
    """Brojevi redova „redNNN” koji se VIDE: unutar vertikalnih margina stranice.
    (Odrezani tekst ostaje u tekstnom sloju PDF-a, pa pdftotext sam ne dokazuje.)"""
    bbox = subprocess.run(["pdftotext", "-bbox", path, "-"], capture_output=True, text=True).stdout
    M = 15 * 72 / 25.4 + 14 * 72 / 96          # margina 15 mm + unutarnji razmak 14 px
    out = []
    for h, body in re.findall(r'<page width="[\d.]+" height="([\d.]+)">(.*?)</page>', bbox, re.S):
        pnum = [float(y) for y, t in re.findall(r'yMin="([\d.]+)" xMax="[\d.]+" yMax="[\d.]+">(\d+)</word>', body)]
        floor = min(pnum) if pnum else float(h) - M   # iznad broja stranice / donjeg ruba
        for y0, y1, num in re.findall(r'yMin="([\d.]+)" xMax="[\d.]+" yMax="([\d.]+)">red(\d{3})</word>', body):
            if float(y0) >= M - 1 and float(y1) <= floor + 1:
                out.append(int(num))
    return out


def pdf_pages(path):
    info = subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout
    pages = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    return [subprocess.run(["pdftotext", "-layout", "-f", str(p), "-l", str(p), path, "-"],
                           capture_output=True, text=True).stdout for p in range(1, pages + 1)]


# ── PDF ───────────────────────────────────────────────────────────────────────
if shutil.which("pdftotext") and shutil.which("pdfinfo"):
    N = 300
    n = note(320, 240)
    n.text_edit.setPlainText("\n".join(f"red{i:03d}" for i in range(N)))
    pages = pdf_pages(export_as(n, "pdf", "duga.pdf"))
    rows = visible_rows(_target[0])
    check("PDF duge bilješke: više stranica", len(pages) > 1, len(pages))
    check(f"PDF: svih {N} redova VIDLJIVO točno jednom, redom (bez gubitka/duplikata na granici)",
          rows == list(range(N)), (len(rows), rows[:3], [r for r in rows if rows.count(r) > 1][:5]))
    nums = [[int(x) for x in re.findall(r"^\s*(\d+)\s*$", p, re.M)] for p in pages]
    check("PDF: broj stranice na svakoj stranici (1, 2, …)",
          all(k + 1 in nums[k] for k in range(len(pages))), nums)
    first_rows = [re.findall(r"red(\d{3})", p)[:1] for p in pages]
    check("PDF: svaka stranica počinje sljedećim redom (kriška na pravom mjestu)",
          all(fr for fr in first_rows), first_rows)
    # položaj: svaka riječ unutar margina stranice (15 mm), iznad broja stranice;
    # svaka stranica počinje na istoj visini i istom lijevom rubu kao prva
    bbox = subprocess.run(["pdftotext", "-bbox", _target[0], "-"], capture_output=True, text=True).stdout
    M = 15 * 72 / 25.4
    bad, tops, lefts = [], [], set()
    for w, h, body in re.findall(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', bbox, re.S):
        w, h = float(w), float(h)
        words = [(float(a), float(b), float(c), float(d), t) for a, b, c, d, t in
                 re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>', body)]
        rows = [x for x in words if x[4].startswith("red")]
        num = [x for x in words if x[4].isdigit()]
        floor = min(x[1] for x in num) if num else h - M
        for x0, y0, x1, y1, t in rows:
            if x0 < M or x1 > w - M or y0 < M or y1 > floor:
                bad.append((t, round(x0), round(y0), round(y1), round(floor)))
        if num and (num[0][3] > h - M + 1 or num[0][1] < max(r[3] for r in rows)):
            bad.append(("broj", num[0][4], round(num[0][1]), round(num[0][3])))
        tops.append(round(min(r[1] for r in rows), 1)); lefts |= {round(r[0], 1) for r in rows}
    check("PDF: tekst unutar margina stranice i iznad broja stranice", not bad, bad[:5])
    check("PDF: svaka stranica počinje na istoj visini i istom lijevom rubu", len(set(tops)) == 1 and len(lefts) == 1,
          (tops, lefts))
    # duljine oko granice prve i druge stranice: nijedan red ne smije otpasti
    def page_count(k):
        n.text_edit.setPlainText("\n".join(f"red{i:03d}" for i in range(k)))
        out = subprocess.run(["pdfinfo", export_as(n, "pdf", f"broj{k}.pdf")], capture_output=True, text=True).stdout
        return int(re.search(r"Pages:\s+(\d+)", out).group(1))
    edges, k = [], 20
    while len(edges) < 2 and k < 200:            # prvi broj redova za 2 i za 3 stranice
        if page_count(k) == len(edges) + 2:
            edges.append(k)
        k += 1
    check("PDF: granice stranica pronađene", len(edges) == 2, edges)
    lost = []
    for k in [e + d for e in edges for d in range(-4, 4)]:
        n.text_edit.setPlainText("\n".join(f"red{i:03d}" for i in range(k)))
        got = visible_rows(export_as(n, "pdf", f"granica{k}.pdf"))
        if got != list(range(k)):
            lost.append((k, len(got)))
    check(f"PDF: bilješka oko granice stranice ({edges} ± 4 reda) — svi redovi vidljivi", not lost, lost)
    # dugi redovi se prelamaju unutar desne margine
    n.text_edit.setPlainText(" ".join(f"rijec{i:03d}" for i in range(400)))
    bbox = subprocess.run(["pdftotext", "-bbox", export_as(n, "pdf", "dugi.pdf"), "-"],
                          capture_output=True, text=True).stdout
    # samo VIDLJIVE riječi: red na prijelomu stranice Qt nacrta na obje, a na drugoj
    # ga odreže (izvan vidljivog dijela) — tekstni sloj ga ipak sadrži (🔵 O-56)
    seen = [(t, float(x1)) for y0, x1, y1, t in
            re.findall(r'yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(rijec\d+)</word>', bbox)
            if float(y0) >= M - 1]
    over = [(t, x1) for t, x1 in seen if x1 > 595 - M]
    words = [t for t, _ in seen]
    check("PDF: dugi redovi prelomljeni unutar desne margine, sve riječi tu",
          not over and words == [f"rijec{i:03d}" for i in range(400)], (over[:3], len(words)))
    n2 = note(320, 240); n2.text_edit.setPlainText("kratka bilješka")
    short = pdf_pages(export_as(n2, "pdf", "kratka.pdf"))
    check("PDF kratke bilješke: jedna stranica, bez broja stranice",
          len(short) == 1 and not re.search(r"^\s*\d+\s*$", short[0], re.M), short)
else:
    print("  (pdftotext/pdfinfo nema — PDF dio preskočen)")

# ── PNG ───────────────────────────────────────────────────────────────────────
COL = ["#ff0000", "#00c000", "#0000ff"]


def bands(lines, size, scroll_frac):
    n = note(*size)
    n.text_edit.setHtml("".join(f'<p style="margin:0"><span style="color:{COL[i % 3]}">████</span></p>'
                                for i in range(lines)))
    QApplication.processEvents()
    bar = n.text_edit.verticalScrollBar(); bar.setValue(int(bar.maximum() * scroll_frac))
    before = bar.value()
    img = QImage(export_as(n, "png", f"trake{lines}.png")).convertToFormat(QImage.Format.Format_ARGB32)
    dpr = img.width() / n.text_edit.width()
    x = int(30 * dpr); seq = []; prev = None
    for y in range(img.height()):
        c = img.pixelColor(x, y); k = None
        if c.red() > 200 and c.green() < 60 and c.blue() < 60: k = 0
        elif c.green() > 150 and c.red() < 60 and c.blue() < 60: k = 1
        elif c.blue() > 200 and c.red() < 60 and c.green() < 60: k = 2
        if k is not None and k != prev:
            seq.append(k)
        if k is not None:
            prev = k
    return seq, round(dpr), before, bar.value()


for lines, size, frac in ((300, (300, 200), 0.33), (1200, (300, 250), 0.5)):
    seq, scale, before, after = bands(lines, size, frac)
    check(f"PNG {lines} redova (skala {scale}): {lines} traka, redom R/G/B — šavovi bez gubitka i ponavljanja",
          len(seq) == lines and all(seq[i] == i % 3 for i in range(len(seq))), (len(seq), seq[:6]))
    check(f"PNG {lines}: živa bilješka ostala na istom pomaku", before == after, (before, after))
check("1200 redova: slika pala na nižu skalu (ograničenje visine)", bands(1200, (300, 250), 0)[1] < export.PNG_SCALE)
check("bez upozorenja o izvozu", warns == [], warns)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
