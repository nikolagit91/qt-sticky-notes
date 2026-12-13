"""Search palette: Enter on the FIRST result, the "No matching notes" line,
click-away closing only once the palette has settled, and what a result row
paints (review 2026-12, pass 2, gap T27).

Measured: `0 <= row` → `0 < row` (Enter and click did nothing on the first
result — the one selected by default), the empty-results line shown the wrong
way round, the click-away gate armed from the start or never, and a row that
paints "Untitled" instead of the note's title all passed the whole suite.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_palrows_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtCore import Qt, QEvent, QRect
from PyQt6.QtGui import QPainter, QImage
from PyQt6.QtWidgets import QApplication, QStyleOptionViewItem
from PyQt6.QtTest import QTest

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

from sticky_notes.app import StickyNotesApp
from sticky_notes.i18n import tr

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()

first = app.create_new_note(content="kiwi first")
second = app.create_new_note(content="kiwi second")
first.set_title("Fruit list")
app.processEvents()

revealed = []
app.reveal_note = lambda n: revealed.append(n)

def deact(p):
    QApplication.sendEvent(p, QEvent(QEvent.Type.WindowDeactivate)); app.processEvents()

# ── Enter on the first (default-selected) result ────────────────────────────
app.show_search(); app.processEvents()
p = app._search_palette
QTest.keyClicks(p.search, "kiwi"); app.processEvents()
check("setup: two results, the first selected", p.list.count() == 2 and p.list.currentRow() == 0,
      (p.list.count(), p.list.currentRow()))
want = p._row_notes[0]
QTest.keyClick(p.search, Qt.Key.Key_Return); app.processEvents()
check("Enter on the first result reveals that note", revealed == [want], revealed)
check("…and closes the palette", not p.isVisible())

# ── empty results line ─────────────────────────────────────────────────────
app.show_search(); app.processEvents()
check("results: the list is shown, 'No matching notes' is not",
      not p.list.isHidden() and p.empty.isHidden())
QTest.keyClicks(p.search, "no-such-word"); app.processEvents()
check("no results: 'No matching notes' is shown, the list is not",
      p.list.isHidden() and not p.empty.isHidden())
revealed.clear()
QTest.keyClick(p.search, Qt.Key.Key_Return); app.processEvents()
check("Enter with no results reveals nothing", revealed == [], revealed)
p.close(); app.processEvents()

# ── click-away (deactivation) closes only after the palette has settled ─────
QTest.qWait(300)       # let the arming timers of the earlier opens fire first
app.show_search(); app.processEvents()
deact(p)
check("deactivation right after opening does NOT close it", p.isVisible())
QTest.qWait(400)
QApplication.sendEvent(p, QEvent(QEvent.Type.WindowActivate)); app.processEvents()
check("activation does not close it", p.isVisible())
p.resize(p.width() + 1, p.height()); app.processEvents()
check("an ordinary event (resize) does not close it", p.isVisible())
deact(p)
check("deactivation once settled closes it (click-away)", not p.isVisible())
app.show_search(); app.processEvents()
deact(p)
check("re-opened: the gate is closed again", p.isVisible())
p.close(); app.processEvents()

# ── what a result row paints ────────────────────────────────────────────────
class Rec(QPainter):
    def __init__(self, dev):
        super().__init__(dev); self.texts = []
    def drawText(self, rect, flags, text):
        self.texts.append(text); super().drawText(rect, flags, text)

app.show_search(); app.processEvents()
QTest.keyClicks(p.search, "kiwi"); app.processEvents()
d = p.list.itemDelegate()
img = QImage(540, 60, QImage.Format.Format_ARGB32)
for row in range(p.list.count()):
    note = p._row_notes[row]
    opt = QStyleOptionViewItem(); opt.rect = QRect(0, 0, 540, 60)
    painter = Rec(img)
    d.paint(painter, opt, p.list.model().index(row, 0))
    painter.end()
    check(f"row {row}: paints the title, then the snippet",
          painter.texts == [note.display_title(), note.text_edit.toPlainText()], painter.texts)
    check(f"row {row}: never the 'Untitled' placeholder for a named note",
          tr("Untitled") not in painter.texts, painter.texts)
p.close(); app.processEvents()

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
