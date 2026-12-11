"""K-51 (review 2026-11, ponovno otvoren u auditu 2026-12-07 — korisnik „kreni sve po
preporuci”): korisnikovo VLASTITO precrtavanje (Ctrl+S) u stavci checkliste ne smije
nestati kad se stavka označi pa odznači, ni kad red postane bullet (K-46) ili prestane
biti checklista.

„Gotovo” precrtavanje i korisnikovo izgledaju jednako; odznačavanje je skidalo SVAKO.
Sad označavanje zapamti koje je precrtavanje bilo korisnikovo (nevidljiva oznaka koja
preživi spremanje — boja crte ukrasa = boja izblijeđenog teksta), a odznačavanje skine
samo „gotovo” precrtavanje i oznaku.

Pravi ulaz: Ctrl+S = `note._fmt_strike`, klik na kućicu = `toggle_checkbox`, bullet =
`_fmt_bullet`, gumb checkliste = `_toggle_checklist`, spremi→učitaj = novi StickyNote
iz `get_data()` (kao pokretanje).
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

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat, QTextFormat, QTextCharFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
MARK = QTextFormat.Property.TextUnderlineColor


def fmt(te, pos):
    c = QTextCursor(te.document()); c.setPosition(pos)
    c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
    return c.charFormat()


def setup():
    """„☐ abc def”, korisnik Ctrl+S na „abc”. Vrati (note, te, početak teksta)."""
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); te = n.text_edit; te.setFocus(); QApplication.processEvents()
    n._toggle_checklist(); QTest.keyClicks(te, "abc def"); QApplication.processEvents()
    s = te._check_text_start(te.document().begin())
    c = te.textCursor(); c.setPosition(s); c.setPosition(s + 3, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c); n._fmt_strike(); QApplication.processEvents()
    assert fmt(te, s).fontStrikeOut() and not fmt(te, s + 4).fontStrikeOut()
    return n, te, s


def own_kept(te, s, tag):
    check(f"{tag}: „abc” (korisnikovo) i dalje precrtano", fmt(te, s).fontStrikeOut())
    check(f"{tag}: „def” nije precrtano", not fmt(te, s + 4).fontStrikeOut())
    check(f"{tag}: puna boja (nije izblijeđeno)",
          fmt(te, s).foreground().color().alpha() in (0, 255)
          and fmt(te, s + 4).foreground().color().alpha() in (0, 255))
    check(f"{tag}: nevidljiva oznaka maknuta", not fmt(te, s).hasProperty(MARK)
          and "text-decoration-color" not in te.toHtml())


def tick(te):
    te.toggle_checkbox(te.document().begin().position()); QApplication.processEvents()


# A) ☐ → ☑ → ☐
n, te, s = setup()
tick(te)
check("☑: cijeli red precrtan", fmt(te, s).fontStrikeOut() and fmt(te, s + 4).fontStrikeOut())
check("☑: izgled isti za oba dijela (boja crte = boja teksta)",
      fmt(te, s).foreground().color() == fmt(te, s + 4).foreground().color()
      and (not fmt(te, s).hasProperty(MARK)
           or fmt(te, s).underlineColor() == fmt(te, s).foreground().color()))
tick(te)
own_kept(te, s, "☑→☐")

# B) ☑ → spremi → učitaj → ☐
n, te, s = setup()
tick(te)
m = StickyNote(app, None, n.get_data()); te2 = m.text_edit
s2 = te2._check_text_start(te2.document().begin())
tick(te2)
own_kept(te2, s2, "☑ spremi→učitaj ☐")

# C) Ctrl+Z nakon ☑ vraća ☐ s korisnikovim precrtavanjem
n, te, s = setup()
tick(te); QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
QApplication.processEvents()
check("Ctrl+Z nakon ☑: „abc” precrtano, „def” nije",
      fmt(te, s).fontStrikeOut() and not fmt(te, s + 4).fontStrikeOut())

# D) ☑ red → bullet (K-46)
n, te, s = setup()
tick(te)
te.moveCursor(QTextCursor.MoveOperation.End)
n._fmt_bullet(QTextListFormat.Style.ListDisc); QApplication.processEvents()
own_kept(te, 0, "☑ → bullet")

# E) ☐ red → bullet (K-46)
n, te, s = setup()
te.moveCursor(QTextCursor.MoveOperation.End)
n._fmt_bullet(QTextListFormat.Style.ListDisc); QApplication.processEvents()
own_kept(te, 0, "☐ → bullet")

# F) ☐ red → gumb checkliste isključi
n, te, s = setup()
te.moveCursor(QTextCursor.MoveOperation.End)
n._toggle_checklist(); QApplication.processEvents()
own_kept(te, 0, "☐ → bez checkliste")

# Qt 6.4.2 crta i PRECRTAVANJE bojom oznake (izmjereno: probe_k51_strike_colour.py) —
# oznaka mora uvijek biti boja kojom je tekst NACRTAN, inače crta odskače.
def mark_matches(f, tag):
    check(f"{tag}: boja oznake = boja teksta (crta ne odskače)",
          f.hasProperty(MARK) and f.underlineColor().rgba() == f.foreground().color().rgba(),
          (f.underlineColor().name(QColor.NameFormat.HexArgb), f.foreground().color().name(QColor.NameFormat.HexArgb)))

from PyQt6.QtGui import QColor
from sticky_notes import export

# G) tamna bilješka: highlighter crta tamnu varijantu → i oznaku u njoj
n, te, s = setup()
tick(te)
mark_matches(fmt(te, s), "☑ svijetla")
te.set_display_dark(True); QApplication.processEvents()
blk = te.document().begin()
drawn = [r.format for r in blk.layout().formats() if r.start <= s - blk.position() < r.start + r.length]
check("☑ tamna: highlighter nacrta „abc”", bool(drawn))
if drawn:
    f = QTextCharFormat(fmt(te, s)); f.merge(drawn[-1])
    mark_matches(f, "☑ tamna (nacrtano)")

# H) PDF tamne bilješke (klon bez highlightera)
clone = te.document().clone()
export._display_palette(clone, True)
c = QTextCursor(clone); c.setPosition(s); c.setPosition(s + 1, QTextCursor.MoveMode.KeepAnchor)
mark_matches(c.charFormat(), "☑ PDF tamne bilješke")
te.set_display_dark(False)

# I) korisnik oboji ☑ red (odluka B: formatiranje doseže ☑ redove)
n, te, s = setup()
tick(te)
te.selectAll(); n._apply_text_color("#c0392b"); QApplication.processEvents()
mark_matches(fmt(te, s), "☑ nova boja teksta")
tick(te)
own_kept(te, s, "☑ obojen → ☐")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
