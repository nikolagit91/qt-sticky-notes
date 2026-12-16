"""Guard: Enter in a dialog's input field does what the field is for — it never
falls through to whatever button Qt happens to pick.

Root cause (review 2026-11 pass 4, third comb, measured): input fields
(QLineEdit, spin/time boxes, lists) pass Enter on to their dialog, and a dialog
with NO explicit default button lets Qt make the first "auto-default" button in
the tab chain the default. Before:
- K-83 Settings → Default font → Choose Font: Enter = Cancel (after typing a
  name, and after picking in the list); typing filtered the list but left the
  OLD, now hidden font highlighted, so "Select" kept it.
- K-84 Reminder: date/time typed + Enter → reminder "in 10 min" instead.
- K-85 Note colour: a typo in the hex field + Enter → the note turned yellow
  (first swatch) and the menu closed, instead of the red error border.
- K-86 Settings: Enter right after opening pressed the UI-scale "−".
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
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

import datetime
from PyQt6.QtWidgets import (QApplication, QDialog, QPushButton, QLineEdit, QListWidget,
                             QTimeEdit, QDateEdit, QAbstractSpinBox, QTabWidget, QMessageBox)
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import Qt, QTimer, QTime, QDate
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
K = Qt.Key


def settings_dlg():
    return [w for w in app._open_windows if w.windowTitle() == "Settings"][0]


print("K-83: Settings → Default font → Choose Font")
app.show_settings(); QTest.qWait(80)
dlg = settings_dlg()
font_btn = [b for b in dlg.findChildren(QPushButton) if b.text() == app._default_font_family][0]
fams = sorted(set(QFontDatabase.families()))
target = next(f for f in fams if f != font_btn.text() and "Mono" in f)
other = next(f for f in fams if f not in (font_btn.text(), target))
seen = {}

def run_picker(action):
    def drive():
        pk = [w for w in QApplication.topLevelWidgets() if isinstance(w, QDialog)
              and w.windowTitle() == "Choose Font" and w.isVisible()][0]
        action(pk, pk.findChildren(QLineEdit)[0], pk.findChildren(QListWidget)[0])
        QTest.qWait(30)
        seen["open"] = pk.isVisible()
        if pk.isVisible():
            pk.reject()
    QTimer.singleShot(80, drive)
    font_btn.click()

def type_and_enter(pk, s, lst):
    QTest.keyClicks(s, target); QTest.qWait(10)
    cur = lst.currentItem()
    seen["current"] = (cur.text(), cur.isHidden()) if cur else None
    QTest.keyClick(s, K.Key_Return)
run_picker(type_and_enter)
check("typing a name highlights a VISIBLE match", seen["current"] == (target, False), seen["current"])
check("typed name + Enter chooses it", font_btn.text() == target, font_btn.text())

def pick_in_list_and_enter(pk, s, lst):
    lst.setFocus(); lst.setCurrentItem(lst.findItems(other, Qt.MatchFlag.MatchExactly)[0])
    QTest.keyClick(lst, K.Key_Return)
run_picker(pick_in_list_and_enter)
check("font picked in the list + Enter chooses it", font_btn.text() == other, font_btn.text())

def type_and_select(pk, s, lst):
    QTest.keyClicks(s, target); QTest.qWait(10)
    [b for b in pk.findChildren(QPushButton) if b.text() == "Select"][0].click()
run_picker(type_and_select)
check("typed name + Select (no click in the list) chooses it", font_btn.text() == target, font_btn.text())

def esc(pk, s, lst):
    QTest.keyClick(s, K.Key_Escape)
run_picker(esc)
check("Esc still cancels", font_btn.text() == target and seen["open"] is False)

# A search with NO match (a typo): typing "a", "ar", "ara"… moved the highlight
# to a match that the next letter then hid — Enter/Select chose that font the
# user could not see (review 2026-12 K-175). Nothing visible = nothing to pick.
# The first letter must hide the CURRENT font (else the highlight never moves).
NOHIT = next(c for c in "abcdefghijklmnopqrstuvwxyz" if c not in target.lower()
             and any(c in f.lower() for f in fams)) + "zzqq"
assert not any(NOHIT.lower() in f.lower() for f in fams)
def no_match(press):
    def act(pk, s, lst):
        QTest.keyClicks(s, NOHIT); QTest.qWait(10)
        sel = [b for b in pk.findChildren(QPushButton) if b.text() == "Select"][0]
        seen["visible"] = sum(not lst.item(i).isHidden() for i in range(lst.count()))
        seen["select_on"] = sel.isEnabled()
        press(s, sel); QTest.qWait(10)
        seen["still_open"] = pk.isVisible()
        if pk.isVisible():              # fixing the typo works again at once
            s.clear(); QTest.keyClicks(s, other); QTest.qWait(10)
            cur = lst.currentItem()
            seen["fixed"] = (cur is not None and not cur.isHidden() and sel.isEnabled())
    return act
for how, press in (("Enter", lambda s, sel: QTest.keyClick(s, K.Key_Return)),
                   ("Select", lambda s, sel: sel.click())):
    seen.clear(); run_picker(no_match(press))
    check(f"no match + {how}: the font stays", seen["visible"] == 0 and font_btn.text() == target, font_btn.text())
    check(f"no match + {how}: picker stays open, Select is off", seen["still_open"] and not seen["select_on"], seen)
    check(f"no match + {how}: correcting the search re-enables Select", seen.get("fixed") is True, seen)

def select_state(pk, s, lst):
    seen["on_open"] = [b for b in pk.findChildren(QPushButton) if b.text() == "Select"][0].isEnabled()
run_picker(select_state)
check("picker opens on the current font: Select works at once", seen["on_open"] is True)
_keep = (dlg._staged_font, font_btn)
dlg._staged_font = "No Such Font 9"; app._build_settings_content(dlg); QTest.qWait(20)
font_btn = [b for b in dlg.findChildren(QPushButton) if b.text() == "No Such Font 9"][0]
run_picker(select_state)
check("current font not installed, nothing highlighted: Select is off", seen["on_open"] is False)
dlg._staged_font = _keep[0]; app._build_settings_content(dlg); QTest.qWait(20)
font_btn = [b for b in dlg.findChildren(QPushButton) if b.text() == target][0]

# Focus opens in the search box; Up/Down there used to do nothing, so the
# arrows only worked after a click in the list (GNOME report on K-83).
def arrows_from_search(pk, s, lst):
    seen["focus"] = pk.focusWidget() is s or pk.focusWidget()
    # Offscreen nothing is active; with NO app focus widget an item view grabs
    # focus on arrow navigation (Qt: focusWidget() == indexWidget(old) == None).
    # On a desktop the picker is the active window — reproduce that.
    pk.activateWindow(); QTest.qWait(20)
    start = lst.currentRow()
    QTest.keyClick(s, K.Key_Down); seen["down"] = lst.currentRow() - start
    QTest.keyClick(s, K.Key_Down); QTest.keyClick(s, K.Key_Up)
    seen["up"] = lst.currentRow() - start
    seen["still_in_search"] = pk.focusWidget() is s or type(pk.focusWidget()).__name__
    QTest.keyClicks(s, "Mono"); QTest.qWait(10)
    first = lst.currentRow()
    QTest.keyClick(s, K.Key_Down)
    cur = lst.currentItem()
    seen["filtered"] = (lst.currentRow() > first, cur.isHidden() if cur else None)
    seen["pick"] = cur.text() if cur else None
    QTest.keyClick(s, K.Key_Return)
run_picker(arrows_from_search)
check("picker opens with the cursor in the search box", seen["focus"] is True, seen["focus"])
check("Down in the search box moves the list highlight", seen["down"] == 1, seen["down"])
check("Up in the search box moves it back", seen["up"] == 1, seen["up"])
check("…and typing stays in the search box", seen["still_in_search"] is True, seen["still_in_search"])
check("Down after filtering lands on a VISIBLE match", seen["filtered"] == (True, False), seen["filtered"])
check("arrow-picked font + Enter chooses it", font_btn.text() == seen["pick"], (font_btn.text(), seen["pick"]))

# T35 (review 2026-12, prolaz 6): filtering re-highlights only when the current
# font got HIDDEN — a still-visible choice made with the arrows must stay put.
def keep_visible_highlight(pk, s, lst):
    pk.activateWindow(); QTest.qWait(20)
    QTest.keyClicks(s, "Mono"); QTest.qWait(10)
    QTest.keyClick(s, K.Key_Down)
    seen["kept_before"] = lst.currentItem().text() if lst.currentItem() else None
    QTest.keyClick(s, K.Key_Backspace); QTest.qWait(10)     # "Mon": broader, choice still visible
    cur = lst.currentItem()
    seen["kept_after"] = (cur.text(), cur.isHidden()) if cur else None
    QTest.keyClick(s, K.Key_Escape)
run_picker(keep_visible_highlight)
check("widening the filter keeps the arrow-picked (visible) font highlighted",
      seen["kept_after"] == (seen["kept_before"], False), (seen["kept_before"], seen["kept_after"]))

print("K-86: Settings — Enter never presses a random button")
for w in list(app._open_windows): w.close()
QTest.qWait(30)
app._ui_scale = 1.5
app.show_settings(); QTest.qWait(80)
dlg = settings_dlg()
QTest.keyClick(QApplication.focusWidget() or dlg, K.Key_Return); QTest.qWait(20)
check("Enter right after opening does not stage a UI-scale change", app._pending_ui_scale is None,
      app._pending_ui_scale)
check("…and Settings stays open", dlg.isVisible())
clicked = []
for b in dlg.findChildren(QPushButton):
    b.clicked.connect(lambda *_, b=b: clicked.append(b.text()))
tabs = dlg.findChildren(QTabWidget)[0]
for i in range(tabs.count()):
    tabs.setCurrentIndex(i); QTest.qWait(10)
    for f in tabs.widget(i).findChildren(QAbstractSpinBox):
        if f.isVisible():
            f.setFocus(); QTest.keyClick(f, K.Key_Return); QTest.qWait(10)
check("Enter in the number fields presses no button", clicked == [], clicked)
app._set_theme("dark"); QTest.qWait(50)
QTest.keyClick(QApplication.focusWidget() or dlg, K.Key_Return); QTest.qWait(20)
check("…also after a live theme rebuild of Settings", app._pending_ui_scale is None, app._pending_ui_scale)
app._set_theme("light")
for w in list(app._open_windows): w.close()
app._pending_restart = False; app._pending_ui_scale = None

print("K-84: Reminder — typed date/time + Enter")
n = app.create_new_note(); n.show(); QTest.qWait(50)
want = datetime.datetime.combine(datetime.date.today() + datetime.timedelta(days=1), datetime.time(9, 30))
for field in ("time", "date"):
    n.set_reminder(None)
    n._open_reminder_dialog(); QTest.qWait(50)
    rd = n._reminder_dlg
    de = rd.findChildren(QDateEdit)[0]; te = rd.findChildren(QTimeEdit)[0]
    de.setDate(QDate.currentDate().addDays(1)); te.setTime(QTime(9, 30))
    f = te if field == "time" else de
    f.setFocus(); QTest.qWait(10)
    QTest.keyClick(f, K.Key_Return); QTest.qWait(30)
    got = datetime.datetime.fromtimestamp(n._reminder) if n._reminder else None
    check(f"Enter in the {field} field sets the typed time", got == want, got)

print("K-85: Note colour — hex field")
n._set_color("#80deea"); QTest.qWait(20)
res = {}
def hex_enter(text):
    def drive():
        pk = [w for w in QApplication.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible()
              and w.findChildren(QLineEdit)][-1]
        le = pk.findChildren(QLineEdit)[0]
        le.setFocus(); le.setText(text); QTest.qWait(10)
        QTest.keyClick(le, K.Key_Return); QTest.qWait(20)
        res["open"] = pk.isVisible(); res["red"] = "#e53935" in le.styleSheet()
        if pk.isVisible():
            pk.reject()
    QTimer.singleShot(80, drive)
    n._open_color_palette()
hex_enter("zzz")
check("a typo + Enter leaves the colour alone", n.color == "#80deea", n.color)
check("…keeps the menu open with the red border", res.get("open") is True and res.get("red") is True, res)
hex_enter("#ffab91")
check("a valid hex + Enter applies it and closes", n.color == "#ffab91" and res.get("open") is False,
      (n.color, res))

print()
if fails:
    print(f"FAIL: {len(fails)}"); sys.exit(1)
print("ALL PASS")
