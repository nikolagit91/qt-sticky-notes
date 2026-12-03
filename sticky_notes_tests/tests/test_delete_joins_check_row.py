"""Delete at the END of a line whose next line is a checklist row joins that
row's TEXT, the box goes — like Delete at the end of a line above a bullet
item ("b1" + "b2" → "b1b2"). Review 2026-11 re-comb K-25 (2026-11-23): Qt
joined the whole row, box glyph included: "naslov☐ kruh", "☐ kruh☐ mlijeko"
— a box in the middle of the text. One Ctrl+Z, caret back.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_deljoin_")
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

from PyQt6.QtWidgets import QMessageBox, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CHECK_EMPTY, CHECK_DONE

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key; M = Qt.KeyboardModifier
E = CHECK_EMPTY + " "


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def key(te, k, m=M.NoModifier):
    QTest.keyClick(te, k, m); QApplication.processEvents(); QApplication.processEvents()


def place(te, bn, col):
    b = te.document().findBlockByNumber(bn)
    c = QTextCursor(b); c.setPosition(b.position() + col); te.setTextCursor(c)


def rows(te):
    out = []; b = te.document().begin()
    while b.isValid():
        out.append((b.text().replace("\u00a0", " "), QTextCursor(b).blockFormat().indent())); b = b.next()
    return out


def caret(te):
    c = te.textCursor(); return (c.blockNumber(), c.positionInBlock())


def items(te, *texts):
    """'naslov', then checklist items."""
    QTest.keyClicks(te, "naslov"); key(te, K.Key_Return)
    for i, t in enumerate(texts):
        if i == 0:
            QTest.keyClicks(te, t); te.toggle_checklist()
        else:
            key(te, K.Key_Return); QTest.keyClicks(te, t)
    QApplication.processEvents()


def undo_check(label, te, h0, c0):
    key(te, K.Key_Z, M.ControlModifier)
    check(f"{label}: one Ctrl+Z restores the note", te.toHtml() == h0)
    check(f"{label}: Ctrl+Z puts the caret back", caret(te) == c0, f"{c0} → {caret(te)}")


# ── a plain line above a checklist row ──────────────────────────────────────
for label, mods in (("Delete", M.NoModifier), ("Ctrl+Delete", M.ControlModifier)):
    n, te = fresh(); items(te, "kruh"); place(te, 0, 6)
    h0, c0 = te.toHtml(), caret(te)
    key(te, K.Key_Delete, mods)
    check(f"{label} at the end of a plain line: the row's text joins it, the box goes",
          rows(te) == [("naslovkruh", 0)], rows(te))
    check(f"{label}: the caret stays at the join", caret(te) == (0, 6), caret(te))
    undo_check(label, te, h0, c0)

# ── an item above another item ──────────────────────────────────────────────
n, te = fresh(); items(te, "kruh", "mlijeko"); place(te, 1, 6)
h0, c0 = te.toHtml(), caret(te)
key(te, K.Key_Delete)
check("Delete at the end of an item: the next item's text joins it",
      rows(te) == [("naslov", 0), (E + "kruhmlijeko", 0)], rows(te))
undo_check("item + item", te, h0, c0)

# ── the joined row had a child: it stays a checklist item, with a parent ────
n, te = fresh(); items(te, "a", "b", "c"); key(te, K.Key_Tab)          # c under b
place(te, 1, 3); key(te, K.Key_Delete)
check("joined parent's child now hangs under the joined item",
      rows(te) == [("naslov", 0), (E + "ab", 0), (E + "c", 1)], rows(te))
n, te = fresh(); items(te, "b", "c"); key(te, K.Key_Tab)
place(te, 0, 6); h0, c0 = te.toHtml(), caret(te); key(te, K.Key_Delete)
check("joined into a plain line: the orphaned child moves up a level",
      rows(te) == [("naslovb", 0), (E + "c", 0)], rows(te))
undo_check("plain + parent", te, h0, c0)

# ── unchanged behaviour ─────────────────────────────────────────────────────
n, te = fresh(); QTest.keyClicks(te, "naslov"); key(te, K.Key_Return); key(te, K.Key_Return)
QTest.keyClicks(te, "kruh"); te.toggle_checklist(); place(te, 1, 0); key(te, K.Key_Delete)
check("an EMPTY line above: the row moves up whole (b06a863)",
      rows(te) == [("naslov", 0), (E + "kruh", 0)], rows(te))
n, te = fresh(); items(te, "kruh"); te.toggle_checkbox(te.document().findBlockByNumber(1).position())
place(te, 0, 6); key(te, K.Key_Delete)
check("a CHECKED row below is not joined (locked)", rows(te) == [("naslov", 0), (CHECK_DONE + " kruh", 0)], rows(te))
n, te = fresh(); items(te, "kruh"); place(te, 0, 3); key(te, K.Key_Delete)
check("Delete in the middle of a line deletes a letter", rows(te)[0] == ("nasov", 0), rows(te))
n, te = fresh(); QTest.keyClicks(te, "b1"); n._fmt_bullet(QTextListFormat.Style.ListDisc)
key(te, K.Key_Return); QTest.keyClicks(te, "b2"); place(te, 0, 2); key(te, K.Key_Delete)
check("bullet reference: b1 + b2 → b1b2", rows(te) == [("b1b2", 0)], rows(te))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
