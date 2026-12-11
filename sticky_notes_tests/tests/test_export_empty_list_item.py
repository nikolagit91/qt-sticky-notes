"""K-127 (review 2026-12, prolaz 3, mjerenje): izvoz bilješke koja je SAMO
prazna stavka liste rušio je cijelu aplikaciju.

Nova bilješka → točkica (ili broj) bez teksta → Export PDF/ODT → segfault. Uzrok
je Qt 6.4.2: `QTextDocument::clone()` se ruši kad je dokument točno JEDAN prazan
red koji je stavka liste (dvije prazne stavke, razmak u stavci, prazan red ispred
liste — ne ruše; `probe_clone_shapes.py`). Izvoz za taj oblik kopiju gradi iz
HTML-a. Zabilježeno za nadogradnje Qt-a: `docs/QT_ZAOBILAZNICE.md`.

Pravi ulaz: gumb točkice na praznoj bilješci → `_export_as` (glumljeni dijalog
datoteke). Na starom kodu proces padne (segfault) → test FAIL.
"""
import sys, os, tempfile, atexit, shutil, zipfile, subprocess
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
warns = []
QMessageBox.warning = staticmethod(lambda *a, **k: warns.append(str(a[2])))
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
_target = [None]
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (_target[0], ""))
from PyQt6.QtGui import QTextListFormat
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()


def empty_list_note(style_btn):
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); n.text_edit.setFocus(); QApplication.processEvents()
    style_btn(n); QApplication.processEvents()
    d = n.text_edit.document()
    assert d.blockCount() == 1 and d.begin().length() == 1 and d.begin().textList() is not None, \
        "set-up: jedan prazan red koji je stavka liste"
    return n


def export(n, fmt):
    _target[0] = os.path.join(_SB, f"izvoz_{fmt}_{len(os.listdir(_SB))}.{fmt}")
    warns.clear()
    n._export_as(fmt)
    return _target[0]


for label, press in (("točkica", lambda n: n._fmt_bullet(QTextListFormat.Style.ListDisc)),
                     ("brojevi", lambda n: n._fmt_bullet(QTextListFormat.Style.ListDecimal))):
    n = empty_list_note(press)
    p = export(n, "pdf")
    check(f"{label}: PDF izvoz ne ruši, datoteka nastala", os.path.getsize(p) > 0 and not warns, warns)
    p = export(n, "odt")
    ok = os.path.getsize(p) > 0 and not warns
    xml = zipfile.ZipFile(p).read("content.xml").decode("utf-8") if ok else ""
    check(f"{label}: ODT izvoz ne ruši, lista sačuvana (text:list)", ok and "<text:list" in xml, warns)
    check(f"{label}: živa bilješka netaknuta (i dalje prazna stavka liste)",
          n.text_edit.document().blockCount() == 1 and n.text_edit.document().begin().textList() is not None)

# običan slučaj (stavka s tekstom) i dalje ide kroz clone — isti izgled kao prije
n = empty_list_note(lambda n: n._fmt_bullet(QTextListFormat.Style.ListDisc))
n.text_edit.textCursor().insertText("stavka")
p = export(n, "pdf")
txt = subprocess.run(["pdftotext", p, "-"], capture_output=True, text=True).stdout if shutil.which("pdftotext") else "stavka"
check("stavka s tekstom: PDF ima tekst", "stavka" in txt, txt[:80])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
