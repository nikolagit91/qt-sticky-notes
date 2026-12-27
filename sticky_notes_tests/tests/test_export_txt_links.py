"""K-75 (audit „ostavljeno” 2026-12-07, korisnik „kreni sve po preporuci”): TXT izvoz
ne smije izgubiti adresu linka.

Link na mapu/datoteku izvozio se samo kao IME („mapa”), a link zalijepljen iz weba s
vlastitim tekstom („klikni ovdje”) bez adrese — u TXT-u je adresa nestajala (PDF i ODT
je čuvaju). Sad: „tekst (adresa)”, za lokalne datoteke putanja. Kad je tekst već sama
adresa (upisan/zalijepljen URL, „www.…”), ne ponavlja se.

Pravi ulaz: lijepljenje (`insertFromMimeData`), izvoz kroz `_export_as("txt")`.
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
from PyQt6.QtCore import QMimeData, QUrl, Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
OUT = os.path.join(_SB, "linkovi.txt")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (OUT, ""))
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
MAPA = os.path.join(_SB, "Projekti")
os.makedirs(MAPA)


def note():
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.show(); te = n.text_edit; te.setFocus(); QApplication.processEvents()
    return n, te


def paste(te, *, html=None, text=None, urls=None):
    m = QMimeData()
    if urls is not None: m.setUrls(urls)
    if html is not None: m.setHtml(html)
    if text is not None: m.setText(text)
    te.insertFromMimeData(m); QApplication.processEvents()


def txt(n):
    n._export_as("txt")
    return open(OUT, encoding="utf-8").read()


# 1) link na mapu (iz upravitelja datoteka) → ime + putanja
n, te = note()
paste(te, urls=[QUrl.fromLocalFile(MAPA)])
out = txt(n)
check("mapa: ime i putanja", out == f"Projekti ({MAPA})\n", repr(out))

# 2) link s vlastitim tekstom (zalijepljen iz weba) → tekst + adresa
n, te = note()
paste(te, html='<p>vidi <a href="https://example.org/upute">klikni ovdje</a> danas</p>',
      text="vidi klikni ovdje danas")
out = txt(n)
check("web link s tekstom: „tekst (adresa)”",
      out == "vidi klikni ovdje (https://example.org/upute) danas\n", repr(out))

# 2b) tekst je adresa, ali DRUGA (razlikuju se tek iza drugog „://”) → vidi se prava (T49)
n, te = note()
paste(te, html='<p><a href="https://a.example/?u=http://prava.example">https://a.example/?u=http://druga.example</a></p>',
      text="https://a.example/?u=http://druga.example")
out = txt(n)
check("tekst linka je druga adresa → ispisana i prava",
      out == "https://a.example/?u=http://druga.example (https://a.example/?u=http://prava.example)\n", repr(out))

# 3) zalijepljena adresa / „www.” → bez ponavljanja
n, te = note()
paste(te, text="https://example.org/a i www.example.com/b")
out = txt(n)
check("adresa kao tekst se ne ponavlja",
      out == "https://example.org/a i www.example.com/b\n", repr(out))
n, te = note()
paste(te, text="www.google.com/url?q=https://example.com")
out = txt(n)
check("„www.” adresa s „://” unutra se ne ponavlja (O-98)",
      out == "www.google.com/url?q=https://example.com\n", repr(out))

# 4) dio linka podebljan (dva fragmenta istog linka) → adresa jednom
n, te = note()
paste(te, html='<a href="https://example.org/x">jedan dva</a>', text="jedan dva")
c = te.textCursor(); c.setPosition(0); c.setPosition(5, QTextCursor.MoveMode.KeepAnchor)
te.setTextCursor(c); QTest.keyClick(te, Qt.Key.Key_B, Qt.KeyboardModifier.ControlModifier)
QApplication.processEvents()
out = txt(n)
check("link u dva fragmenta → adresa samo jednom",
      out == "jedan dva (https://example.org/x)\n", repr(out))

# 5) link u stavci checkliste: kućica ostaje „[ ] ”
n, te = note()
n._toggle_checklist(); QApplication.processEvents()
paste(te, urls=[QUrl.fromLocalFile(MAPA)])
out = txt(n)
check("checklista: „[ ] ime (putanja)”", out == f"[ ] Projekti ({MAPA})\n", repr(out))

# 6) pola emojija (pokvaren HTML): izvoz nije uspio i ispraznio je postojeću datoteku (K-191)
for h, want in (("<p>prije &#55357; poslije \U0001f600</p>", "prije \ufffd poslije \U0001f600\n"),):
    n, te = note(); paste(te, html=h)
    open(OUT, "w").write("stari sadrzaj"); said = []
    QMessageBox.warning = staticmethod(lambda *a, **k: said.append(a[2]))
    n._export_as("txt"); got = open(OUT, encoding="utf-8").read()
    check("pola emojija: izvoz uspije", got == want and not said, (got, said))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
