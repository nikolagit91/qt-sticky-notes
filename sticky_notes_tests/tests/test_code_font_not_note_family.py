"""Guard (review 2026-11 K-35, user report 2026-11-24 "small boxes in this
note, a new note is fine"): the CODE font never becomes the note's font.

Root cause (measured): the toolbar mirrors the caret's font into the note's
family (_current_font_family). With the caret in code that is Monospace — and
the note's family is what is saved (font_family) and what a re-ink (theme
flip, the auto theme, a colour, a restart) hands the editor as the family to
return to when code is turned off. So once the caret had stood in code, code
turned off stayed Monospace, and so did the text typed after it — the note
went monospace for good.
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_cfnf_")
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
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import CODE_FONT_FAMILY

app = StickyNotesApp(sys.argv[:1])
for e in list(app.notes.values()):
    e.hide(); e.deleteLater()
app.notes.clear()
app._code_blocks = True


def fresh():
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te


def caret(te, where):
    c = te.textCursor(); c.movePosition(where); te.setTextCursor(c)
    QApplication.processEvents()


def last_line_family(te):
    b = te.document().lastBlock()
    c = QTextCursor(b); c.setPosition(b.position() + 1)
    return c.charFormat().fontFamilies()


# ── code block: the caret stands in it, then a re-ink ────────────────────────
n, te = fresh()
family = n._current_font_family
check("setup: the note's family is not the code font", family != CODE_FONT_FAMILY, family)
te.insertPlainText("tekst\nkod")
te.toggle_code_block()
caret(te, QTextCursor.MoveOperation.Start)
caret(te, QTextCursor.MoveOperation.End)          # back into the code
n._apply_ink()                                     # theme flip / colour / restart
check("caret in a code block: the note's family is unchanged",
      n._current_font_family == family, n._current_font_family)
check("…the saved family is the note's, not the code font",
      n.get_data()["font_family"] == family, n.get_data()["font_family"])
check("…code is turned off into the note's family",
      te.code_revert_family == family, te.code_revert_family)
te.toggle_code_block(); QApplication.processEvents()
check("…the un-coded line is in the note's family", last_line_family(te) == [family],
      last_line_family(te))
n.hide()

# ── inline code: the caret stands in it ──────────────────────────────────────
n, te = fresh()
family = n._current_font_family
te.toggle_inline_code(); QTest.keyClicks(te, "x = 1"); QApplication.processEvents()
n._apply_ink()
check("caret in inline code: the note's family is unchanged",
      n._current_font_family == family, n._current_font_family)
check("…the saved family is the note's", n.get_data()["font_family"] == family,
      n.get_data()["font_family"])
n.hide()

# ── a family the user PICKS is still the note's (the mirror keeps working) ───
n, te = fresh()
QTest.keyClicks(te, "abc")
n._apply_font_family("DejaVu Serif"); QApplication.processEvents()
check("a picked family becomes the note's", n.get_data()["font_family"] == "DejaVu Serif",
      n.get_data()["font_family"])
n.hide()

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
