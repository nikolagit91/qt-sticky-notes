"""Guard (K-237, review 2026-12 pass 7 comb 14): a sub-item comes back in its own look, not in
the bold, italic or font of an item above it.

A sub-list is written INSIDE the <li> above, and what the text has just like the note's own font
(not bold, not italic, that family) Qt leaves out there. So "B, title, Enter, B off, text, Enter,
Tab, sub" came back with a bold "sub".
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
from PyQt6.QtGui import QTextCursor, QTextListFormat
from PyQt6.QtTest import QTest
from sticky_notes.app import StickyNotesApp
from sticky_notes.note import StickyNote

app = StickyNotesApp(sys.argv[:1]); app._autosave_timer.stop()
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
def bullets(te): te.textCursor().createList(QTextListFormat.Style.ListDisc); pump()
def paste(te, html=None, text="x", mods=CT):
    m = QMimeData()
    if text is not None: m.setText(text)
    if html is not None: m.setHtml(html)
    app.clipboard().setMimeData(m); key(te, K.Key_V, mods)
def again(n):
    """The note as the saved file gives it back."""
    return StickyNote(app, "again", json.loads(json.dumps(n.get_data()))).text_edit

DISC, DEC = QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListDecimal
def lines(te):
    """(text, bold?, italic?, font, size) as seen, in order."""
    out, b = [], te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); it += 1; c = f.charFormat(); x = c.font()
            out.append((f.text(), x.bold(), x.italic(), (c.fontFamilies() or [te.document().defaultFont().family()])[0], x.pointSize() if c.fontPointSize() else te.document().defaultFont().pointSize()))
        b = b.next()
    return out
def turn(n, what, on):
    if what == "bold": n._fmt_bold()
    elif what == "italic": n._fmt_italic()
    else: n._apply_font_family(OTHER if on else n.text_edit.document().defaultFont().family())
    pump()
OTHER = "Noto Serif"
def build(what, plan, style=DISC):
    """plan: "+a" = turned on before typing a, "-a" = off; ">" = Tab first, "<" = Shift+Tab first."""
    n, te = new(); n._fmt_bullet(style)
    for i, step in enumerate(plan.split()):
        if i: key(te, K.Key_Return)
        while step[0] in "<>": key(te, *((K.Key_Tab,) if step[0] == ">" else (K.Key_Backtab, SH))); step = step[1:]
        if step[0] in "+-": turn(n, what, step[0] == "+"); step = step[1:]
        typ(te, step)
    return n, te
def has(line, what): return {"bold": line[1], "italic": line[2], "font": line[3] == OTHER}[what]

PLANS = {"+title -text >sub": "title", "+title >-text >sub": "title", "+title >more >-sub >deep": "title more",
         "+title -text >sub <next >last": "title", "+title -text >+sub >-deep": "title sub",
         "+title >sub": "title sub", "-title +text >sub": "text sub"}
for what in ("bold", "italic", "font"):
    for style in (DISC, DEC):
        for plan, on in PLANS.items():
            if plan.startswith("-"): plan_ = plan[1:]
            else: plan_ = plan
            n, te = build(what, plan_, style); seen = lines(te)
            check(f"{what}, {style.name}, {plan}: setup", [l[0] for l in seen if has(l, what)] == on.split(), seen)
            t = again(n); check(f"{what}, {style.name}, {plan}: the same after a restart", lines(t) == seen, lines(t))
            second = StickyNote(app, "z", {"id": "z", "content": t.saved_html(), "content_type": "html"}).text_edit
            check("  …and a second one", lines(second) == seen, lines(second))
    # copied, and an ordinary line below the list
    n, te = build(what, "+title -text >sub"); seen = lines(te)
    key(te, K.Key_A, CT); key(te, K.Key_C, CT); m, to = new(); key(to, K.Key_V, CT)
    check(f"{what}: copied and pasted", lines(to) == seen, lines(to))
    for plan, off in (("+title >-sub", False), ("+one two >sub", True)):       # off: turned off on that line
        n, te = build(what, plan); key(te, K.Key_Return); key(te, K.Key_Return)
        if off: turn(n, what, False)
        typ(te, "below"); seen = lines(te)
        check(f"{what}, {plan}: a line below the list", lines(again(n)) == seen and not has(seen[-1], what), lines(again(n)))
    # …and the number of an item (the item's own format) stays: sub-item in the same look, or not
    for plan in ("+one two >sub", "+one two >-sub"):
        n, te = build(what, plan, DEC); own = [has(("", f.font().bold(), f.font().italic(), (f.fontFamilies() or [""])[0]), what)
                                               for f in (x.document().findBlockByNumber(1).charFormat() for x in (te, again(n)))]
        check(f"{what}, {plan}: the number of the second item", own == [True, True], own)
    # saving writes nothing into the note
    n, te = build(what, "+title -text >sub"); html, steps = te.toHtml(), te.document().availableUndoSteps(); n.get_data()
    check(f"{what}: saving leaves the note as it was", (te.toHtml(), te.document().availableUndoSteps()) == (html, steps))

# a note whose own font and size are not the app's
app._default_font_family, app._default_font_size = "Liberation Sans", 17
for what in ("bold", "italic", "font"):
    n, te = build(what, "+title -text >sub"); seen = lines(te); t = again(n)
    check(f"{what}, other default font: the same after a restart", lines(t) == seen, (seen, lines(t)))

print()
if fails: print(f"{len(fails)} FAIL"); sys.stdout.flush(); os._exit(1)
print("ALL PASS"); sys.stdout.flush(); os._exit(0)
