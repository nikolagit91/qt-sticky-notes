"""Guard (review 2026-12 O-86): two Settings hints said something the app does not do.

- Snapping & Tray: "The grid size below sets the spacing" — the field is ABOVE the hint.
- Appearance: search was listed among the windows that take a new theme only the next
  time they are opened — an open search palette follows it at once.

Each claim is compared with the built window, in every language.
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QLabel, QSpinBox
from PyQt6.QtCore import QPoint
from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import LANGUAGES, set_language, tr
from sticky_notes.search_palette import SearchPalette

app = StickyNotesApp(sys.argv[:1])

# (above, below) and the word for "search" as the old hint wrote it
WORDS = {
    "en": ("above", "below", "search"),        "hr": ("iznad", "ispod", "pretraga"),
    "de": ("oben", "unten", "Suche"),          "es": ("de arriba", "de abajo", "búsqueda"),
    "fr": ("ci-dessus", "ci-dessous", "recherche"), "ru": ("выше", "ниже", "поиск"),
    "zh": ("上方", "下方", "搜索"),              "pt": ("acima", "abaixo", "busca"),
    "it": ("sopra", "sotto", "ricerca"),       "pl": ("powyżej", "poniżej", "wyszukiwanie"),
    "ja": ("上の", "以下", "検索"),
}
check("every language is covered", set(WORDS) == {c for c, _ in LANGUAGES})

def pump():
    for _ in range(5): app.processEvents()

app.show_settings(); pump()
dlg = next(w for w in app._open_windows if w.windowTitle() == "Settings")
labels = [l.text() for l in dlg.findChildren(QLabel)]
snap_src  = next(t for t in labels if t.startswith("Notes snap when you drop them"))
theme_src = next(t for t in labels if t.startswith("Sets the look of the app's windows"))

grid = next(s for s in dlg.findChildren(QSpinBox) if (s.minimum(), s.maximum()) == (5, 100))
hint = next(l for l in dlg.findChildren(QLabel) if l.text() == snap_src)
dlg._tabs.setCurrentIndex([dlg._tabs.tabText(i) for i in range(dlg._tabs.count())].index("Snapping && Tray")); pump()
field_above = grid.mapTo(dlg, QPoint(0, 0)).y() < hint.mapTo(dlg, QPoint(0, 0)).y()

app._search_palette = SearchPalette(app)
before = app._search_palette._frame.styleSheet()
app._toggle_theme(); pump()
live = app._search_palette._frame.styleSheet() != before

for code, _name in LANGUAGES:
    set_language(code)
    above, below, search = WORDS[code]
    snap = tr(snap_src); theme = tr(theme_src)
    check(f"{code}: translated", code == "en" or (snap != snap_src and theme != theme_src))
    right, wrong = (above, below) if field_above else (below, above)
    check(f"{code}: grid hint points where the field is", right in snap and wrong not in snap, snap[-70:])
    check(f"{code}: search is listed as late only if it is late",
          (search.lower() in theme.lower()) != live, theme[-110:])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
os._exit(1 if fails else 0)
