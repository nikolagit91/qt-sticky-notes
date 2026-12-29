"""Application configuration: data paths and version constants."""

import os

# ── Environment of the programs we start ──────────────────────────────────────
# __main__ changes these for OUR process only. Kept here as they were, because this
# module is loaded before it does (from the package's __init__).
_ENV_BEFORE_US = {k: os.environ.get(k)
                  for k in ("QT_QPA_PLATFORM", "QT_SCALE_FACTOR", "NO_AT_BRIDGE", "GTK_MODULES")}


def outside_env() -> dict:
    """The environment for a program we start: the current one without our own
    display settings. With UI Scale 150 % a Qt program opened from a link would be
    enlarged too (review O-136)."""
    env = dict(os.environ)
    for k, v in _ENV_BEFORE_US.items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    return env


# ── Data storage ──────────────────────────────────────────────────────────────
DATA_DIR      = os.path.expanduser("~/.local/share/sticky_notes")
DATA_FILE     = os.path.join(DATA_DIR, "notes.json")
TRASH_FILE    = os.path.join(DATA_DIR, "closed.json")
ARCHIVE_FILE  = os.path.join(DATA_DIR, "archived.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
os.makedirs(DATA_DIR, exist_ok=True)

# ── Capacity limits ───────────────────────────────────────────────────────────
# Active/Archive are HARD stops (refuse past the cap so nothing is silently
# lost). Trash is FIFO — the oldest trashed note is evicted past the cap, since
# it's already on its way out.
ACTIVE_LIMIT  = 50
ARCHIVE_LIMIT = 50
TRASH_LIMIT   = 50

APP_VERSION = "1.0"

# ── Text size range (pt) ──────────────────────────────────────────────────────
# One range for every way to set a size: the size popup, ▲▼ and the "More
# fonts…" dialog (which cut at 72 — review 2026-11 K-52).
FONT_SIZE_MIN = 8
FONT_SIZE_MAX = 96

# The longest side of a note READ FROM A FILE: a 5K monitor's width. Without a
# limit a damaged or foreign file could ask for 14,000 x 14,000 px — 836 MB of
# memory, at every start (review 2026-12 K-182).
MAX_NOTE_SIDE = 5120

# ── Donations ─────────────────────────────────────────────────────────────────
# Shown as the "Buy me a coffee" button in the About dialog.
DONATE_URL = "https://ko-fi.com/G2A425K6GE"

# ── Source repository ─────────────────────────────────────────────────────────
# Shown as the "View on GitHub" link in the About dialog.
GITHUB_URL = "https://github.com/nikolagit91/qt-sticky-notes"

# ── Single-instance / IPC (D-Bus session bus) ─────────────────────────────────
# The first instance owns this well-known name and exports a small object that
# later invocations (e.g. the global "new note" hotkey) call into. D-Bus names
# allow only [A-Za-z0-9_] separated by dots — no hyphens — so they intentionally
# differ from the "sticky-notes" applicationName / desktop id.
DBUS_SERVICE = "org.stickynotes.StickyNotes"
DBUS_PATH    = "/org/stickynotes/StickyNotes"
