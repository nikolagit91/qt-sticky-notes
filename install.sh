#!/usr/bin/env bash
#
# Sticky Notes — automated installer for Ubuntu (24.04+, GNOME).
#
# Installs the required system packages, copies the app to a stable location,
# and launches it once so it registers its app-menu launcher, autostart entry
# and the three global shortcuts. Re-runnable: updates the copied code, and a
# running app is asked to save and quit so the new version takes over.
#
# Usage:   ./install.sh        (NOT with sudo — it asks for the password itself)
# Install dir can be overridden:   INSTALL_DIR=~/Applications/sticky-notes ./install.sh
#
set -euo pipefail

APP_NAME="Sticky Notes"
INSTALL_DIR="${INSTALL_DIR:-$HOME/.local/share/sticky-notes-app}"

# The sticky_notes package must sit next to this script (repo root, or the
# extracted distributable). Resolve relative to the script, not the CWD.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$SCRIPT_DIR/sticky_notes"

info() { printf '\033[36m▸ %s\033[0m\n' "$*"; }
ok()   { printf '\033[32m✓ %s\033[0m\n' "$*"; }
err()  { printf '\033[31m✗ %s\033[0m\n' "$*" >&2; }

# ── Preconditions ─────────────────────────────────────────────────────────────
# Never as root: under `sudo ./install.sh` HOME is /root, so the code, data,
# launcher and autostart all land in root's home and the app runs as root —
# nothing reaches the user. The script calls sudo itself for apt.
if [ "$(id -u)" -eq 0 ]; then
    err "Don't run install.sh as root (with sudo)."
    err "Run it without sudo:  ./install.sh"
    err "The script asks for your password itself when it installs packages."
    exit 1
fi
[ -f "$SRC/__main__.py" ] || {
    err "Can't find the 'sticky_notes' folder next to this script:"
    err "  $SRC"
    err "Run install.sh from the folder that contains 'sticky_notes'."
    exit 1
}
command -v apt-get >/dev/null 2>&1 || {
    err "This is not a Debian/Ubuntu system (no apt). See docs/INSTALL.md for the manual route."
    exit 1
}
# What gets replaced is "$INSTALL_DIR/sticky_notes", and it must be the app. With
# INSTALL_DIR=~/.local/share it is the DATA folder of the same name: replacing it
# deleted every note and every backup.
INSTALL_DIR="$(realpath -m -- "$INSTALL_DIR")"
DEST="$INSTALL_DIR/sticky_notes"
if [ "$(realpath -m -- "$DEST")" = "$(realpath -m -- "$HOME/.local/share/sticky_notes")" ]; then
    err "INSTALL_DIR can't be $INSTALL_DIR"
    err "Your notes live there (the sticky_notes folder); installing would delete them."
    err "Choose another folder, or just run:  ./install.sh"
    exit 1
fi
if [ -e "$DEST" ] && [ ! -f "$DEST/__main__.py" ] && [ -n "$(ls -A -- "$DEST")" ]; then
    err "$DEST exists and is not this app — leaving it alone."
    err "Choose another folder (INSTALL_DIR=…) or move that one away."
    exit 1
fi

# ── 1) System packages ────────────────────────────────────────────────────────
info "Installing system packages (will ask for your sudo password)…"
sudo -v      # the password first: a wrong one stops here, not as a "broken source" below
# Fails when ANY source on the computer is broken, also one we don't need; if a
# package really can't be had, the install below stops.
sudo apt-get update -qq || info "A package source on this computer doesn't work (see above) — going on without it."
sudo apt-get install -y \
    python3-pyqt6 python3-pyqt6.qtsvg python3-gi gir1.2-ayatanaappindicator3-0.1 \
    libcanberra-gtk3-module sound-theme-freedesktop fonts-noto-cjk
ok "Packages installed."

# ── 2) Verify the Python modules really import ────────────────────────────────
info "Checking Python modules…"
if ! python3 - <<'PY'
import importlib.util as u, sys
missing = [m for m in ("PyQt6.QtWidgets", "PyQt6.QtSvg", "PyQt6.QtDBus", "gi")
           if u.find_spec(m) is None]
if missing:
    print("Missing:", ", ".join(missing))
    sys.exit(1)
PY
then
    err "Some Python modules are missing (see above). Aborting."
    exit 1
fi
ok "Modules present."

# ── 3) Copy the app to a stable location ──────────────────────────────────────
# The first run bakes this parent path into ~/.local/share/sticky_notes/start.sh,
# so the code must live somewhere it won't be moved from afterwards.
info "Copying the app to $INSTALL_DIR …"
mkdir -p "$INSTALL_DIR"
# Copy next to the old one and swap at the end: the source may BE the old one
# (install.sh run from the installation folder — it used to delete itself).
NEW="$INSTALL_DIR/.sticky_notes.new"
rm -rf "${NEW:?}"
cp -a "$SRC" "$NEW" || { rm -rf "${NEW:?}"; err "Copying failed; the old version was not touched."; exit 1; }
find "$NEW" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true

# A running app would keep the old version on: the new process finds it on the
# bus, hands over and exits. TERM = save and quit, as at logout.
running_pid() {
    python3 - <<'PY' 2>/dev/null || true
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
print(bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                    "GetConnectionUnixProcessID", GLib.Variant("(s)", ("org.stickynotes.StickyNotes",)),
                    None, 0, 5000, None).unpack()[0])
PY
}
if [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
    PID="$(running_pid)"
    if [ -n "$PID" ]; then
        info "The app is running — saving notes and closing the old version…"
        kill -TERM "$PID" 2>/dev/null || true
        # Gone = its name is off the bus; that is what the new process looks at.
        # Usually a second; over 9 s was measured once.
        END=$((SECONDS + ${QUIT_WAIT:-30}))
        while [ "$(running_pid)" = "$PID" ] && [ "$SECONDS" -lt "$END" ]; do sleep 0.2; done
        if [ "$(running_pid)" = "$PID" ]; then
            rm -rf "${NEW:?}"
            err "The old version did not quit, so it was not replaced."
            err "Quit it (top-bar icon → Quit) and run ./install.sh again."
            exit 1
        fi
    fi
fi
rm -rf "${DEST:?}"
mv "$NEW" "$DEST"
ok "Code in place."

# ── 4) First run — registers launcher, autostart entry and global shortcuts ───
if [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
    info "Launching (registers launcher, autostart and shortcuts)…"
    ( cd "$INSTALL_DIR" && nohup python3 -m sticky_notes >/dev/null 2>&1 & )
    ok "Launched — the tray icon should appear in the top bar."
else
    info "No graphical session; run it manually once you log in"
    info "(if the app is already running, quit it first — the old version stays on until then):"
    info "  cd \"$INSTALL_DIR\" && python3 -m sticky_notes"
fi

cat <<EOF

────────────────────────────────────────────────
$APP_NAME installed.

  • Launch:      from the app menu (press Super → type "Sticky Notes"),
                 and it also starts itself on every login.
  • Shortcuts:   Super+Alt+N    → new note
                 Super+Shift+N  → new note from clipboard
                 Super+Shift+F  → search notes
  • Code:        $INSTALL_DIR/sticky_notes   (don't move it)
  • Data/backup: ~/.local/share/sticky_notes/

Uninstall and troubleshooting: docs/INSTALL.md
────────────────────────────────────────────────
EOF
