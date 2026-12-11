"""Guard (K-138): right-click Cut / Delete do exactly what Ctrl+X / Delete do.

Before (review 2026-12, pass 3 comb 1): the context menu's Cut and Delete were
Qt's own actions, so they skipped the editor's key rules. Select all + menu
Cut on a note with a list left an EMPTY BULLET (the keys take the list off —
user report 2026-11-23), and a multi-line cut/delete skipped the list's marker
room refit (K-15). The menu was only rerouted when a checked row was touched.

Each case is run once with the keys and once through the real
contextMenuEvent (QMenu.exec patched to trigger the action), and the results
must match: document, list state, clipboard, and what one Ctrl+Z gives back.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_k138_")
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

from PyQt6.QtWidgets import QMessageBox, QMenu, QApplication
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QTextCursor, QTextListFormat, QContextMenuEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
n = app.create_new_note(); te = n.text_edit
n.resize(420, 300); n.show(); app.processEvents(); te.setFocus()

def settle():
    for _ in range(3):
        app.processEvents()

def bullets(words):
    te.clear(); settle()
    QTest.keyClicks(te, words[0]); settle()
    c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c)
    n._fmt_bullet(QTextListFormat.Style.ListDisc); settle()
    c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
    for w in words[1:]:
        QTest.keyClick(te, Qt.Key.Key_Return); QTest.keyClicks(te, w); settle()

def big_second_item():
    """Item 2 in 48pt: the list's shared marker room (K-15) is sized by it."""
    from PyQt6.QtGui import QTextCharFormat
    b = te.document().begin().next()
    c = QTextCursor(b); c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
    f = QTextCharFormat(); f.setFontPointSize(48); c.mergeCharFormat(f)
    cf = b.charFormat(); cf.setFontPointSize(48)
    c.setBlockCharFormat(cf)
    te._apply_check_margins(); settle()

def select(start, end):
    c = te.textCursor(); c.setPosition(start)
    c.setPosition(end if end >= 0 else te.document().characterCount() - 1, QTextCursor.MoveMode.KeepAnchor)
    te.setTextCursor(c)

def menu(name):
    orig = QMenu.exec
    def run(m, *a, **k):
        next(x for x in m.actions() if x.objectName() == name).trigger()
    QMenu.exec = run
    try:
        te.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse,
                                              QPoint(5, 5), te.mapToGlobal(QPoint(5, 5))))
    finally:
        QMenu.exec = orig
    settle()

def snapshot():
    doc = te.document(); b = doc.begin(); lists, margins = [], []
    while b.isValid():
        lists.append(b.textList() is not None); margins.append(b.blockFormat().leftMargin())
        b = b.next()
    return {"text": te.toPlainText(), "lists": lists, "margins": margins,
            "clip": QApplication.clipboard().text()}

# (label, words, selection start, end (-1 = end), key action)
CASES = [
    ("select all + Cut, bullet list",    ["x", "alpha", "beta"], 0, -1, "cut"),
    ("select all + Delete, bullet list", ["x", "alpha", "beta"], 0, -1, "delete"),
    ("multi-line Cut inside a list",     ["one", "a much longer item", "two", "three"], 2, 20, "cut"),
    ("multi-line Delete inside a list",  ["one", "a much longer item", "two", "three"], 2, 20, "delete"),
    ("multi-line Cut takes the 48pt item", ["one", "BIG", "two", "three"], 2, 9, "cut big"),
    ("multi-line Delete takes the 48pt item", ["one", "BIG", "two", "three"], 2, 9, "delete big"),
]

for label, words, s, e, what in CASES:
    print(f"[{label}]")
    res = {}
    for how in ("keys", "menu"):
        bullets(words)
        if what.endswith(" big"):
            big_second_item()
        QApplication.clipboard().setText("<none>")
        select(s, e)
        if how == "keys":
            if what.startswith("cut"):
                QTest.keyClick(te, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
            else:
                QTest.keyClick(te, Qt.Key.Key_Delete)
            settle()
        else:
            menu("edit-cut" if what.startswith("cut") else "edit-delete")
        after = snapshot()
        if what.endswith(" big"):
            print(f"    {how}: margins {after['margins']}")
        QTest.keyClick(te, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); settle()
        res[how] = (after, te.toPlainText())
    k, m = res["keys"], res["menu"]
    check(f"{label}: same text as the keys", k[0]["text"] == m[0]["text"], (k[0]["text"], m[0]["text"]))
    check(f"{label}: same list state as the keys", k[0]["lists"] == m[0]["lists"], (k[0]["lists"], m[0]["lists"]))
    check(f"{label}: same marker room as the keys", k[0]["margins"] == m[0]["margins"], (k[0]["margins"], m[0]["margins"]))
    check(f"{label}: same clipboard as the keys", k[0]["clip"] == m[0]["clip"], (k[0]["clip"], m[0]["clip"]))
    check(f"{label}: one Ctrl+Z gives back the same", k[1] == m[1], (k[1], m[1]))

# the concrete user-visible symptom, stated on its own
bullets(["x", "alpha", "beta"]); select(0, -1); menu("edit-cut")
check("menu Cut of everything leaves no empty bullet", te.document().begin().textList() is None)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
