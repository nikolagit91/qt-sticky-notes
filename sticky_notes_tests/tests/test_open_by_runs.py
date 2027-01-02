"""Otvaranje i promjena teme obilaze komade istog formata, ne slovo po slovo
(review 2026-12 O-150).

recolor_links i normalize_inline_code pravili su kursor za svako slovo: biljeska
od 100 tisuca znakova otvarala se 0,63 s, promjena teme 0,33 s. Broji se posao;
uz to se provjerava da popravljaju isto sto i prije.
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

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QColor
from sticky_notes.app import StickyNotesApp
import sticky_notes.widgets as W

app = StickyNotesApp(sys.argv[:1])
n = app.create_new_note()
te = n.text_edit
C = W.NoteTextEdit

seen = [0]
real = C._is_inline_code
C._is_inline_code = staticmethod(lambda fmt: (seen.__setitem__(0, seen[0] + 1), real(fmt))[1])
te.setPlainText("a" * 5000)
seen[0] = 0
te.normalize_inline_code()
check(f"5000 slova istog formata: {seen[0]} pregleda formata", seen[0] <= 5)

made = [0]
class Cursor(QTextCursor):
    def __init__(self, *a):
        made[0] += 1
        super().__init__(*a)
W.QTextCursor = Cursor
made[0] = 0
te.recolor_links()
check(f"5000 slova bez linka: {made[0]} kursora", made[0] <= 5)
W.QTextCursor = QTextCursor
C._is_inline_code = staticmethod(real)

# ── isti ucinak: format pojedinog slova ─────────────────────────────────────
def put(parts):
    te.clear()
    c = te.textCursor()
    for text, f in parts:
        c.insertText(text, f)
def fmt(**k):
    f = QTextCharFormat()
    if "bg" in k: f.setBackground(QColor(k["bg"]))
    if "fg" in k: f.setForeground(QColor(k["fg"]))
    if "href" in k: f.setAnchor(True); f.setAnchorHref(k["href"])
    if k.get("bold"): f.setFontWeight(700)
    return f
def at(i):
    c = QTextCursor(te.document()); c.setPosition(i); c.setPosition(i + 1, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat()

put([("ab", fmt()), ("cd", fmt(bg="#eeeeee", fg="#e53935")), ("ef", fmt(bg="#eeeeee", bold=True)), ("gh", fmt(fg="#e53935"))])
te.normalize_inline_code()
mark = W._CODE_MARK_BG.rgba()
check("svako slovo koda dobije oznaku i font koda",
      all(at(i).background().color().rgba() == mark and at(i).fontFamilies() == [W.CODE_FONT_FAMILY] for i in range(2, 6)))
check("kod izgubi vlastitu boju", all(at(i).foreground().style() == W.Qt.BrushStyle.NoBrush for i in range(2, 6)))
check("podebljano u kodu ostaje", [at(i).fontWeight() >= 600 for i in range(2, 6)] == [False, False, True, True])
check("obican tekst i njegova boja netaknuti", at(0).fontFamilies() != [W.CODE_FONT_FAMILY] and at(6).foreground().color().name() == "#e53935")
steps = te.document().availableUndoSteps()
te.normalize_inline_code()
check("drugi put nema nista za pisati (bez praznog Ctrl+Z)", te.document().availableUndoSteps() == steps)

put([("ab", fmt()), ("web", fmt(href="https://a.b", fg="#0000ff")), ("web", fmt(href="https://c.d", fg="#0000ff", bold=True)), ("dat", fmt(href="file:///nema/toga", fg="#0000ff")), ("\u2610", fmt(href=W.CHECK_HREF, fg="#123456")), ("z", fmt())])
te.recolor_links()
want = ["-", "-"] + [W.link_color("web", False)] * 6 + [W.link_color("file", False)] * 3 + ["#123456", "-"]
got = [at(i).foreground().color().name() if at(i).foreground().style() != W.Qt.BrushStyle.NoBrush else "-" for i in range(len(want))]
check("svaki link dobije boju svoje vrste, kucica i tekst ne", got == want)
steps = te.document().availableUndoSteps()
te.recolor_links()
check("linkovi u redu: nista se ne pise", te.document().availableUndoSteps() == steps)

print("\nSVE OK" if not fails else f"\nPALO: {fails}")
sys.stdout.flush()
os._exit(1 if fails else 0)
