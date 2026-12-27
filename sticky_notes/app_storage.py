"""Storage layer extracted from app.py (review #3 A3).

Note/trash/archive persistence, daily backups, import/export, and corrupt-file
recovery. This is a mixin: StickyNotesApp inherits it, so every method still
operates on `self` (the app) exactly as before — pure relocation, no behaviour
change. Dependencies are neutral modules (config/i18n/note/PyQt6); no import
cycle (note.py does not import app).
"""
import os
import re
import json
import shutil
import stat
import time
import uuid
import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFileDialog, QMessageBox

from .config import DATA_DIR, DATA_FILE, TRASH_FILE, ARCHIVE_FILE, ACTIVE_LIMIT
from .i18n import tr, translate_yes_no
from .note import StickyNote
from .note_dialogs import export_path
from .note_model import repaired, usable_id

BACKUP_DIR = os.path.join(DATA_DIR, "backups")
MAX_BACKUP_GENERATIONS = 5
# …plus the newest generation of each of this many most recent days, so a
# frequent auto-backup interval can't push "yesterday" out (review K-122).
MAX_BACKUP_DAYS = 5
# One generation = these three files sharing one date-time tag, e.g.
# notes-2026-07-08_16-30-45.bak
_BACKUP_MEMBERS = (("notes", DATA_FILE), ("archived", ARCHIVE_FILE), ("closed", TRASH_FILE))
_PREFIX_FOR_PATH = {DATA_FILE: "notes", ARCHIVE_FILE: "archived", TRASH_FILE: "closed"}
_BACKUP_TS_FMT = "%Y-%m-%d_%H-%M-%S"
# Half of a surrogate pair ("half an emoji") — Python keeps it in a str, but
# UTF-8 cannot encode it.
_LONE_SURROGATE = re.compile("[\ud800-\udfff]")
# While saving keeps failing, a closed "Saving failed" warning comes back after
# this long — but only if something changed since it was closed (O-69).
SAVE_REMIND_SECONDS = 300
_clock = time.monotonic          # the tests fake it


class _WarningBox(QMessageBox):
    """Non-modal warning that Enter never closes (O-69). It pops up while the
    user types and takes the keyboard, so the next Enter "clicked" OK and it
    was gone unread. Making OK not the default is not enough: QDialogButtonBox
    makes it the default again on EVERY Show event — including the one the
    window manager sends when it maps the window (measured on xcb,
    p1/o69/probe_xcb_default.log), and again on a workspace switch."""

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
            return
        super().keyPressEvent(event)


def _put_in_place(tmp, path):
    """os.replace `tmp` onto the data file `path`, keeping the permissions that
    file has: one set to "only me" (600) was readable by everyone after the
    next save, because the .tmp has the default ones (review 2026-12 O-91)."""
    try:
        # Always read/write for the owner: a .tmp left behind by a crash has to
        # be writable again at the next save.
        os.chmod(tmp, stat.S_IMODE(os.stat(path).st_mode) | 0o600)
    except OSError:
        pass        # a new file, or a disk without permissions
    os.replace(tmp, path)


def _write_json(path, data):
    """Write `data` as JSON to `path`: every notes/trash/archive save and export.

    - Atomic: `.tmp` + os.replace, so a crash never leaves a cut-off file.
    - A lone surrogate (half an emoji — pasted broken HTML like `&#55357;`, an
      imported `\\ud83d`) becomes "\ufffd". It made json.dump fail halfway
      through, so NO note was saved any more, and a note moved to Trash was
      lost at quit (review 2026-12 K-124).
    - Written at the symlink's target: os.replace on the link itself swapped
      it for a plain file, and a synced copy silently stopped updating (O-47).
    """
    path = os.path.realpath(path)
    text = _LONE_SURROGATE.sub("\ufffd", json.dumps(data, indent=2, ensure_ascii=False))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    _put_in_place(tmp, path)


class StorageMixin:

    def save_notes(self):
        """Schedule a save — max one per second regardless of how many notes trigger it."""
        if self._global_save_timer.isActive():
            return
        self._global_save_timer.start()

    def _do_save(self, daily_backup=True):
        """Actually write notes to disk — called by global save timer.
        `daily_backup=False`: "Backup Now" adds its own generation right after,
        so the daily one must not add a second, identical one (K-120)."""
        try:
            data, failed = [], []
            for n in self.notes.values():
                try:
                    data.append(n.get_data())
                except Exception as e:
                    failed.append((n.note_id, e))
            if failed:
                # One unserializable note must not cost EVERY other note its
                # edits. This used to be a single list comprehension, so any
                # exception aborted the whole save and the user silently kept
                # working against a file that had stopped updating.
                # _load_notes already tolerates a bad record and skips it; the
                # save side now matches. The failed note keeps its last good
                # copy from disk (read only in this rare path, so the normal
                # save costs nothing extra) rather than being dropped.
                previous = {d.get("id"): d
                            for d in (self._try_read_list(DATA_FILE) or [])
                            if isinstance(d, dict) and usable_id(d.get("id"))}
                for nid, err in failed:
                    print(f"[save] skipping unserializable note {nid}: {err}")
                    if nid in previous:
                        data.append(previous[nid])
            # Records the loader could not turn into a note go back verbatim:
            # dropping them here deleted them from disk — and, via the daily
            # backup below, from the newest backup too (review K-99).
            data.extend(getattr(self, "_unloaded_notes", []))
            _write_json(DATA_FILE, data)
            self._write_ok(DATA_FILE)
            if daily_backup:
                self._maybe_backup()
        except Exception as e:
            print(f"[save] error: {e}")
            self._write_failed(DATA_FILE, e, data)

    def _write_export(self, note_dicts, default_name, parent):
        """Shared writer for every export action: pick a path, dump the given
        note dicts as JSON (re-importable via Import), report the outcome."""
        path, _ = QFileDialog.getSaveFileName(
            parent, tr("Export Notes"), os.path.join(os.path.expanduser("~"), default_name),
            tr("JSON Files (*.json)")
        )
        self._trim_memory()   # return file dialog memory to OS
        path = path and export_path(parent, path, "json")   # Import lists *.json only (O-93)
        if not path:
            return
        try:
            _write_json(path, note_dicts)
            QMessageBox.information(parent, tr("Export Complete"),
                tr("Notes exported: {}\nSaved to:\n{}").format(len(note_dicts), path))
        except Exception as e:
            QMessageBox.warning(parent, tr("Export Failed"), str(e))

    def _export_notes(self, parent):
        today = datetime.date.today().strftime("%Y-%m-%d")
        self._write_export([n.get_data() for n in self.notes.values()],
                           f"sticky_notes_export_{today}.json", parent)

    def export_archived_notes(self, parent):
        """Export every archived note. Archive is otherwise un-exportable (the
        Settings export only covers active notes)."""
        if not self.archived_notes:
            QMessageBox.information(parent, tr("Export"),
                                    tr("There are no archived notes to export."))
            return
        today = datetime.date.today().strftime("%Y-%m-%d")
        self._write_export(list(self.archived_notes),
                           f"sticky_notes_archive_{today}.json", parent)

    def export_single_note(self, note_data, parent):
        """Export a single note (Manager per-row right-click → Export)."""
        # A Manager row holds a snapshot from its last refresh, which typing
        # doesn't trigger — an active note exports its CURRENT content
        # (review K-126). Archived notes have no live widget; their record is it.
        live = self.notes.get(note_data.get("id"))
        if live is not None:
            note_data = live.get_data()
        nid = str(note_data.get("id", "note"))[:8]
        self._write_export([note_data], f"sticky_note_{nid}.json", parent)

    def _import_notes(self, parent):
        path, _ = QFileDialog.getOpenFileName(
            parent, tr("Import Notes"), os.path.expanduser("~"),
            tr("JSON Files (*.json)")
        )
        self._trim_memory()   # return file dialog memory to OS
        if not path:
            return

        # Load and validate
        try:
            # utf-8-sig: also accepts a file saved WITH a BOM (Windows
            # Notepad), which used to be refused (review O-49).
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
            if not isinstance(data, list):
                raise ValueError("Expected a JSON array of notes.")
            for item in data:
                if not isinstance(item, dict) or "content" not in item:
                    raise ValueError("One or more entries are missing required fields.")
        except Exception as e:
            QMessageBox.warning(parent, tr("Import Failed"),
                tr("Could not read export file:\n{}").format(e))
            return

        # Check capacity
        current  = len(self.notes)
        capacity = ACTIVE_LIMIT - current
        incoming = len(data)

        if capacity <= 0:
            QMessageBox.warning(parent, tr("Import Failed"),
                tr("You already have {} active notes — the maximum.\nMove some notes to Trash before importing.").format(ACTIVE_LIMIT))
            return

        if incoming > capacity:
            msg = QMessageBox(parent)
            msg.setWindowTitle(tr("Import — Limit Reached"))
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setText(
                tr("Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?").format(
                    current, incoming, capacity)
            )
            msg.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            msg.setDefaultButton(QMessageBox.StandardButton.No)
            translate_yes_no(msg)
            choice = msg.exec()
            msg.deleteLater()
            if choice != QMessageBox.StandardButton.Yes:
                return
            # Counted again: the tray and the global shortcut are not blocked by
            # the question, so notes made while it was open went past the limit
            # (review 2026-12 K-169).
            capacity = ACTIVE_LIMIT - len(self.notes)
            if capacity <= 0:
                QMessageBox.warning(parent, tr("Import Failed"),
                    tr("You already have {} active notes — the maximum.\nMove some notes to Trash before importing.").format(ACTIVE_LIMIT))
                return
            data = data[:capacity]

        # Import — assign fresh UUIDs, cascade positions, and rebuild each note
        # from its FULL data so title, formatting (content_type), pin, favorite,
        # reminder, font, and lock all survive the round-trip.
        screen  = self.primaryScreen().availableGeometry()
        offset  = 0
        imported = 0
        for item in data:
            try:
                item = dict(item)
                item["id"] = str(uuid.uuid4())   # fresh UUID — avoid collisions
                # Cascade + clamp to the current screen so nothing lands off-view
                # (export geometries may come from a different monitor layout).
                if isinstance(item.get("geometry"), list) and len(item["geometry"]) == 4:
                    x, y, w, h = item["geometry"]
                    x = min(x + offset, screen.right()  - w)
                    y = min(y + offset, screen.bottom() - h)
                    item["geometry"] = [max(x, screen.left()), max(y, screen.top()), w, h]
                offset += 24
                note = StickyNote(self, item.get("id"), item)
                self._drop_stale_reminder(note)   # same rule as Archive/Trash (K-94)
                self.notes[note.note_id] = note
                note._hidden = False    # imported notes are shown (ignore a saved hidden flag)
                note.show()
                imported += 1
            except Exception as e:
                print(f"[import] skipping note: {e}")

        self.save_notes()
        self._refresh_manager()
        done, skipped = tr("Notes imported: {}").format(imported), len(data) - imported
        if not skipped:
            QMessageBox.information(parent, tr("Import Complete"), done)
            return
        # Said out loud: only the terminal knew, and whoever deletes the file
        # after "Import Complete" loses the rest (review 2026-12 K-181).
        QMessageBox.warning(parent, tr("Import Complete") if imported else tr("Import Failed"),
            done + "\n" + tr("Could not be imported: {}").format(skipped))

    def _force_backup(self, automatic=False):
        """Create a NEW backup generation now — the "Backup Now" button, and
        (automatic=True) the auto-backup interval timer. Saves current state,
        then snapshots it as a fresh generation (old ones pruned, see
        _prune_backups). The automatic one is skipped when nothing changed
        since the newest generation (K-122); "Backup Now" is an explicit
        request, so it always adds one and reports every failure (K-123)."""
        try:
            self._do_save(daily_backup=False)
            self._save_trash_notes()
            self._save_archived_notes()
            if not automatic:
                self._failed_writes.discard(BACKUP_DIR)   # warn even if warned before
            self._new_backup_generation(skip_if_unchanged=automatic)
        except Exception as e:
            print(f"[backup] error: {e}")

    def _interval_backup(self):
        """Tick of the "Auto backup every …" timer."""
        self._force_backup(automatic=True)

    def _maybe_backup(self):
        """Daily auto-backup: once the newest generation is a day old, ADD a new
        one (the oldest drops off past MAX_BACKUP_GENERATIONS) — so the last
        days stay restorable. It used to OVERWRITE the newest generation
        instead: with the default settings there was only ever one, a "Backup
        Now" made before restoring was replaced a day later, and an accidental
        deletion noticed the next day could no longer be undone (review
        2026-12 K-119, user decision 2026-12-05). Skipped when nothing changed
        since that generation: identical copies only pushed real history out
        (K-122)."""
        now = datetime.datetime.now().timestamp()
        # A generation from the FUTURE (clock was set ahead) has a negative
        # age and stopped the daily backup until the clock caught up with it —
        # possibly a year with no backup and no word (O-43). Only past ones count.
        past = [g for g in self.list_backups() if g["mtime"] <= now]
        if past and now - past[0]["mtime"] < 86400:
            return
        self._new_backup_generation(skip_if_unchanged=True)

    # ── Backup generations (folder: BACKUP_DIR) ────────────────────────────────
    def list_backups(self):
        """Backup generations, newest first (by file mtime). Each: {tag, when
        (datetime), mtime, label, files: {prefix: path}}."""
        try:
            names = os.listdir(BACKUP_DIR)
        except OSError:
            return []
        gens: dict = {}
        for nm in names:
            if not nm.endswith(".bak"):
                continue
            for prefix, _src in _BACKUP_MEMBERS:
                pre = prefix + "-"
                if nm.startswith(pre):
                    tag = nm[len(pre):-len(".bak")]
                    gens.setdefault(tag, {})[prefix] = os.path.join(BACKUP_DIR, nm)
                    break
        out = []
        for tag, files in gens.items():
            try:
                mtime = max(os.path.getmtime(p) for p in files.values())
            except OSError:
                continue
            when = datetime.datetime.fromtimestamp(mtime)
            out.append({"tag": tag, "when": when, "mtime": mtime, "files": files,
                        "label": when.strftime("%Y-%m-%d  %H:%M:%S")})
        out.sort(key=lambda g: g["mtime"], reverse=True)
        return out

    @staticmethod
    def _write_backup_member(src, dst):
        """Put data file `src` into backup file `dst`. If `src` doesn't exist,
        write an empty list instead — so every generation always contains all
        three members (notes + archived + closed) and a restore is a complete
        point-in-time.

        Written via `.tmp` + os.replace like every other data file: a
        generation can be rewritten in place (two in the same second; until
        K-119 the daily backup overwrote the newest one), and a crash mid-copy
        used to leave exactly the most useful backup damaged (review K-98)."""
        tmp = dst + ".tmp"
        try:
            if os.path.exists(src):
                shutil.copy2(src, tmp)
            else:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write("[]")
            os.replace(tmp, dst)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    def _new_backup_generation(self, tag=None, skip_if_unchanged=False):
        """Snapshot all three data files into BACKUP_DIR under a fresh date-time
        tag (empty list for any that doesn't exist yet), then prune old
        generations. `tag` is injectable for tests. `skip_if_unchanged`: add
        nothing when the data equals the newest generation (K-122).

        A failure used to be only a line on stderr — a failed "Backup Now"
        looked like a success right before a restore overwrote the notes —
        and left half a generation that was offered for restore (K-123).
        Now the partial generation is removed and the user is warned."""
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            if skip_if_unchanged and self._same_as_newest_backup():
                return None
            if tag is None:
                tag = datetime.datetime.now().strftime(_BACKUP_TS_FMT)
            created = []
            try:
                for prefix, src in _BACKUP_MEMBERS:
                    dst = os.path.join(BACKUP_DIR, f"{prefix}-{tag}.bak")
                    if not os.path.exists(dst):
                        created.append(dst)
                    self._write_backup_member(src, dst)
            except Exception:
                # Remove only what THIS call created: an existing generation
                # with the same tag (two in one second) stays intact (K-98).
                for dst in created:
                    try:
                        os.remove(dst)
                    except OSError:
                        pass
                raise
            self._prune_backups()
            self._write_ok(BACKUP_DIR)
        except Exception as e:
            print(f"[backup] new generation error: {e}")
            self._backup_failed(e)
            return None
        # Outside the try: refreshing a label is not part of the backup, so it
        # can never turn a written generation into a reported failure.
        self._backup_status_changed()
        return tag

    def _backup_status_changed(self):
        """A generation was added: an open Settings window re-reads its "Last
        backup: …" line, an open Backups window its list (O-87). It was computed once when Settings was built, so an
        automatic backup (interval or daily) made while it was open left "No
        backup yet" or an old time showing (review O-79)."""
        for w in list(getattr(self, "_open_windows", [])):
            hook = getattr(w, "_refresh_backup_status", None)
            if hook is not None:
                self._run_if_alive(w, hook)

    def _same_as_newest_backup(self):
        """True if every data file is byte-identical to its member in the
        newest generation (a missing data file counts as "[]", as written)."""
        gens = self.list_backups()
        if not gens:
            return False
        for prefix, src in _BACKUP_MEMBERS:
            member = gens[0]["files"].get(prefix)
            if member is None:
                return False
            try:
                live = b"[]"
                if os.path.exists(src):
                    with open(src, "rb") as f:
                        live = f.read()
                with open(member, "rb") as f:
                    if f.read() != live:
                        return False
            except OSError:
                return False
        return True

    def _prune_backups(self):
        """Keep the MAX_BACKUP_GENERATIONS newest generations AND the newest
        generation of each of the MAX_BACKUP_DAYS most recent days. With one
        shared ring of 5, an auto-backup interval of 15 min pushed every
        earlier day out within 75 min (review K-122)."""
        gens = self.list_backups()
        keep = {g["tag"] for g in gens[:MAX_BACKUP_GENERATIONS]}
        days = set()
        for g in gens:                       # newest first
            day = g["when"].date()
            if day not in days and len(days) < MAX_BACKUP_DAYS:
                days.add(day)
                keep.add(g["tag"])
        for old in gens:
            if old["tag"] in keep:
                continue
            for p in old["files"].values():
                try:
                    os.remove(p)
                except OSError:
                    pass

    def _migrate_old_bak(self):
        """One-time: fold the legacy ``<file>.bak`` copies (older versions kept
        them next to the data files) into BACKUP_DIR as one generation, then
        delete them — so there's a single backup location. No-op once done."""
        legacy = [(prefix, src + ".bak") for prefix, src in _BACKUP_MEMBERS]
        present = [(pre, b) for pre, b in legacy if os.path.exists(b)]
        if not present:
            return
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            mt = max(os.path.getmtime(b) for _, b in present)
            tag = datetime.datetime.fromtimestamp(mt).strftime(_BACKUP_TS_FMT)
            for prefix, bak in legacy:
                dst = os.path.join(BACKUP_DIR, f"{prefix}-{tag}.bak")
                # fold the legacy .bak in (empty list if that member never had one)
                self._write_backup_member(bak, dst)
                if os.path.exists(bak):
                    os.remove(bak)
            self._prune_backups()
        except Exception as e:
            print(f"[backup] migrate error: {e}")

    def restore_backup(self, tag) -> bool:
        """Replace the live data (notes + archive + trash) with backup
        generation `tag`, then reload. Overwrites the current notes and is NOT
        auto-undone — the user keeps the current state by pressing "Backup Now"
        first. Returns True on success."""
        chosen = next((g for g in self.list_backups() if g["tag"] == tag), None)
        if chosen is None:
            return False
        payload = {}
        try:
            for prefix, _dst in _BACKUP_MEMBERS:
                src = chosen["files"].get(prefix)
                if src is not None:
                    with open(src, "rb") as f:
                        payload[prefix] = f.read()
        except Exception as e:
            print(f"[backup] restore read error: {e}")
            return False
        # Check every member BEFORE touching the live files. Writing a damaged
        # one let the load cascade silently pick a DIFFERENT generation while
        # the user was told the chosen one was restored (review K-98).
        for prefix, raw in payload.items():
            try:
                ok = isinstance(json.loads(raw.decode("utf-8-sig")), list)
            except Exception:
                ok = False
            if not ok:
                print(f"[backup] restore refused: {prefix} member of {tag} is unreadable")
                return False
        try:
            for prefix, dst in _BACKUP_MEMBERS:
                if prefix not in payload:
                    continue
                # At the symlink's target, like _write_json — os.replace on
                # the link itself turned it into a plain file (review K-125).
                dst = os.path.realpath(dst)
                tmp = dst + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(payload[prefix])
                _put_in_place(tmp, dst)
        except Exception as e:
            print(f"[backup] restore write error: {e}")
            return False
        self._reload_all_from_disk()
        # A backup can hold a reminder that has fired since it was taken; drop
        # past ones like Archive/Trash do, so it doesn't fire again (K-94,
        # user 2026-12-01). Startup loading is untouched: reminders missed
        # while the app was closed still fire once, by design.
        for n in list(self.notes.values()):
            self._drop_stale_reminder(n)
        # Loading may have queued a message (a note it could not open, K-99);
        # outside startup nothing else would ever show it.
        if self._storage_alerts:
            self._report_storage_alerts()
        return True

    def _reload_all_from_disk(self):
        """Tear down live note widgets and reload notes/trash/archive from disk."""
        for n in list(self.notes.values()):
            try:
                # Same teardown as Trash/Archive: timers stopped and the note's
                # dialogs closed, not just hidden (review 2026-12 O-62).
                self._close_note_widget(n)
            except RuntimeError:
                pass
        self.notes.clear()
        self.trash_notes = []
        self.archived_notes = []
        self._load_trash_notes()
        self._load_archived_notes()
        self._load_notes()
        self._refresh_manager()

    def _try_read_list(self, path):
        """Return the JSON list at `path`, or None if missing/unreadable/not a list.
        utf-8-sig: a hand-edited file saved with a BOM was treated as corrupt —
        set aside and replaced from a backup (review O-49)."""
        try:
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
            return data if isinstance(data, list) else None
        except Exception:
            return None

    def _read_json_list(self, path, label):
        """Load a JSON list from `path` with corruption recovery.

        Returns (data, ok). If `path` is unreadable it is moved aside as
        ``<path>.corrupt-<timestamp>``, then the backup generations are tried
        newest→oldest until one parses (cascade); if none do, starts empty. A
        user-facing alert is queued and ok is False on any recovery. Missing
        file → ([], True)."""
        if not os.path.exists(path):
            return [], True
        data = self._try_read_list(path)
        if data is not None:
            return data, True
        # Corrupt: preserve the damaged file so nothing overwrites recoverable data.
        print(f"[load {label}] unreadable — attempting backup recovery")
        name = os.path.basename(path)
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        # Set aside the real file, not a symlink to it: the link stays and the
        # next save (_write_json) writes through it again (review K-125).
        real = os.path.realpath(path)
        preserved = f"{real}.corrupt-{ts}"
        try:
            os.replace(real, preserved)
            kept = os.path.basename(preserved)
        except Exception as e2:
            print(f"[load {label}] could not set aside corrupt file: {e2}")
            kept = None
        # Cascade through backup generations, newest first, until one is valid.
        prefix = _PREFIX_FOR_PATH.get(path)
        for gen in self.list_backups():
            src = gen["files"].get(prefix)
            if not src:
                continue
            recovered = self._try_read_list(src)
            if recovered is not None:
                self._storage_alerts.append(tr(
                    '"{name}" could not be read and was restored from the backup of {when}.'
                ).format(name=name, when=gen["label"]) + (
                    "\n" + tr('The damaged file was kept as "{kept}".').format(kept=kept)
                    if kept else ""))
                return recovered, False
        # No usable backup anywhere.
        self._storage_alerts.append(tr(
            '"{name}" could not be read and no valid backup was found.'
        ).format(name=name) + (
            "\n" + tr('The damaged file was kept as "{kept}" so no data was overwritten.').format(kept=kept)
            if kept else ""))
        return [], False

    def _load_notes(self):
        data, ok = self._read_json_list(DATA_FILE, "notes")
        self._notes_load_failed = not ok
        # A record that can't become a note is skipped, but kept as-is so
        # _do_save writes it back instead of silently deleting it (K-99).
        self._unloaded_notes = []
        taken = set()
        for nd in data:
            if not isinstance(nd, dict):
                print("[load] skipping malformed note entry (not an object)")
                continue
            # An unusable id, or one a note before it has, gives way to a new one, as
            # in the Archive and Trash. With one id twice only the later note was
            # saved; the first left the file without a word (review 2026-12 O-97).
            nid = nd.get("id") if usable_id(nd.get("id"), taken) else None
            taken.add(nid)
            try:
                note = StickyNote(self, nid, nd)
                # Saved on a monitor that isn't connected now (e.g. a laptop
                # started without its external screen) → clamp onto the primary
                # one; a note that is even partly visible is left alone.
                self._ensure_on_screen(note)
                self.notes[note.note_id] = note
                if not note._hidden:      # honour a note the user hid before quitting
                    note.show()
            except Exception as e:
                print(f"[load] skipping unreadable note: {e}")
                self._unloaded_notes.append(nd)
        self._drop_moved_duplicates()
        if self._unloaded_notes:
            self._storage_alerts.append(tr(
                'Notes in "{name}" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.'
            ).format(count=len(self._unloaded_notes), name=os.path.basename(DATA_FILE)))

    def _drop_moved_duplicates(self):
        """A note moved between Active, Archive and Trash is written to both
        files at once, in an order where a crash between the two writes leaves
        it in BOTH (never in neither, review K-121). Resolve such a leftover
        here: active wins over Archive and Trash, Archive over Trash. Without
        this, restoring the leftover opened a second window of the same note
        and only one of the two was ever saved."""
        # An unloaded record is kept as it was, so its id can be anything: a list in
        # this set stopped the app from starting (review 2026-12 K-231).
        active = set(self.notes) | {d.get("id") for d in self._unloaded_notes
                                    if usable_id(d.get("id"))}
        archived = {d.get("id") for d in self.archived_notes}
        active.discard(None); archived.discard(None)
        self.archived_notes = [d for d in self.archived_notes if d.get("id") not in active]
        self.trash_notes = [d for d in self.trash_notes
                            if d.get("id") not in active and d.get("id") not in archived]

    @staticmethod
    def _usable_records(data):
        """The records of the Archive / Trash file, damaged ones repaired (K-192)."""
        out = []
        for d in data:
            if isinstance(d, dict):
                out.append(repaired(d, [r["id"] for r in out]))
        return out

    def _save_trash_notes(self):
        try:
            _write_json(TRASH_FILE, self.trash_notes)
            self._write_ok(TRASH_FILE)
        except Exception as e:
            print(f"[save trash] error: {e}")
            self._write_failed(TRASH_FILE, e, self.trash_notes)

    def _load_trash_notes(self):
        data, _ = self._read_json_list(TRASH_FILE, "trash")
        self.trash_notes = self._usable_records(data)

    def _save_archived_notes(self):
        try:
            _write_json(ARCHIVE_FILE, self.archived_notes)
            self._write_ok(ARCHIVE_FILE)
        except Exception as e:
            print(f"[save archive] error: {e}")
            self._write_failed(ARCHIVE_FILE, e, self.archived_notes)

    def _load_archived_notes(self):
        data, _ = self._read_json_list(ARCHIVE_FILE, "archive")
        self.archived_notes = self._usable_records(data)

    def _write_ok(self, path):
        self._failed_writes.discard(path)
        self._unsaved_sig.pop(path, None)
        self._warn_closed.pop(path, None)

    def _write_failed(self, path, err, data=None):
        """A data file could not be written (disk full, folder not writable…).
        This used to be only a line on stderr, and every change after it was
        lost at quit without a word (review 2026-12 K-118). Warn ONCE per file
        while it keeps failing — the save timer retries every second — and
        again only if it fails anew after a successful write. Non-modal, so the
        retries keep running; the previous file on disk stays intact (.tmp +
        os.replace).
        Once closed, the warning comes back (O-69) when SAVE_REMIND_SECONDS
        have passed AND what fails to be written is no longer what it was when
        the box was closed: new work is going nowhere. The 30 s autosave
        retries the same content, so an unchanged state never nags."""
        sig = hash(json.dumps(data, ensure_ascii=False, sort_keys=True, default=str))
        self._unsaved_sig[path] = sig
        closed = self._warn_closed.get(path)
        if closed is not None and _clock() - closed[0] >= SAVE_REMIND_SECONDS \
                and sig != closed[1]:
            self._failed_writes.discard(path)     # → _warn_once shows it again
        self._warn_once(path, tr("Saving failed"),
            tr('Your changes could not be saved to "{name}".').format(
                name=os.path.basename(path)),
            tr("Check that the disk is not full and that the folder can be written to. "
               "Sticky Notes keeps trying; until it succeeds, your latest changes exist "
               "only in the open notes, so do not quit the app.") + f"\n\n{err}")

    def _backup_failed(self, err):
        """A backup generation could not be written (K-123) — same once-only
        rule as _write_failed, keyed on the backup folder."""
        self._warn_once(BACKUP_DIR, tr("Backup failed"),
            tr('A backup could not be created in the "{name}" folder.').format(
                name=os.path.basename(BACKUP_DIR)),
            tr("Your notes themselves are saved, but this restore point is missing. "
               "Check that the disk is not full and that the folder can be written to.")
            + f"\n\n{err}")

    def _warn_once(self, key, title, text, info):
        """Non-modal warning shown once per `key` until _write_ok(key)."""
        if key in self._failed_writes:
            return
        self._failed_writes.add(key)
        msg = _WarningBox()
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.setInformativeText(info)
        msg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        msg.setModal(False)
        # Only a click on OK — or Esc — closes it (O-69): Enter is dropped by
        # _WarningBox; OK never takes focus, so Space can't press it either.
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        ok = msg.button(QMessageBox.StandardButton.Ok)
        ok.setAutoDefault(False)
        ok.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        msg.setEscapeButton(ok)
        # A parentless box with no Python reference is destroyed as soon as
        # this returns — keep it until the user closes it.
        self._save_warnings.append(msg)
        self._warn_closed.pop(key, None)
        msg.finished.connect(lambda *_: self._save_warning_closed(key, msg))
        msg.show()

    def _save_warning_closed(self, key, msg):
        if msg in self._save_warnings:
            self._save_warnings.remove(msg)
        if key in self._failed_writes:            # still failing: remember for O-69
            self._warn_closed[key] = (_clock(), self._unsaved_sig.get(key))

    def _report_storage_alerts(self):
        """Show a single warning summarising any corrupt-file recovery from
        startup, so silent data problems never pass unnoticed."""
        if not self._storage_alerts:
            return
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setWindowTitle(tr("Notes recovery"))
        msg.setText(tr("Some data files could not be read."))
        msg.setInformativeText("\n\n".join(self._storage_alerts))
        msg.exec()
        self._storage_alerts.clear()

