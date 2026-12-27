"""Plain, serializable model of a sticky note's persisted state (review #3 A5).

`NoteData` mirrors exactly what `StickyNote.get_data()` produces and what the
loader consumes — it is the single serialization boundary. Step 1 only routes
`get_data()` through it (output side); state still lives on the widget. Pure
data, no Qt, no other project imports → leaf module, no cycles.

Field order below matches get_data()'s dict so `to_dict()` is byte-identical
to the previous hand-built dict (on-disk shape unchanged).
"""
import math
import uuid
from dataclasses import dataclass, asdict, fields
from typing import Optional, List


@dataclass
class NoteData:
    # Defaults mirror the loader's legacy fallbacks for ABSENT keys (so
    # from_dict reproduces __init__'s behaviour exactly). get_data() always
    # supplies every field explicitly, so these defaults never affect the
    # serialized output — only parsing of older/partial records.
    id: Optional[str] = None
    content: str = ""
    content_type: str = ""          # "" = infer from content (legacy notes)
    preview: str = ""
    title: str = ""
    display_title: str = ""
    color: str = "#fff59d"
    color_dark: str = ""            # dark-mode fill; "" = unset (uses the dark default)
    locked: bool = False
    pinned: bool = False
    pin_time: float = 0.0
    favorite: bool = False
    fav_time: float = 0.0
    hidden: bool = False            # user hid the note (eye / X); stays hidden across restarts
    reminder: Optional[float] = None
    font_size: int = 13
    font_family: str = ""           # "" = keep the app's current family
    geometry: Optional[List[int]] = None

    def to_dict(self) -> dict:
        """Serialize to the exact dict shape persisted in notes.json."""
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "NoteData":
        """Build from a persisted dict. Unknown keys are ignored and missing
        keys fall back to defaults, so a partial or slightly-off record never
        raises here."""
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in known})


def _number(value):
    """`value` as a finite number (a number written as text too), or None."""
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def usable_id(value, taken=()) -> bool:
    """Whether a record's id can stay: text or a number, and not in `taken` (the
    ids before it)."""
    return isinstance(value, (str, int)) and value not in taken


def repaired(d: dict, taken=()) -> dict:
    """An Archive / Trash record with every field of a usable kind — `d` itself
    when nothing is wrong. Such a record has no window, so nothing had checked
    it: one field of a wrong kind (a hand edit, another tool) and the Manager
    didn't open, without a word (review 2026-12 K-192). Text of a wrong kind is
    kept as text; any other unusable value goes, its default takes over. An
    unusable id, or one in `taken` (the ids before it: restoring one note
    removed both), gets a new one. Fields unknown here are left alone."""
    fix = {}
    for key in ("content", "title", "display_title", "preview"):
        v = d.get(key, "")
        if not isinstance(v, str):
            fix[key] = "" if v is None else str(v)
    for key in ("content_type", "color", "color_dark", "font_family"):
        v = d.get(key, "")
        if not isinstance(v, str) or (key == "font_family" and v and not v.strip()):
            fix[key] = getattr(NoteData, key)
    for key in ("locked", "pinned", "hidden", "favorite"):
        if not isinstance(d.get(key, False), int):      # a bool is one
            fix[key] = False
    if not isinstance(d.get("font_size", 0), int):
        size = _number(d["font_size"])
        fix["font_size"] = NoteData.font_size if size is None else int(size)
    if d.get("geometry") is not None:
        geo = d["geometry"]
        nums = [_number(v) for v in geo] if isinstance(geo, list) and len(geo) == 4 else [None]
        # Past Qt's int the window can't be placed: Restore did nothing, without
        # a word, and Restore All stopped there (review 2026-12 K-196).
        if None in nums or any(abs(v) >= 2**31 for v in nums):
            fix["geometry"] = None
        elif not all(isinstance(v, int) for v in geo):
            fix["geometry"] = [int(v) for v in nums]
    if d.get("reminder") is not None:
        when = _number(d["reminder"])
        if when is None or not 0 <= when < 253402300800:        # the year 10000
            fix["reminder"] = None
    if not usable_id(d.get("id"), taken):
        fix["id"] = str(uuid.uuid4())
    if not fix:
        return d
    print(f"[load] repaired a record: {', '.join(fix)}")
    return {**d, **fix}
