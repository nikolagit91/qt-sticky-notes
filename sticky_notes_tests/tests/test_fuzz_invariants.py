"""Random-action tester (review 2026-11, pass 7 — user 2026-11-29: "a tester
that finds what reading misses"). Every input goes through the REAL paths a
user has — keys, mouse clicks, Shift-selections, the toolbar's methods —
because a selection set directly in code skips guards that exist only on
those paths (K-27, K-44) and reports false findings. After every action the
agreed invariants are checked: no row both bullet and checklist (K-46), no
list row in code (K-33), no box mid-line, every box clickable (K-57), no
checklist sub-item of nothing (K-60), parent checked iff its sub-items are,
a ☑ row looks done, one Ctrl+Z = exactly the state before and Ctrl+Y the
state after (K-22, K-58, K-59), save + reload keeps the structure.

Seeded: every seed is reproducible on its own (the clipboard is cleared).
FUZZ_FROM / FUZZ_TO / FUZZ_STEPS widen a run; FUZZ_DUMP=1 prints the HTML
difference of an undo failure; FUZZ_REPLAY=seed:step prints the state before
each of the last steps. Qt limits it tolerates (measured on a bare
QTextEdit): Ctrl+Z doesn't restore the BLOCK char format of an empty line
or of a list item (the marker's look) — invisible / Qt's own.

Found on its first runs: K-58…K-62 and the K-60 follow-ups (11 of 60 seeds
clean before the fixes, 59 after — the last one is the Qt limit above).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_fuzz_")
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
from sticky_notes.widgets import CHECK_EMPTY

app = StickyNotesApp(sys.argv[:1])
K = Qt.Key
DISC = QTextListFormat.Style.ListDisc


def fresh():
    for e in list(app.notes.values()):
        e.hide(); e.deleteLater()
    app.notes.clear()
    n = app.create_new_note(); te = n.text_edit
    n.show(); QApplication.processEvents(); te.setFocus()
    return n, te



# ── Random-action fuzzer: every input goes through the REAL paths a user has
# (keys, mouse clicks, Shift-selections, toolbar methods); after each action
# the agreed invariants are checked. Seeded: a failure is reproducible.
import random, traceback
from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QTextDocument
from sticky_notes.widgets import CHECK_DONE, CHECK_HREF, _DONE_ALPHA

DISC = QTextListFormat.Style.ListDisc
STYLES = [QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListSquare,
          QTextListFormat.Style.ListDecimal, QTextListFormat.Style.ListLowerAlpha]
M = Qt.KeyboardModifier
NO, SH, CT, AL = M.NoModifier, M.ShiftModifier, M.ControlModifier, M.AltModifier
CHARS = list("akrx A2")


def settle():
    for _ in range(3):
        QApplication.processEvents()


def press(te, k, mod=NO):
    QTest.keyClick(te, k, mod); settle()


def click_at(te, pos):
    c = QTextCursor(te.document()); c.setPosition(pos)
    r = te.cursorRect(c)
    QTest.mouseClick(te.viewport(), Qt.MouseButton.LeftButton, NO, QPoint(r.x() + 1, r.center().y()))
    settle()


def actions(n, te, rnd):
    doc = te.document()
    L = doc.characterCount() - 1
    return [
        # (name, weight, edits?, callable)
        ("type", 14, True, lambda: (QTest.keyClicks(te, rnd.choice(CHARS)), settle())),
        ("Enter", 10, True, lambda: press(te, K.Key_Return)),
        ("Shift+Enter", 3, True, lambda: press(te, K.Key_Return, SH)),
        ("Backspace", 6, True, lambda: press(te, K.Key_Backspace)),
        ("Delete", 4, True, lambda: press(te, K.Key_Delete)),
        ("Tab", 5, True, lambda: press(te, K.Key_Tab)),
        ("Shift+Tab", 4, True, lambda: press(te, K.Key_Backtab, SH)),
        ("☑", 5, True, lambda: (n._toggle_checklist(), settle())),
        ("bullet", 5, True, lambda: (n._fmt_bullet(rnd.choice(STYLES)), settle())),
        ("remove list", 2, True, lambda: (n._fmt_bullet(None), settle())),
        ("{ }", 2, True, lambda: (n._toggle_code_block(), settle())),
        ("Ctrl+M", 2, True, lambda: (n._toggle_inline_code(), settle())),
        ("Ctrl+B", 2, True, lambda: press(te, K.Key_B, CT)),
        ("size", 2, True, lambda: (n._apply_font_size(rnd.choice([10, 13, 24, 40]),
                                                       te.textCursor()), settle())),
        ("click", 10, False, lambda: click_at(te, rnd.randint(0, max(0, L)))),
        ("Left", 3, False, lambda: press(te, K.Key_Left)),
        ("Right", 3, False, lambda: press(te, K.Key_Right)),
        ("Up", 2, False, lambda: press(te, K.Key_Up)),
        ("Down", 2, False, lambda: press(te, K.Key_Down)),
        ("Home", 2, False, lambda: press(te, K.Key_Home)),
        ("Shift+Left", 3, False, lambda: press(te, K.Key_Left, SH)),
        ("Shift+Right", 3, False, lambda: press(te, K.Key_Right, SH)),
        ("Shift+Down", 3, False, lambda: press(te, K.Key_Down, SH)),
        ("Shift+Up", 2, False, lambda: press(te, K.Key_Up, SH)),
        ("Shift+End", 2, False, lambda: press(te, K.Key_End, SH)),
        ("Ctrl+A", 1, False, lambda: press(te, K.Key_A, CT)),
        ("Ctrl+C", 3, False, lambda: press(te, K.Key_C, CT)),
        ("Ctrl+V", 4, True, lambda: press(te, K.Key_V, CT)),
        ("Ctrl+Shift+V", 2, True, lambda: press(te, K.Key_V, CT | SH)),
        ("Ctrl+X", 2, True, lambda: press(te, K.Key_X, CT)),
        ("Alt+Up", 1, True, lambda: press(te, K.Key_Up, AL)),
        ("Alt+Down", 1, True, lambda: press(te, K.Key_Down, AL)),
    ]


def rows(te):
    out, b = [], te.document().begin()
    while b.isValid():
        l = b.textList()
        out.append((b.text(), ("L%d" % l.format().indent()) if l else "",
                    "C" if te._is_code_block(b) else "", b.blockFormat().indent()))
        b = b.next()
    return out


def structure(doc_html):
    """What must survive save + reload: per line text, list level/style, code."""
    d = QTextDocument(); d.setHtml(doc_html)
    out, b = [], d.begin()
    while b.isValid():
        l = b.textList()
        out.append((b.text(), (l.format().indent(), int(l.format().style().value)) if l else None,
                    b.blockFormat().background().style() != Qt.BrushStyle.NoBrush,
                    b.blockFormat().indent()))
        b = b.next()
    return out


def invariants(te):
    """[(name, detail)] of broken invariants."""
    bad = []
    doc = te.document()
    b = doc.begin()
    prev_level = None
    while b.isValid():
        t = b.text()
        chk = te._is_check_line(t)
        lst = b.textList()
        code = te._is_code_block(b)
        if lst is not None and chk:
            bad.append(("hybrid bullet+checklist (K-46)", t))
        if code and (lst is not None or chk):
            bad.append(("list row in code (K-33)", t))
        if CHECK_EMPTY in t[1:] or CHECK_DONE in t[1:]:
            bad.append(("box mid-line", t))
        if chk:
            c = QTextCursor(b); c.movePosition(QTextCursor.MoveOperation.NextCharacter,
                                               QTextCursor.MoveMode.KeepAnchor)
            if c.charFormat().anchorHref() != CHECK_HREF:
                bad.append(("fake box (no anchor, K-57)", t))
            bn = b.blockNumber()
            if (te._check_indent(bn) or 0) > 0 and te._parent_of(bn) is None:
                bad.append(("orphan checklist indent", t))
            kids = te._descendants(bn)
            if kids and te._is_done(bn) != all(te._is_done(k) for k in kids):
                bad.append(("parent state ≠ children", t))
            if t[:1] == CHECK_DONE and te._lacks_done_look(b, b.position() + te._box_len(t)) \
                    and t[te._box_len(t):].strip():
                bad.append(("☑ row without done look", t))
        if lst is not None:
            lvl = lst.format().indent()
            # (a level skip left by deleting a middle level is allowed — K-63,
            #  checklist and Word do the same)
            prev_level = lvl
        else:
            prev_level = None
        b = b.next()
    return bad


import re as _re
def norm(html):
    out = []
    for ln in html.splitlines():
        # A list item's BLOCK char format (its marker's look) — Qt doesn't
        # undo it on list items either (measured, qt_blockfmt_undo2.py).
        ln = _re.sub(r'<li style="[^"]*" style=', '<li style=', ln)
        if "-qt-paragraph-type:empty" in ln:
            ln = _re.sub(r" font-(size|family|weight|style):[^;]*;", "", ln)
            ln = _re.sub(r" color:[^;]*;", "", ln)
        out.append(ln)
    return "\n".join(out)


def run(seed, steps):
    rnd = random.Random(seed)
    QApplication.clipboard().clear()     # every seed reproducible on its own
    n, te = fresh()
    n.resize(320, 420); settle()
    log = []
    seen, fails = set(), []
    for step in range(steps):
        acts = actions(n, te, rnd)
        name, _, edits, fn = rnd.choices(acts, weights=[a[1] for a in acts])[0]
        before_html = norm(te.toHtml())
        before_rows = rows(te)
        before_blank = te.document().isEmpty()
        s0 = te.document().availableUndoSteps()
        log.append(name)
        rp = os.environ.get("FUZZ_REPLAY")
        if rp and int(rp.split(":")[1]) - 7 <= step <= int(rp.split(":")[1]):
            cur = te.textCursor()
            print(f"  step {step} BEFORE {name:12} sel=({cur.selectionStart()},{cur.selectionEnd()}) rows={rows(te)}")
        try:
            fn()
        except Exception:
            fails.append(("exception", traceback.format_exc().splitlines()[-1], step, list(log), {"rows": rows(te)}))
            break
        after_html = norm(te.toHtml())
        after_rows = rows(te)
        merged = te.document().availableUndoSteps() == s0   # Qt joined it to the last step
        for inv in invariants(te):
            if inv[0] not in seen:
                seen.add(inv[0])
                extra = ""
                if name in ("Ctrl+V", "Ctrl+Shift+V"):
                    md = QApplication.clipboard().mimeData()
                    extra = {"clip_text": md.text()[:120], "clip_rows": structure(md.html())[:8] if md.hasHtml() else None}
                fails.append((inv[0], inv[1], step, list(log), {"rows": rows(te), "clip": extra}))
        if edits and after_html != before_html and not before_blank and not merged:
            # (from an empty note Ctrl+Z ends in its reset, K-11 — no redo to check)
            te.document().undo(); settle()
            if norm(te.toHtml()) != before_html:
                if os.environ.get("FUZZ_DUMP"):
                    import difflib
                    print("".join(list(difflib.unified_diff(
                        before_html.splitlines(True), te.toHtml().splitlines(True),
                        "before", "after-one-Ctrl+Z", n=0))[:40]))
                    # a second Ctrl+Z: does it get back?
                    te.document().undo(); settle()
                    print("after a SECOND Ctrl+Z == before:", te.toHtml() == before_html)
                kind = ("one Ctrl+Z ≠ before (note EMPTIED by the action)"
                        if te.document().isEmpty() and after_rows == [("", "", "", 0)]
                        else "one Ctrl+Z ≠ before")
                if kind not in seen:
                    seen.add(kind)
                    fails.append((kind, name, step, list(log),
                                  {"before": before_rows, "after": after_rows, "undone": rows(te)}))
                te.document().redo(); settle()
                continue
            te.document().redo(); settle()
            if norm(te.toHtml()) != after_html and "Ctrl+Y ≠ after" not in seen:
                seen.add("Ctrl+Y ≠ after")
                fails.append(("Ctrl+Y ≠ after", name, step, list(log), {"rows": rows(te)}))
        if step % 10 == 9:
            s1 = structure(te.toHtml())
            d = QTextDocument(); d.setHtml(te.toHtml())
            if structure(d.toHtml()) != s1 and "save+reload" not in seen:
                seen.add("save+reload")
                fails.append(("save+reload changes structure", "", step, list(log), {"rows": rows(te)}))
    return fails


if __name__ == "__main__":
    seeds = range(int(os.environ.get("FUZZ_FROM", 0)), int(os.environ.get("FUZZ_TO", 12)))
    steps = int(os.environ.get("FUZZ_STEPS", 150))
    found = {}
    for sd in seeds:
        for kind, detail, step, log, rw in run(sd, steps):
            found.setdefault(kind, []).append((sd, step, detail, log[-8:], rw))
            print(f"seed {sd}: {kind} at step {step}: {detail!r}")
    print("\n=== DETAILS ===")
    for kind, lst in found.items():
        for sd, step, detail, last, rw in lst:
            print(f"[{kind}] seed {sd} step {step} {detail!r}")
            print("     last:", last)
            if isinstance(rw, dict):
                for k, v in rw.items():
                    print(f"     {k:7}", str(v)[:700])
            else:
                print("     rows:", rw)
    print("\n=== SUMMARY ===")
    for kind, lst in found.items():
        print(f"{kind}: {len(lst)} seeds — first: seed {lst[0][0]} step {lst[0][1]}")
        print("   last actions:", lst[0][3])
        print("   rows:", lst[0][4] if isinstance(lst[0][4], dict) else lst[0][4][:8])
    bad = {sd for v in found.values() for sd, *_ in v}
    print("clean seeds:", len(seeds) - len(bad), "/", len(seeds))
    print("FAILS:", sorted(found) if found else "none")
    sys.exit(1 if found else 0)
