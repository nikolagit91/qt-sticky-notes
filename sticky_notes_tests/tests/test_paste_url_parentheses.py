"""K-129 (review 2026-12, prolaz 3, mjerenje): link sa zagradom u URL-u.

Lijepljenje `https://en.wikipedia.org/wiki/Python_(programming_language)` dalo je
link BEZ zadnje „)” → otvara krivu stranicu. Lijepljenje je svaku „)” s kraja
skidalo kao interpunkciju, i kad je zagrada otvorena unutar samog URL-a. Sad se
„)” skida samo ako nema para u URL-u; interpunkcija iza linka i dalje ostaje izvan.

Pravi ulaz: Ctrl+V (QTest) s običnim tekstom u međuspremniku.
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
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()


def paste(text):
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); te = n.text_edit; te.setFocus(); QApplication.processEvents()
    QApplication.clipboard().setText(text)
    QTest.keyClick(te, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier); QApplication.processEvents()
    links = []
    b = te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); cf = f.charFormat()
            if cf.isAnchor() and cf.anchorHref():
                links.append((f.text(), cf.anchorHref()))
            it += 1
        b = b.next()
    return te.toPlainText(), links


W = "https://en.wikipedia.org/wiki/Python_(programming_language)"
cases = [
    ("Wikipedia: zagrada dio URL-a", f"vidi {W} ovdje", [(W, W)]),
    ("Wikipedia na kraju rečenice", f"vidi {W}.", [(W, W)]),
    ("Wikipedia u zagradi", f"(vidi {W})", [(W, W)]),
    ("upit sa zagradom", "x https://example.com/a?y=(2)", [("https://example.com/a?y=(2)",) * 2]),
    ("zagrada IZA linka ostaje izvan", "(vidi https://example.com/a).", [("https://example.com/a",) * 2]),
    ("točka iza linka ostaje izvan", "www.example.com/put.", [("www.example.com/put", "http://www.example.com/put")]),
    ("adresa u adresi (K-190)", "www.google.com/url?q=https://example.com/a", [("www.google.com/url?q=https://example.com/a", "http://www.google.com/url?q=https://example.com/a")]),
    ("adresa u adresi, sa shemom", "https://a.example/?u=http://b.example/", [("https://a.example/?u=http://b.example/",) * 2]),
    ("navodnici oko linka", '"https://example.com/b"', [("https://example.com/b",) * 2]),
]
for name, text, want in cases:
    plain, links = paste(text)
    check(f"{name}: link točan", links == want, links)
    check(f"{name}: tekst netaknut", plain == text, repr(plain))

# Klik: i bilješka spremljena prije K-190 ima takav link bez „http://” — klik nije radio ništa.
from sticky_notes import widgets
opened = []
widgets.subprocess.Popen = lambda cmd, **k: opened.append(cmd[1])
te = app.create_new_note("").text_edit
for href, want in (("www.google.com/url?q=https://example.com/a", "http://www.google.com/url?q=https://example.com/a"),
                   ("WWW.example.com", "http://WWW.example.com"), ("https://example.com/www.", "https://example.com/www."),
                   ("javascript:www.", None)):
    opened.clear(); te.open_link(href)
    check(f"klik na {href!r}", opened == ([want] if want else []), opened)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
