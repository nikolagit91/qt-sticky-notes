"""Guard (K-144): a PDF's only links are the note's real links.

Before (review 2026-12, pass 3 comb 2): the PDF turned every anchor into a link
annotation — the checklist boxes (anchors to the app-internal x-sticky-check: a
click in a PDF viewer tried to open it) and text that merely CARRIES an empty
link address (typed after a box; recolor_links clears a link that way) as links
to nothing. The ODT has been cleaned of both (_odt_checkboxes, K-141); the PDF
was not.
"""
import sys, os, tempfile, atexit, shutil, re, zlib
_SB = tempfile.mkdtemp(prefix="sn_k144_")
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
def check(name, cond, info=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}" + (f"   {info}" if info and not cond else ""))
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_HREF
from sticky_notes import export

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.show(); app.processEvents(); te.setFocus()
te.toggle_checklist(); QTest.keyClicks(te, "prva stavka")
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, "druga")
QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClick(te, Qt.Key.Key_Return)
md = QMimeData(); md.setHtml('<a href="https://example.com/x">pravi link</a>'); md.setText("pravi link")
te.insertFromMimeData(md)
te.toggle_checkbox(te.document().begin().position()); app.processEvents()

def uris(path):
    raw = open(path, "rb").read()
    found = re.findall(rb"/URI\s*\(([^)]*)\)", raw)
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", raw, re.S):
        try:
            found += re.findall(rb"/URI\s*\(([^)]*)\)", zlib.decompress(m.group(1)))
        except Exception:
            pass
    return [u.decode() for u in found]

for label, colour in (("light note", n.color), ("dark note", "#2b2b2b"), ("no page colour", None)):
    pdf = os.path.join(_SB, "n.pdf")
    export.to_pdf(te.document(), pdf, colour)
    got = uris(pdf)
    check(f"{label}: no link to the app-internal {CHECK_HREF}", CHECK_HREF not in got, got)
    check(f"{label}: no empty link", "" not in got, got)
    check(f"{label}: the real link is still a link", got == ["https://example.com/x"], got)

c = QTextCursor(te.document()); c.setPosition(0); c.setPosition(1, QTextCursor.MoveMode.KeepAnchor)
check("the live note is untouched (the box is still its clickable anchor)",
      c.charFormat().isAnchor() and c.charFormat().anchorHref() == CHECK_HREF)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
