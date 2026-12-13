"""make_snippet: exact cut points of the search excerpt (review 2026-12, pass 2,
gap T28). test_search_helpers only checks that the hit is inside and that the
ellipses exist — measured: a radius of 41, a cut that ends `len(query)` short,
an ellipsis before a hit at position 0 or after one at the very end, and a
no-match head 120 long all passed the whole suite.

Pure function: no app, no Qt.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sticky_notes.search import make_snippet

fails = []
def check(name, got, want):
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}   {name}{'' if ok else f'   got {got!r}  want {want!r}'}")
    if not ok: fails.append(name)

A, B = "a" * 100, "b" * 100
# a hit in the middle: 40 characters each side, ellipsis on both ends
check("middle hit: 40 before + hit + 40 after, … both ends",
      make_snippet(A + "XY" + B, "XY"), "…" + "a" * 40 + "XY" + "b" * 40 + "…")
check("radius parameter is honoured", make_snippet(A + "XY" + B, "XY", radius=5),
      "…aaaaaXYbbbbb…")
# hit at the very start: nothing cut on the left → no leading ellipsis
check("hit at position 0: no leading …", make_snippet("XY" + B, "XY"), "XY" + "b" * 40 + "…")
# hit 41 in: the cut starts at 1 — one character is dropped, so … is due
check("hit at position 41: cut starts at 1 → leading …",
      make_snippet("a" * 41 + "XY" + B, "XY"), "…" + "a" * 40 + "XY" + "b" * 40 + "…")
check("hit at position 40: cut starts at 0 → no leading …",
      make_snippet("a" * 40 + "XY" + B, "XY"), "a" * 40 + "XY" + "b" * 40 + "…")
# hit right at the end: nothing cut on the right → no trailing ellipsis
check("hit at the end: no trailing …", make_snippet(A + "XY", "XY"), "…" + "a" * 40 + "XY")
check("hit exactly 40 from the end: no trailing …",
      make_snippet(A + "XY" + "b" * 40, "XY"), "…" + "a" * 40 + "XY" + "b" * 40)
# no match / no query: the first 80 characters, … only if something was cut
check("no match, 100 chars: first 80 + …", make_snippet("c" * 100, "zz"), "c" * 80 + "…")
check("no match, exactly 80 chars: whole text, no …", make_snippet("c" * 80, "zz"), "c" * 80)
check("no query, 81 chars: first 80 + …", make_snippet("c" * 81, ""), "c" * 80 + "…")
check("short text, no match: unchanged", make_snippet("short text", "zz"), "short text")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
