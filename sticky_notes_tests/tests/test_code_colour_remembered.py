"""Boja plocice koda racuna se jednom po boji, ne iznova pri svakom osvjezavanju
(review 2026-12 K-275).

_code_inline_bg trazi najmanju prozirnost kroz ~175 pokusaja (~2 ms), a note_ink
je zove za svaku biljesku, svaki redak Managera i svaki pomak kursora: uz 50
biljeski korak klizaca prozirnosti trajao je 107 ms umjesto 40. Broji se POSAO
(racunanja svjetline), ne vrijeme — vrijeme ovisi o racunalu.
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

from PyQt6.QtGui import QColor
import sticky_notes.theme as T

calls = [0]
real = T._rel_luminance
def counted(c):
    calls[0] += 1
    return real(c)
T._rel_luminance = counted

def cost(f):
    calls[0] = 0
    f()
    return calls[0]

base = QColor("#c3e8d1")
T.note_ink(base)
again = cost(lambda: T.note_ink(QColor("#c3e8d1")))
check(f"ista boja drugi put: bez novog trazenja ({again} racunanja)", again <= 3)

faded = QColor("#c3e8d1"); faded.setAlpha(120)
again = cost(lambda: T.note_ink(faded))
check(f"prozirnost ne trazi novu boju ({again} racunanja)", again <= 3)

# Zapamceno mora biti isto sto i izracunato, za svijetle i tamne biljeske
for hexa in ("#fff59d", "#c3e8d1", "#ffffff", "#2b2b30", "#000000", "#1e3a5f"):
    first = T.note_ink(QColor(hexa)).code_inline_bg.rgba()
    second = T.note_ink(QColor(hexa)).code_inline_bg.rgba()
    check(f"{hexa}: zapamcena boja ista kao prva, prozirna",
          first == second and 0 < QColor.fromRgba(first).alpha() <= T.CODE_INLINE_MAX_ALPHA)
a, b = T.note_ink(QColor("#fff59d")), T.note_ink(QColor("#2b2b30"))
check("svijetla i tamna biljeska imaju razlicitu plocicu",
      a.code_inline_bg.rgba() != b.code_inline_bg.rgba())

# Tko dobivenu boju promijeni, ne smije je promijeniti svima
kept = T.note_ink(QColor("#fff59d")).code_inline_bg.rgba()
T.note_ink(QColor("#fff59d")).code_inline_bg.setAlpha(7)
check("promjena dobivene boje ne kvari zapamcenu",
      T.note_ink(QColor("#fff59d")).code_inline_bg.rgba() == kept)

print("\nSVE OK" if not fails else f"\nPALO: {fails}")
sys.stdout.flush()
os._exit(1 if fails else 0)
