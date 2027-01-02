"""A link to a file asks the disk once, not once per letter (review 2026-12 O-153).

Whether it is a file or a folder decides the link's colour. Pasted text was
looked at letter by letter and asked for each one: on a slow network disk a
single link held the app for over a second.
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail != '' and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
app._snap_to_grid = app._snap_to_notes = app._snap_size = False
def pump():
    for _ in range(6):
        app.processEvents(); app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

import sticky_notes.widgets as W
from PyQt6.QtCore import QMimeData
from PyQt6.QtGui import QTextCursor
os.makedirs(os.path.join(_SB, "folder")); open(os.path.join(_SB, "file.txt"), "w").close()
folder, file = f"file://{_SB}/folder", f"file://{_SB}/file.txt"
n = app.create_new_note(); n.show(); te = n.text_edit; te.setFocus(); pump()
asked = []
isdir = os.path.isdir
def counting(p):
    if str(p).startswith(_SB + "/f"): asked.append(p)
    return isdir(p)
def paste(html):
    te.clear(); md = QMimeData(); md.setHtml(html); md.setText("x"); asked.clear()
    os.path.isdir = counting
    try: te.insertFromMimeData(md); pump()
    finally: os.path.isdir = isdir
def colour(word):
    """The colour of every letter of `word`."""
    at = te.toPlainText().index(word); out = set()
    for i in range(len(word)):
        c = QTextCursor(te.document()); c.setPosition(at + i + 1)
        out.add((c.charFormat().anchorHref(), c.charFormat().foreground().color().name()))
    return out

paste(f'<p>see <a href="{folder}">a long name of the folder</a> and <a href="{file}">a long name of the file</a>'
      f' and <a href="https://ex.com">a page</a></p>')
check("two links, two questions", sorted(asked) == [f"{_SB}/file.txt", f"{_SB}/folder"], len(asked))
check("the folder has the folder's colour", colour("a long name of the folder") == {(folder, W.link_color("folder", False))}, colour("a long name of the folder"))
check("the file has the file's colour", colour("a long name of the file") == {(file, W.link_color("file", False))}, colour("a long name of the file"))
check("the page has the page's colour", colour("a page") == {("https://ex.com", W.link_color("web", False))}, colour("a page"))

# Code turned back into text gives its links their colour back: the same question.
app._code_blocks = True
te.clear(); c = te.textCursor(); te._insert_link(c, "a long name of the folder", folder, te._plain_format()); pump()
c = te.textCursor(); c.select(QTextCursor.SelectionType.Document); te.setTextCursor(c); pump()
n.btn_code.click(); pump()
check("setup: the link is code", te._is_code_block(te.document().begin()))
asked.clear(); os.path.isdir = counting
try: n.btn_code.click(); pump()
finally: os.path.isdir = isdir
check("code off: one link, one question", not te._is_code_block(te.document().begin()) and len(asked) == 1, len(asked))
check("…and the link has its colour back", colour("a long name of the folder") == {(folder, W.link_color("folder", False))}, colour("a long name of the folder"))

print("ALL PASS" if not fails else f"{len(fails)} FAIL")
sys.stdout.flush(); os._exit(1 if fails else 0)
