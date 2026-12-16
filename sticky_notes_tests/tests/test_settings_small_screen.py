"""Guard (review 2026-12 K-178): Settings on a screen too low for them.

They need 841-909 px; a 1366x768 laptop, or 1920x1080 at 150 %, leaves about 700.
The window opened taller than the screen, and made lower it CUT its controls (fields
and buttons half their height) with no way to scroll. Now a tab that does not fit
scrolls, the window opens no taller than the screen, and the tab names and the
Close / Restart row stay put.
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

slot_errors = []
sys.excepthook = lambda *e: (slot_errors.append(f"{e[0].__name__}: {e[1]}"), sys.__excepthook__(*e))
from PyQt6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QComboBox, QLabel, QPushButton,
                             QSlider, QSpinBox, QScrollArea, QApplication, QWidget)
from PyQt6.QtCore import Qt, QPoint, QPointF
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
app = StickyNotesApp(sys.argv[:1])
app._theme_scheduler._timer.stop()
def pump():
    for _ in range(10): app.processEvents()
REAL_ROOM = StickyNotesApp._screen_room
def open_settings(room):
    for w in app._open_windows[:]: w.close()
    pump(); app._screen_room = lambda *_: room
    app.show_settings(); pump()
    d = next(w for w in app._open_windows if w.windowTitle() == "Settings" and w.isVisible())
    d.activateWindow(); pump(); return d
def controls(page):
    return [c for c in page.findChildren(QWidget) if c.isVisibleTo(page)
            and isinstance(c, (QLabel, QAbstractButton, QAbstractSpinBox, QComboBox, QSlider))]
def cut(page):
    """Controls drawn lower than they need."""
    return [c for c in controls(page) if c.height() <
            (c.heightForWidth(c.width()) if c.hasHeightForWidth() else c.minimumSizeHint().height()) - 2]
def tab(d, name):
    t = d._tabs; t.setCurrentIndex([t.tabText(i) for i in range(t.count())].index(name)); pump()
    return t.currentWidget()
def bar(d): return d._tabs.currentWidget().verticalScrollBar()
NAMES = ("General", "Note", "Appearance", "Snapping && Tray", "Backup", "Language")

print("a big screen")
d = open_settings(1400)
check("window only as tall as needed", 700 < d.height() < 1000, d.height())
for n in NAMES:
    w = tab(d, n)
    check(f"{n}: nothing cut, no scroll bar", not cut(w) and not w.verticalScrollBar().isVisible(), (len(cut(w)), w.verticalScrollBar().maximum()))
w = tab(d, "Appearance"); app._set_theme_mode("auto"); pump()
check("Auto's extra rows still fit", not cut(d._tabs.currentWidget()) and not bar(d).isVisible())
app._set_theme_mode("light"); pump()

print("a low screen")
for room in (690, 500):
    d = open_settings(room)
    check(f"{room}: window not taller than the screen", d.height() <= room, d.height())
    for n in NAMES:
        w = tab(d, n)
        check(f"{room} {n}: nothing is cut", not cut(w), [type(c).__name__ for c in cut(w)])
        check(f"{room} {n}: no sideways scrolling", w.horizontalScrollBar().maximum() == 0 or not w.horizontalScrollBar().isVisible())
    tab(d, "Note"); check(f"{room}: Note scrolls", bar(d).isVisible() and bar(d).maximum() > 0)
    tab(d, "Language"); check(f"{room}: a short tab has no scroll bar", not bar(d).isVisible())
    close = next(b for b in d.findChildren(QPushButton) if b.text() == "Close")
    y = close.mapTo(d, QPoint(0, close.height())).y()
    check(f"{room}: Close is inside the window, whole", y <= d.height() and close.height() >= close.minimumSizeHint().height(), y)

print("the wheel scrolls the page, it must not turn the settings it passes over")
tab(d, "Note"); snap0 = (app._note_border, app._theme_mode, app._note_opacity)
def wheel(c, dy=-120):
    """As Qt delivers a real one: to the control, then up its parents until taken
    (it does not do that for an event a test sends)."""
    g = QPointF(c.mapToGlobal(c.rect().center()))
    while c is not None:
        e = QWheelEvent(QPointF(c.mapFromGlobal(g.toPoint())), g, QPoint(), QPoint(0, dy), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        if (QApplication.sendEvent(c, e) and e.isAccepted()) or c.isWindow(): break
        c = c.parentWidget()
    pump()
page = d._tabs.currentWidget()
size = next(s for s in page.findChildren(QSpinBox) if s.maximum() == 72); border = page.findChildren(QComboBox)[0]
for c, read in ((size, size.value), (border, border.currentIndex)):
    bar(d).setValue(0); pump(); v = read(); wheel(c)
    check(f"{type(c).__name__}: value kept, page moved", read() == v and bar(d).value() > 0, (v, read(), bar(d).value()))
size.setFocus(); pump(); v = size.value(); wheel(size)
check("the control being edited still takes the wheel", size.value() != v, size.value())
d = open_settings(1400); tab(d, "Note"); size = next(s for s in d.findChildren(QSpinBox) if s.maximum() == 72); v = size.value(); wheel(size)
check("nothing to scroll: the wheel works on controls as before", size.value() != v, size.value())

ctl = [c for i in range(d._tabs.count()) for c in d._tabs.widget(i).findChildren((QAbstractSpinBox, QComboBox, QSlider))]
check("the wheel never moves the keyboard focus", len(ctl) >= 9 and
      all(c.focusPolicy() == Qt.FocusPolicy.StrongFocus for c in ctl), len(ctl))
areas = [d._tabs.widget(i) for i in range(d._tabs.count())]
check("the scroll area is no stop for Tab, never scrolls sideways", all(
      a.focusPolicy() == Qt.FocusPolicy.NoFocus
      and a.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff for a in areas))
room = REAL_ROOM(d); avail = d.screen().availableGeometry().height()
check("the real limit: the screen less the title bar", avail - 80 <= room < avail, (room, avail))
from sticky_notes.theme import UI
d = open_settings(500)
for name in ("dark", "light"):
    if app._theme != name: app._toggle_theme(); pump()
    w = tab(d, "Language"); px = d.grab().toImage()
    at = w.mapTo(d, QPoint(w.width() // 2, w.height() - 20))
    check(f"{name}: a tab shows the window's background", px.pixelColor(at).name() == UI.WINDOW_BG, (px.pixelColor(at).name(), UI.WINDOW_BG))
    w = tab(d, "Note"); b = bar(d); b.setValue(0); pump(); px = b.grab().toImage(); mid = px.width() // 2
    track, handle = px.pixelColor(mid, px.height() - 4).name(), px.pixelColor(mid, 12).name()
    check(f"{name}: the scroll bar is in the app's theme", handle == UI.TEXT_MUTED and track != handle
          and d.grab().toImage().pixelColor(b.mapTo(d, QPoint(mid, b.height() - 4))).name() == UI.WINDOW_BG, (track, handle))

print("keyboard, theme change")
d = open_settings(500); tab(d, "Note"); border = d._tabs.currentWidget().findChildren(QComboBox)[0]
d._tabs.tabBar().setFocus(); pump(); bar(d).setValue(0)
for _ in range(40):
    if d.focusWidget() is border: break
    QTest.keyClick(d.windowHandle(), Qt.Key.Key_Tab); pump()
top = border.mapTo(d._tabs.currentWidget().viewport(), QPoint(0, 0)).y()
check("Tab brings a control below the edge into view", d.focusWidget() is border and 0 <= top <= d._tabs.currentWidget().viewport().height() - border.height(), top)
pos = bar(d).value(); app._toggle_theme(); pump()
check("a theme change keeps the place", pos > 0 and bar(d).value() == pos, (pos, bar(d).value()))
check("no exceptions", not slot_errors, slot_errors)
print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
os._exit(1 if fails else 0)
