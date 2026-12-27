"""Guard (K-231, O-97, review 2026-12 pass 7 comb 11): the ids of the ACTIVE notes in a
damaged or hand-edited notes.json.

An id that is a list or an object stopped the app from starting at all (a set of ids was
built from it, outside any guard; since K-121). Two notes with ONE id opened as two windows,
but only the second was saved: the first left notes.json without a word. Such a note now
gets an id of its own, as one in the Archive or Trash does (K-192).
"""
import sys, os, json, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
_DATA = os.path.join(_SB, ".local", "share", "sticky_notes")
os.makedirs(_DATA, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)


from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QImage, QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

NOTES = os.path.join(_DATA, "notes.json"); ARCHIVE = os.path.join(_DATA, "archived.json")
def write(data, path=NOTES): json.dump(data, open(path, "w", encoding="utf-8"))
def disk(): return json.load(open(NOTES, encoding="utf-8"))
write([{"id": "ok", "content": "first"}, {"id": [1], "content": "in a list"}, {"id": {"a": 1}, "content": "in an object"},
       {"id": ["x"], "content": "unreadable", "reminder": "x"}])
app = None
try:
    app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
except TypeError as e:
    check("the app starts", False, e); print(f"\n{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
check("the app starts", True)
K, M = Qt.Key, Qt.KeyboardModifier
CT, SH = M.ControlModifier, M.ShiftModifier

def pump():
    for _ in range(5): app.processEvents()
def key(te, k, m=M.NoModifier): QTest.keyClick(te, k, m); pump()
def typ(te, t): QTest.keyClicks(te, t); pump()
def new(text=""):
    for old in list(app.notes.values())[:-8]:       # ACTIVE_LIMIT: a question nobody answers here
        app._close_note_widget(old); del app.notes[old.note_id]
    n = app.create_new_note(); n.show(); n.text_edit.setFocus(); pump()
    if text: typ(n.text_edit, text)
    return n, n.text_edit
def select(te, a, b):
    c = te.textCursor(); c.setPosition(a); c.setPosition(b, QTextCursor.MoveMode.KeepAnchor); te.setTextCursor(c); pump()
def paste(te, text="", html=None):
    m = QMimeData(); m.setText(text)
    if html is not None: m.setHtml(html)
    app.clipboard().setMimeData(m); key(te, K.Key_V, CT)
def put(te, picture=False, **data):
    m = QMimeData()
    for f, v in data.items(): m.setData(f.replace("__", "/").replace("_", "-"), v)
    if picture: m.setImageData(QImage(8, 8, QImage.Format.Format_RGB32))
    app.clipboard().setMimeData(m); key(te, K.Key_V, CT)

from PyQt6.QtWidgets import QMessageBox
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
def texts(): return sorted(n.text_edit.toPlainText() for n in app.notes.values())
def load(data):
    for old in list(app.notes.values()): app._close_note_widget(old)
    app.notes.clear(); app._storage_alerts.clear(); write(data); app._load_notes(); pump()

check("all readable notes are open", texts() == ["first", "in a list", "in an object"], texts())
check("their ids can be used", all(isinstance(i, str) for i in app.notes), list(app.notes))
check("a good id is left alone", "ok" in app.notes)
app._do_save()
check("nothing is lost in the file", len(disk()) == 4, disk())
check("the unreadable one is kept as it was",
      {"id": ["x"], "content": "unreadable", "reminder": "x"} in disk())

# one note that cannot be written must not stop the others because of an id in the file
n = app.notes["ok"]; real = n.get_data; n.get_data = lambda: 1 / 0
app._do_save(); check("a save with such an id in the file still works", len(disk()) == 4 and not app._failed_writes, app._failed_writes)
n.get_data = real

# O-97: one id twice (and three times)
load([{"id": "same", "content": "one"}, {"id": "same", "content": "two"}, {"id": "z", "content": "z"}, {"id": "same", "content": "three"}])
check("one id three times: all notes open", texts() == ["one", "three", "two", "z"], texts())
check("... the first keeps the id", app.notes["same"].text_edit.toPlainText() == "one")
app._do_save(); ids = [d["id"] for d in disk()]
check("... all are saved, each with its own id", len(ids) == len(set(ids)) == 4, ids)
load(disk()); check("... and open again", texts() == ["one", "three", "two", "z"], texts()); again = sorted(app.notes)
check("... under the same ids", again == sorted(ids), again)

# an unreadable note first, then a good one with its id: both stay in the file
load([{"id": "u", "content": "bad", "reminder": "x"}, {"id": "u", "content": "good"}])
app._do_save(); check("an unreadable note and a good one with its id are both kept", len(disk()) == 2, disk())

# numbers, an empty and a missing id work as before
load([{"id": 7, "content": "seven"}, {"id": "", "content": "empty"}, {"content": "none"}, {"id": None, "content": "null"}])
check("a number stays the id", 7 in app.notes); check("empty / missing / null: all open", len(app.notes) == 4, list(app.notes))

# K-121 still holds: a note found both here and in the Archive stays active only
write([{"id": "m", "content": "moved"}, {"id": "k", "content": "kept"}], ARCHIVE); app._load_archived_notes()
load([{"id": "m", "content": "moved"}])
check("a moved note's leftover in the Archive is dropped", [d["id"] for d in app.archived_notes] == ["k"], app.archived_notes)

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
