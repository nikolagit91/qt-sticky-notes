"""Guard (K-136): the export helpers that REWRITE char formats must not walk the
block's fragments while writing.

Before (review 2026-12, pass 3 comb 1): `_flatten_alpha` (ODT) and
`_restore_code_fills` (PDF) merged a new char format into each fragment WHILE
iterating `block.begin()`. When the new format made a fragment equal to its
neighbour, Qt united the two fragments and freed one — the iterator then stood
on a freed node: a segfault (139) or an endless loop (137). Reachable input:
web text pasted with `#333333` next to `rgba(0,0,0,.8)` (the same colour on
white once blended). The other helpers already "collect first, then write".

Each case runs in a child process with a time limit, so a crash or a hang is
reported as a FAIL instead of killing the whole test.
"""
import sys, os, json, subprocess

CASES = {
    # fragments that blend to the SAME opaque colour as a neighbour → unite
    "flatten_pair333": [("Hello ", None, None), ("dark", None, "#ff333333"), ("grey", None, "#cc000000"),
                        ("bold", None, "#7f000000"), ("it", None, "#7fff0000"), (" end", None, None)],
    "flatten_next":    [("t1", None, "#80000000"), ("p", None, "#ff7f7f7f"), ("t2", None, "#80000000"),
                        ("t3", None, "#40000000")],
    "flatten_unite":   [("p", None, "#ff7f7f7f"), ("t1", None, "#80000000"), ("t2", None, "#40000000"),
                        ("t3", None, "#80ff0000"), ("t4", None, "#20000000")],
    # fragments differing ONLY by background → all become the chip colour → unite
    "restore_fills":   [("aa", "#ff0000", None), ("bb", "#0000ff", None), ("cc", "#00ff00", None),
                        ("dd", "#123456", None), ("ee", None, None), ("ff", "#ff00ff", None),
                        ("gg", "#00ffff", None)],
}


def child(name):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QGuiApplication, QTextDocument, QTextCursor, QTextCharFormat, QColor
    app = QGuiApplication(sys.argv[:1])
    from sticky_notes import export
    from sticky_notes.theme import note_ink
    d = QTextDocument(); c = QTextCursor(d)
    for text, bg, fg in CASES[name]:
        f = QTextCharFormat()
        if bg: f.setBackground(QColor(bg))
        if fg: f.setForeground(QColor(fg))
        c.insertText(text, f)
    ink = note_ink(QColor("#fff9b1"))
    if name.startswith("flatten"):
        export._flatten_alpha(d)
    else:
        export._restore_code_fills(d, ink, block_fill=False)
    argb = lambda br: br.color().name(QColor.NameFormat.HexArgb) if br.style() != Qt.BrushStyle.NoBrush else None
    out, it = [], d.firstBlock().begin()
    while not it.atEnd():
        fr = it.fragment(); cf = fr.charFormat()
        out.append([fr.text(), argb(cf.background()), argb(cf.foreground())])
        it += 1
    print("RESULT " + json.dumps({"frags": out, "text": d.toPlainText(),
                                  "chip": ink.inline_bg.name(QColor.NameFormat.HexArgb)}), flush=True)
    os._exit(0)


if len(sys.argv) > 2 and sys.argv[1] == "--child":
    child(sys.argv[2])

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def run(name):
    try:
        p = subprocess.run([sys.executable, "-u", os.path.abspath(__file__), "--child", name],
                           capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return "hang", None
    line = next((l for l in p.stdout.splitlines() if l.startswith("RESULT ")), None)
    return p.returncode, (json.loads(line[7:]) if line else None)

def blend(argb, under=(255, 255, 255)):
    a = int(argb[1:3], 16) / 255
    rgb = [int(argb[i:i + 2], 16) for i in (3, 5, 7)]
    return "#ff" + "".join(f"{round(c * a + u * (1 - a)):02x}" for c, u in zip(rgb, under))

for name, spec in CASES.items():
    print(f"[{name}]")
    rc, res = run(name)
    check(f"{name}: helper finishes (rc={rc})", rc == 0 and res is not None)
    if res is None:
        continue
    check(f"{name}: text unchanged", res["text"] == "".join(t for t, _, _ in spec))
    # per-character expectation, independent of how Qt groups fragments
    got = []
    for text, bg, fg in res["frags"]:
        got += [(bg, fg)] * len(text)
    want = []
    for text, bg, fg in spec:
        if name.startswith("flatten"):
            w = (None, None if fg is None else (fg if fg.startswith("#ff") else blend(fg)))
        else:
            w = (None if bg is None else res["chip"], None)
        want += [w] * len(text)
    check(f"{name}: every character has the expected colours", got == want)

print("\nALL PASS" if not fails else f"\n{len(fails)} FAIL: {fails}")
sys.exit(1 if fails else 0)
