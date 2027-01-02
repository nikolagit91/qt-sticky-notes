"""Lightweight in-app translation — no external deps, no .qm/.ts toolchain.

Strings are keyed by their English source text. ``tr("Save")`` returns the
translation for the active language, or the English source unchanged when the
language is English or a key is missing. That graceful fallback means a string
that hasn't been translated yet simply stays English instead of breaking.

The active language is set once at startup (from settings, before the UI is
built) so ``tr()`` returns a stable value for the whole run; a change in
Settings is persisted and takes effect on the next launch.
"""

# code -> human-readable name (order = order shown in the Settings dropdown)
LANGUAGES = [
    ("en", "English"),
    ("hr", "Hrvatski"),
    ("de", "Deutsch"),
    ("es", "Español"),
    ("fr", "Français"),
    ("ru", "Русский"),
    ("zh", "简体中文"),
    ("pt", "Português (Brasil)"),
    ("it", "Italiano"),
    ("pl", "Polski"),
    ("ja", "日本語"),
]

_current = "en"


def set_language(code: str) -> None:
    global _current
    _current = code if any(code == c for c, _ in LANGUAGES) else "en"


def get_language() -> str:
    return _current


def tr(text: str) -> str:
    """Translate an English source string into the active language."""
    if _current == "en":
        return text
    return _TRANSLATIONS.get(_current, {}).get(text, text)


# App language code -> the name of Qt's own translation file, where they differ.
_QT_NAMES = {"pt": "pt_BR", "zh": "zh_CN"}


def apply_to_qt(app) -> None:
    """Give Qt's own texts the app language — the standard right-click menu
    (Undo/Cut/Copy/Paste…), a message box's OK, the colour and font pickers.
    Qt ships those translations (qtbase_<lang>.qm), but only uses one that the
    app installs; none was, so they stayed English (review K-108). Call once,
    after set_language(), before any widget exists. A missing file keeps
    English.

    Also makes the app language Qt's default locale: the reminder calendar
    took month/day names and the first weekday from the SYSTEM locale, so a
    German UI on a Croatian system read "prosinac · pon" (review K-110)."""
    from PyQt6.QtCore import QTranslator, QLibraryInfo, QLocale   # lazy: keep this module Qt-free to import
    name = _QT_NAMES.get(_current, _current)
    QLocale.setDefault(QLocale(name))
    if _current == "en":
        return
    translator = QTranslator(app)   # parented, so it lives as long as the app
    if translator.load("qtbase_" + name,
                       QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)


def translate_yes_no(box) -> None:
    """Label a QMessageBox's standard Yes/No buttons in the app language. Their
    default labels come from Qt's own translations; where those aren't installed
    (see apply_to_qt), a Croatian question got English "Yes"/"No" (review O-19)."""
    from PyQt6.QtWidgets import QMessageBox   # lazy: keep this module Qt-free to import
    for which, text in ((QMessageBox.StandardButton.Yes, tr("Yes")),
                        (QMessageBox.StandardButton.No, tr("No"))):
        button = box.button(which)
        if button is not None:
            button.setText(text)


def date_time_formats() -> tuple:
    """The active UI language's short numeric (date, time) patterns — e.g. en
    ("M/d/yyyy", "h:mm AP"), de ("dd.MM.yyyy", "HH:mm"). One source for the
    reminder dialog's editable fields AND every place a reminder is shown, so
    the two can't disagree (review K-109: "Current: 12/3/26 8:09 PM" sat above
    a "02.12.2026" field). Year always four digits: in an editable field a
    two-digit year would leave Qt to guess the century."""
    from PyQt6.QtCore import QLocale   # lazy: keep this module Qt-free to import
    loc = QLocale(_QT_NAMES.get(_current, _current))
    date = loc.dateFormat(QLocale.FormatType.ShortFormat)
    if "yyyy" not in date:
        date = date.replace("yy", "yyyy")
    return date, loc.timeFormat(QLocale.FormatType.ShortFormat)


def format_datetime(timestamp: float) -> str:
    """A moment (epoch seconds) in the ACTIVE UI language's short numeric date
    and time (date_time_formats) — e.g. de "03.12.2026 14:10", en "12/3/2026
    2:10 PM". strftime("%a %b") took day/month names from the system's LC_TIME
    instead, so a German UI on a Croatian system read "čet pro 03" (review O-18)."""
    from PyQt6.QtCore import QLocale, QDateTime   # lazy: keep this module Qt-free to import
    date, time = date_time_formats()
    return QLocale(_QT_NAMES.get(_current, _current)).toString(
        QDateTime.fromSecsSinceEpoch(int(timestamp)), date + " " + time)


# ---------------------------------------------------------------------------
# Translations. Keyed by exact English source string (f-string templates keep
# their ``{}`` placeholders so call sites can still ``.format(...)``).
# Product name "Sticky Notes" is intentionally left untranslated (brand).
# ---------------------------------------------------------------------------
_TRANSLATIONS = {
    "de": {
        # ---- link to a missing file/folder ----
        "File not found": "Datei nicht gefunden",
        "This file or folder no longer exists:": "Diese Datei oder dieser Ordner existiert nicht mehr:",

        # ---- generic actions / buttons ----
        "OK": "OK",
        "Cancel": "Abbrechen",

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "Ja",
        "No": "Nein",
        "Save": "Speichern",
        "Close": "Schließen",
        "Apply": "Übernehmen",
        "Select": "Auswählen",
        "Set": "Festlegen",
        "Refresh": "Aktualisieren",
        "Copy": "Kopieren",

        # ---- tray menu ----
        "New Note": "Neue Notiz",
        "Show All": "Alle anzeigen",
        "Hide All": "Alle ausblenden",
        "Lock All": "Alle sperren",
        "Unlock All": "Alle entsperren",
        "Notes Manager": "Notizverwaltung",
        "Settings": "Einstellungen",
        "About": "Über",
        "Toggle theme": "Design wechseln",
        "Quit": "Beenden",

        # ---- note header / toolbar ----
        "Note Options": "Notizoptionen",
        "Toggle Toolbar": "Symbolleiste ein-/ausblenden",
        "Lock / Unlock": "Sperren / Entsperren",
        "Hide Note": "Notiz ausblenden",

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "Notiz anzeigen",
        "Pick a Colour": "Farbe wählen",
        "Export Notes": "Notizen exportieren",
        "Import Notes": "Notizen importieren",
        "JSON Files (*.json)": "JSON-Dateien (*.json)",
        "Always on Top": "Immer im Vordergrund",
        "Favorite": "Favorit",
        "Add to Favorites": "Zu Favoriten hinzufügen",
        "Remove from Favorites": "Aus Favoriten entfernen",
        "Bold (Ctrl+B)": "Fett (Strg+B)",
        "Italic (Ctrl+I)": "Kursiv (Strg+I)",
        "Underline (Ctrl+U)": "Unterstrichen (Strg+U)",
        "Strikethrough (Ctrl+S)": "Durchgestrichen (Strg+S)",
        "Bullet list": "Aufzählungsliste",
        "Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder":
            "Checkliste — Tab zum Einrücken, Kästchen ziehen oder Alt+↑/↓ zum Umsortieren",
        "Checklist progress (done / total)": "Checklisten-Fortschritt (erledigt / gesamt)",
        "Increase font size": "Schriftgröße erhöhen",
        "Decrease font size": "Schriftgröße verringern",
        "Text Colour": "Textfarbe",
        "Default colour": "Standardfarbe",
        "Font family": "Schriftart",
        "Click to set exact size": "Klicken für genaue Größe",
        "Click to open colour picker": "Klicken für Farbauswahl",
        "Write your note here…": "Schreib deine Notiz hier…",
        "More fonts…": "Weitere Schriftarten…",

        # ---- note context menu ----
        "Change Colour…": "Farbe ändern…",
        "Copy Note": "Notiz kopieren",
        "Rename…": "Umbenennen…",
        "Rename": "Umbenennen",          # Manager row menu (sits next to "Export")
        "Paste as plain text": "Als reinen Text einfügen",
        "Move to Trash": "In den Papierkorb verschieben",
        "Custom colour:": "Eigene Farbe:",

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "Gelb",
        "Pink": "Rosa",
        "Blue": "Blau",
        "Green": "Grün",
        "Orange": "Orange",
        "Purple": "Violett",
        "Peach": "Pfirsich",
        "Cyan": "Cyan",
        "Charcoal": "Anthrazit",
        "Graphite": "Graphit",
        "Slate": "Schiefer",
        "Teal": "Petrol",
        "Forest": "Waldgrün",
        "Wine": "Weinrot",
        "Plum": "Pflaume",
        "Umber": "Umbra",

        # ---- list styles (glyph kept) ----
        "●  Disc": "●  Kreis",
        "▪  Square": "▪  Quadrat",
        "1.  Decimal": "1.  Zahlen",
        "a.  Lower alpha": "a.  Kleinbuchstaben",
        "i.  Lower roman": "i.  Kleine römische Zahlen",
        "✕  Remove list": "✕  Liste entfernen",

        # ---- rename dialog ----
        "Rename note": "Notiz umbenennen",
        "Note name:": "Notizname:",
        "Leave empty to use the automatic name (first line of the note).":
            "Leer lassen für den automatischen Namen (erste Zeile der Notiz).",
        "Untitled": "Unbenannt",

        # ---- reminder dialog ----
        "Reminder": "Erinnerung",
        "Set reminder…": "Erinnerung festlegen…",
        "Reminder: ": "Erinnerung: ",
        "Reminder: {} — change…": "Erinnerung: {} — ändern…",
        "Current: ": "Aktuell: ",
        "Quick options:": "Schnelloptionen:",
        "Or a specific date and time:": "Oder ein bestimmtes Datum und Uhrzeit:",
        "Date": "Datum",
        "Time": "Uhrzeit",
        "In 10 min": "In 10 Min.",
        "In 30 min": "In 30 Min.",
        "In 1 hour": "In 1 Stunde",
        "In 3 hours": "In 3 Stunden",
        "In 8 hours": "In 8 Stunden",
        "In 24 hours": "In 24 Stunden",
        "Remove reminder": "Erinnerung entfernen",

        # ---- export ----
        "Export Note": "Notiz exportieren",
        "Export Failed": "Export fehlgeschlagen",
        "Plain text (.txt)": "Reiner Text (.txt)",
        "OpenDocument (.odt)": "OpenDocument (.odt)",
        "PDF (.pdf)": "PDF (.pdf)",
        "Text files (*.txt)": "Textdateien (*.txt)",
        "OpenDocument (*.odt)": "OpenDocument (*.odt)",
        "PDF (*.pdf)": "PDF (*.pdf)",
        "(empty note)": "(leere Notiz)",

        # ---- manager ----
        "Restore All": "Alle wiederherstellen",
        "Delete All": "Alle löschen",
        "Search notes…": "Notizen durchsuchen…",
        "Search notes": "Notizen durchsuchen",
        "Search Notes…": "Notizen durchsuchen…",
        "No matching notes": "Keine passenden Notizen",
        "Global shortcut for searching notes": "Globale Tastenkombination zum Durchsuchen von Notizen",
        "Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Drücke {} an beliebiger Stelle, um die Suche zu öffnen. Änderbar unter GNOME-Einstellungen → Tastatur → Eigene Tastenkombinationen.",
        "Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.":
            "Registriert eine GNOME-Tastenkombination ({}), um von überall aus ein Suchfeld für Notizen zu öffnen.",
        "Restore": "Wiederherstellen",

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "Aktiv: {} · Archiviert: {} · Papierkorb: {}",
        "Matches: {}": "Treffer: {}",
        "Notes exported: {}\nSaved to:\n{}": "Exportierte Notizen: {}\nGespeichert unter:\n{}",
        'A file named "{}" already exists. Replace it?': "Eine Datei namens „{}“ existiert bereits. Ersetzen?",
        "Notes imported: {}": "Importierte Notizen: {}",
        "Could not be imported: {}": "Konnten nicht importiert werden: {}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "Wiederhergestellt: {}. Nicht wiederhergestellt: {} — das Limit aktiver Notizen ({}) ist erreicht.",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "Alle Notizen im Papierkorb ({}) endgültig löschen?\nDies kann nicht rückgängig gemacht werden.",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "Aktive Notizen: {}. Notizen in der Exportdatei: {}.\n\nEs können nur noch {} importiert werden. Diese importieren und den Rest überspringen?",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "Notizen in „{name}“, die nicht geöffnet werden konnten: {count}. Sie wurden unverändert in der Datei belassen, es ging nichts verloren.",
        "Delete permanently": "Endgültig löschen",
        "Active": "Aktiv",
        "Archive": "Archiv",

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "Notiz archivieren",
        "Trash": "Papierkorb",
        "Active ({})": "Aktiv ({})",
        "Active ({}/{})": "Aktiv ({}/{})",
        "Archive ({})": "Archiv ({})",
        "Archive ({}/{})": "Archiv ({}/{})",
        "Trash ({})": "Papierkorb ({})",
        "Trash ({}/{})": "Papierkorb ({}/{})",
        "Archive Full": "Archiv voll",
        "Active Full": "Aktiv voll",
        "Partly Restored": "Teilweise wiederhergestellt",
        "Archive is full ({} notes).\nRemove something from the Archive first.":
            "Das Archiv ist voll ({} Notizen).\nEntferne zuerst etwas aus dem Archiv.",
        "You already have {} active notes — the maximum.\nArchive or delete one first.":
            "Du hast bereits {} aktive Notizen — das Maximum.\nArchiviere oder lösche zuerst eine.",
        "You already have {} active notes — the maximum.":
            "Du hast bereits {} aktive Notizen — das Maximum.",

        # ---- settings dialog ----
        "Start automatically on login": "Automatisch bei der Anmeldung starten",
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "Der Autostart-Eintrag in ~/.config/autostart/ konnte nicht aktualisiert werden. Prüfe, ob der Ordner beschreibbar ist.",
        "Creates an autostart entry in ~/.config/autostart/":
            "Erstellt einen Autostart-Eintrag in ~/.config/autostart/",
        "Requires GNOME (gsettings). Bind a shortcut manually instead.":
            "Erfordert GNOME (gsettings). Lege stattdessen manuell eine Tastenkombination fest.",
        "Global shortcut for new note": "Globale Tastenkombination für neue Notiz",
        "Global shortcut for new note from clipboard":
            "Globale Tastenkombination für Notiz aus Zwischenablage",
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Dieser Tastenkombination sind keine Tasten zugewiesen. Lege sie unter GNOME-Einstellungen → Tastatur → Eigene Tastenkombinationen fest.",
        "Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Drücke {} an beliebiger Stelle, um eine neue Notiz zu erstellen. Änderbar unter GNOME-Einstellungen → Tastatur → Eigene Tastenkombinationen.",
        "Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Drücke {} an beliebiger Stelle, um eine Notiz aus der Zwischenablage zu erstellen. Änderbar unter GNOME-Einstellungen → Tastatur → Eigene Tastenkombinationen.",
        "Registers a GNOME shortcut ({}) to create a new note.":
            "Registriert eine GNOME-Tastenkombination ({}) zum Erstellen einer neuen Notiz.",
        "Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.":
            "Registriert eine GNOME-Tastenkombination ({}) für eine Notiz, die mit dem Inhalt der Zwischenablage vorausgefüllt ist.",
        "UI Scale": "Oberflächenskalierung",
        "Scales the whole interface, text and icons (100%–200%).":
            "Skaliert die gesamte Oberfläche, Text und Symbole (100%–200%).",
        "Restart Sticky Notes to apply the new scale.":
            "Starte Sticky Notes neu, um die neue Skalierung zu übernehmen.",
        "Restart now": "Jetzt neu starten",
        "Default font size": "Standardschriftgröße",
        "Choose Font": "Schriftart wählen",
        "Search fonts…": "Schriftarten durchsuchen…",
        "Apply to New Notes": "Auf neue Notizen anwenden",
        "Note": "Notiz",
        "Default size for new notes": "Standardgröße für neue Notizen",
        "Width": "Breite",
        "Height": "Höhe",
        "Background opacity": "Hintergrunddeckkraft",
        "Makes the note paper see-through; text stays sharp. Applies to all current and future notes.":
            "Macht das Notizpapier durchscheinend; der Text bleibt scharf. Gilt für alle aktuellen und zukünftigen Notizen.",
        "Auto backup every": "Automatische Sicherung alle",
        "15 minutes": "15 Minuten",
        "30 minutes": "30 Minuten",
        "1 hour": "1 Stunde",
        "2 hours": "2 Stunden",
        "4 hours": "4 Stunden",
        "8 hours": "8 Stunden",
        "12 hours": "12 Stunden",
        "24 hours": "24 Stunden",
        "Disabled": "Deaktiviert",  # backup interval off (K-116)
        "Backup Now": "Jetzt sichern",
        "Last backup: {}": "Letzte Sicherung: {}",
        "No backup yet": "Noch keine Sicherung",
        "Restore from Backup": "Aus Sicherung wiederherstellen",
        "Notes recovery": "Notizwiederherstellung",
        "Some data files could not be read.": "Einige Datendateien konnten nicht gelesen werden.",
        'Saving failed': 'Speichern fehlgeschlagen',
        'Your latest changes could not be saved. Close Sticky Notes anyway?': 'Deine letzten Änderungen konnten nicht gespeichert werden. Sticky Notes trotzdem schließen?',
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': 'Wenn du fortfährst, gehen diese Änderungen verloren. Gib Speicherplatz frei oder prüfe, ob in den Ordner geschrieben werden darf, und versuche es dann erneut.',
        'Your changes could not be saved to "{name}".': "Deine Änderungen konnten nicht in „{name}“ gespeichert werden.",
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': 'Prüfe, ob der Datenträger voll ist und ob in den Ordner geschrieben werden darf. Sticky Notes versucht es weiter; bis es klappt, gibt es deine letzten Änderungen nur in den offenen Notizen — beende die App also nicht.',
        'Backup failed': 'Sicherung fehlgeschlagen',
        'A backup could not be created in the "{name}" folder.': "Im Ordner „{name}“ konnte keine Sicherung erstellt werden.",
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': 'Deine Notizen selbst sind gespeichert, aber dieser Wiederherstellungspunkt fehlt. Prüfe, ob der Datenträger voll ist und ob in den Ordner geschrieben werden darf.',
        '"{name}" could not be read and no valid backup was found.':
            "„{name}“ konnte nicht gelesen werden und es wurde keine gültige Sicherung gefunden.",
        'The damaged file was kept as "{kept}".':
            "Die beschädigte Datei wurde als „{kept}“ aufbewahrt.",
        'The damaged file was kept as "{kept}" so no data was overwritten.':
            "Die beschädigte Datei wurde als „{kept}“ aufbewahrt, damit keine Daten überschrieben wurden.",
        "EXPORT / IMPORT": "EXPORT / IMPORT",
        "Export to JSON…": "Als JSON exportieren…",
        "Import from JSON…": "Aus JSON importieren…",
        "Language": "Sprache",
        "Language changes apply after restart.": "Sprachänderungen werden nach dem Neustart wirksam.",
        # settings tab labels
        "General": "Allgemein",
        "Backup": "Sicherung",
        # snapping
        "Snapping && Tray": "Einrasten && Tray",
        "Tray": "Tray",
        "Snap to grid": "Am Raster einrasten",
        "Snap to other notes": "An anderen Notizen einrasten",
        "Snap size to grid": "Größe am Raster einrasten",
        "Grid size": "Rastergröße",
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.":
            "Notizen rasten ein, wenn du sie ablegst oder die Größenänderung beendest. Am Raster einrasten und Größe am Raster einrasten richten Position und Größe einer Notiz an einem unsichtbaren Raster aus; an anderen Notizen einrasten richtet Kanten an benachbarten Notizen aus. Die Rastergröße oben legt den Abstand fest.",

        # ---- about dialog ----
        "About Sticky Notes": "Über Sticky Notes",
        "Version {}": "Version {}",
        "A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6":
            "Eine schlanke Anwendung für Haftnotizen\nfür den Ubuntu-Desktop.\n\nErstellt mit Python & PyQt6",
        "View on GitHub": "Auf GitHub ansehen",
        "Made by Nikola Javorina": "Erstellt von Nikola Javorina",
        "For the sharpest result, keep system scaling at 100% and use this.": "Für die schärfste Darstellung: Systemskalierung auf 100% lassen und dies verwenden.",
        "Buy me a coffee": "Spendier mir einen Kaffee",

        # ---- message boxes ----
        "Limit Reached": "Limit erreicht",
        "Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.":
            "Maximum von {} aktiven Notizen erreicht.\nArchiviere oder verschiebe einige Notizen in den Papierkorb, bevor du neue erstellst.",
        "Export Complete": "Export abgeschlossen",
        "Export All": "Alle exportieren",
        "Export": "Exportieren",
        "There are no archived notes to export.": "Es gibt keine archivierten Notizen zum Exportieren.",
        "Export all archived notes to a JSON file.": "Exportiert alle archivierten Notizen in eine JSON-Datei.",
        "Export writes a portable JSON file of your ACTIVE notes (to move to "
        "another computer or re-import). Import always brings notes in as active. "
        "To export archived notes, use \"Export All\" in the Manager's Archive tab.":
            "Der Export schreibt eine portable JSON-Datei deiner AKTIVEN Notizen (zum Verschieben auf einen anderen Computer oder erneuten Import). Der Import fügt Notizen immer als aktiv hinzu. Um archivierte Notizen zu exportieren, nutze „Alle exportieren“ in der Archiv-Registerkarte der Verwaltung.",
        "Import Complete": "Import abgeschlossen",
        "Import Failed": "Import fehlgeschlagen",
        "Import — Limit Reached": "Import — Limit erreicht",
        "Could not read export file:\n{}": "Exportdatei konnte nicht gelesen werden:\n{}",
        "You already have {} active notes — the maximum.\nMove some notes to Trash before importing.":
            "Du hast bereits {} aktive Notizen — das Maximum.\nVerschiebe einige Notizen in den Papierkorb, bevor du importierst.",

        # ---- notifications ----
        "Sticky Notes — Reminder": "Sticky Notes — Erinnerung",
        "Snooze 10 min": "10 Min. später erinnern",

        # ---- settings: Note tab (auto-contrast + clean mode) ----
        "Adjust text & icon colour to note background":
            "Text- und Symbolfarbe an den Notizhintergrund anpassen",
        "Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.":
            "Dunkle Notizen erhalten automatisch helle Symbole und Text. Ausschalten, um die klassische dunkle Tinte beizubehalten.",
        "Auto-hide toolbar and header until you hover the note":
            "Symbolleiste und Kopfzeile automatisch ausblenden, bis du mit der Maus über die Notiz fährst",
        "Note border": "Notizrahmen",
        "Off": "Aus",
        "Always": "Immer",
        "Auto (light notes only)": "Automatisch (nur helle Notizen)",
        "Auto shows a border only on light notes, where it helps them stand out from a light background.":
            "Automatisch zeigt einen Rahmen nur bei hellen Notizen, wo er hilft, sich von einem hellen Hintergrund abzuheben.",
        "Notes show only their text at rest; hover the top of a note to bring the controls back. "
        "A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. "
        "Double-click a note's header to keep its controls open while you edit it; "
        "double-click again to hand that note back to auto-hide.":
            "Notizen zeigen im Ruhezustand nur ihren Text; fahre mit der Maus über den oberen Rand einer Notiz, um die Steuerelemente zurückzuholen. "
            "Ein einzelner Klick auf die Kopfzeile hält die Steuerelemente offen und lässt dich die Notiz mit den Pfeiltasten verschieben; ein Klick woanders blendet sie wieder aus. "
            "Doppelklicke auf die Kopfzeile einer Notiz, um ihre Steuerelemente offen zu halten, während du sie bearbeitest; "
            "ein weiterer Doppelklick gibt die Notiz zurück an das automatische Ausblenden.",
        "Code block": "Codeblock",
        "Inline code": "Inline-Code",
        "Enable code blocks": "Codeblöcke aktivieren",
        "Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.":
            "Fügt Codeblock-{ }- und Inline-Code-Schaltflächen zur Symbolleiste hinzu und aktiviert ihre Tastenkombinationen (Strg+M für Inline-Code, Strg+Umschalt+M für einen Codeblock). Nische — standardmäßig aus.",

        # ---- settings: appearance (theme) ----
        "Appearance": "Erscheinungsbild",
        "Window theme": "Fensterdesign",
        "Theme": "Design",
        "Light": "Hell",
        "Dark": "Dunkel",
        "Auto": "Automatisch",
        "Dark from": "Dunkel ab",
        "until": "bis",
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.":
            "Automatisch wechselt zwischen diesen Zeiten auf Dunkel; das Design ändert sich innerhalb einer Minute nach jeder Grenze. „Design wechseln“ im Tray gilt dann nur bis zur nächsten Grenze.",
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.":
            "Legt das Aussehen der Fenster, Menüs und Notizen der App fest. Der Wechsel zu Dunkel gibt jeder Notiz ohne eigene dunkle Farbe eine dunkle Standardfarbe; jede Notiz behält getrennte Farben für Hell und Dunkel, sodass der Rückwechsel die helle wiederherstellt. Notizen und die Hauptfenster ändern sofort ihre Farbe; einige Hilfsfenster (Über, die Liste der Tastenkombinationen) aktualisieren sich beim nächsten Öffnen — kein Neustart nötig.",

        # ---- settings: tray scroll ----
        "Scroll the tray icon to bring notes to front":
            "Über dem Tray-Symbol scrollen, um Notizen nach vorne zu holen",
        "Scroll up on the tray icon to raise your visible notes above "
        "other windows. Pinned notes are unaffected.":
            "Auf dem Tray-Symbol nach oben scrollen, um deine sichtbaren Notizen über andere "
            "Fenster zu heben. Angepinnte Notizen bleiben unberührt.",

        # ---- settings: Backup tab + restore dialogs ----
        "Backups": "Sicherungen",
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': "Sicherungen speichern Kopien ALLER deiner Notizen (aktiv, archiviert und Papierkorb) in einem backups-Ordner auf diesem Computer. „Jetzt sichern“, das Intervall der automatischen Sicherung und die tägliche automatische Sicherung fügen jeweils einen neuen Wiederherstellungspunkt hinzu; eine automatische Sicherung wird übersprungen, wenn sich nichts geändert hat. Aufbewahrt werden die 5 neuesten sowie die jeweils letzte der 5 jüngsten Tage. „Aus Sicherung wiederherstellen…“ lässt dich auswählen, zu welcher du zurückkehren möchtest (dies überschreibt deine aktuellen Notizen).",
        "Restore from Backup…": "Aus Sicherung wiederherstellen…",
        "Restore your notes from an earlier backup": "Stelle deine Notizen aus einer früheren Sicherung wieder her",
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            "Die 5 neuesten Sicherungen sowie die jeweils letzte der 5 jüngsten Tage. Die Wiederherstellung überschreibt deine aktuellen Notizen und kann nicht rückgängig gemacht werden — drücke zuerst „Jetzt sichern“, wenn du sie behalten möchtest.",
        "No backups yet.": "Noch keine Sicherungen.",
        "(latest)": "(neueste)",
        "Restore selected": "Auswahl wiederherstellen",
        "Replace your current notes with the backup from {}?\n\n"
        "This overwrites your current notes and cannot be undone. "
        "Use \"Backup Now\" first if you want to keep them.":
            "Deine aktuellen Notizen durch die Sicherung vom {} ersetzen?\n\nDies überschreibt deine aktuellen Notizen und kann nicht rückgängig gemacht werden. Nutze zuerst „Jetzt sichern“, wenn du sie behalten möchtest.",
        "Restore complete": "Wiederherstellung abgeschlossen",
        "Restore failed": "Wiederherstellung fehlgeschlagen",
        "Your notes were restored from the selected backup.":
            "Deine Notizen wurden aus der ausgewählten Sicherung wiederhergestellt.",
        "That backup could not be restored.": "Diese Sicherung konnte nicht wiederhergestellt werden.",
        "\"{name}\" could not be read and was restored from the backup of {when}.":
            "„{name}“ konnte nicht gelesen werden und wurde aus der Sicherung vom {when} wiederhergestellt.",

        # ---- keyboard shortcuts (tray + cheat-sheet) ----
        "Keyboard shortcuts…": "Tastenkombinationen…",
        "Keyboard shortcuts": "Tastenkombinationen",

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "Neue Notiz",
        "New note from clipboard": "Neue Notiz aus der Zwischenablage",
        "Always on top": "Immer im Vordergrund",
        "Lock / unlock": "Sperren / entsperren",
        "Duplicate": "Duplizieren",
        "Export…": "Exportieren…",
        "Move to trash": "In den Papierkorb verschieben",
        "Move note": "Notiz verschieben",
        "Bold / Italic / Underline / Strikethrough": "Fett / Kursiv / Unterstrichen / Durchgestrichen",
        "Font size": "Schriftgröße",
        "Move checklist item ↑ / ↓": "Checklisten-Eintrag ↑ / ↓ verschieben",
        "Indent list / checklist item": "Listen- / Checklisten-Eintrag einrücken",
        "Outdent list / checklist item": "Listen- / Checklisten-Eintrag ausrücken",
        "Exit code block": "Codeblock verlassen",
        "Keyboard shortcuts (this window)": "Tastenkombinationen (dieses Fenster)",
        "Close dialog / manager": "Dialog / Notizverwaltung schließen",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Strg",
        "Shift": "Umschalt",
        "Enter": "Enter",
        "Click the note's header first": "Zuerst auf die Kopfzeile der Notiz klicken",
        "Makes it a sub-item of the one above": "Macht ihn zum Untereintrag des darüberliegenden",
        "Plain Ctrl+V keeps the source formatting": "Normales Strg+V behält die Formatierung der Quelle",
        "Starts a plain line below; plain Enter stays in the block": "Beginnt darunter eine normale Zeile; normales Enter bleibt im Block",
        "Turn these on or off in Settings.": "In den Einstellungen ein- oder ausschalten.",
        # ---- cheat-sheet tabs + section notes (translated via tr(title), so the
        # AST scan in test_i18n_hr_complete can't see them — that test checks the
        # shortcuts catalog explicitly instead) ----
        "Global": "Global",
        "Text & lists": "Text & Listen",
        "Code": "Code",
        "Windows": "Fenster",
        "These act on the note you are using right now.":
            "Diese wirken sich auf die Notiz aus, die du gerade verwendest.",
        "These only do anything while \"Enable code blocks\" is on (Settings → Note).":
            "Diese wirken nur, wenn „Codeblöcke aktivieren“ eingeschaltet ist (Einstellungen → Notiz).",

        # ---- export: PNG ----
        "Image (.png)": "Bild (.png)",
        "PNG image (*.png)": "PNG-Bild (*.png)",
    },
    "es": {
        # ---- link to a missing file/folder ----
        "File not found": "Archivo no encontrado",
        "This file or folder no longer exists:": "Este archivo o carpeta ya no existe:",

        # ---- generic actions / buttons ----
        "OK": "Aceptar",
        "Cancel": "Cancelar",

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "Sí",
        "No": "No",
        "Save": "Guardar",
        "Close": "Cerrar",
        "Apply": "Aplicar",
        "Select": "Seleccionar",
        "Set": "Establecer",
        "Refresh": "Actualizar",
        "Copy": "Copiar",

        # ---- tray menu ----
        "New Note": "Nueva nota",
        "Show All": "Mostrar todo",
        "Hide All": "Ocultar todo",
        "Lock All": "Bloquear todo",
        "Unlock All": "Desbloquear todo",
        "Notes Manager": "Administrador de notas",
        "Settings": "Ajustes",
        "About": "Acerca de",
        "Toggle theme": "Cambiar tema",
        "Quit": "Salir",

        # ---- note header / toolbar ----
        "Note Options": "Opciones de la nota",
        "Toggle Toolbar": "Mostrar/ocultar barra de herramientas",
        "Lock / Unlock": "Bloquear / desbloquear",
        "Hide Note": "Ocultar nota",

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "Mostrar nota",
        "Pick a Colour": "Elegir un color",
        "Export Notes": "Exportar notas",
        "Import Notes": "Importar notas",
        "JSON Files (*.json)": "Archivos JSON (*.json)",
        "Always on Top": "Siempre visible",
        "Favorite": "Favorito",
        "Add to Favorites": "Añadir a favoritos",
        "Remove from Favorites": "Quitar de favoritos",
        "Bold (Ctrl+B)": "Negrita (Ctrl+B)",
        "Italic (Ctrl+I)": "Cursiva (Ctrl+I)",
        "Underline (Ctrl+U)": "Subrayado (Ctrl+U)",
        "Strikethrough (Ctrl+S)": "Tachado (Ctrl+S)",
        "Bullet list": "Lista con viñetas",
        "Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder":
            "Lista de tareas — Tab para sangrar, arrastra una casilla o Alt+↑/↓ para reordenar",
        "Checklist progress (done / total)": "Progreso de la lista (hechas / total)",
        "Increase font size": "Aumentar tamaño de fuente",
        "Decrease font size": "Reducir tamaño de fuente",
        "Text Colour": "Color del texto",
        "Default colour": "Color predeterminado",
        "Font family": "Tipo de fuente",
        "Click to set exact size": "Haz clic para fijar el tamaño exacto",
        "Click to open colour picker": "Haz clic para abrir el selector de color",
        "Write your note here…": "Escribe tu nota aquí…",
        "More fonts…": "Más fuentes…",

        # ---- note context menu ----
        "Change Colour…": "Cambiar color…",
        "Copy Note": "Copiar nota",
        "Rename…": "Renombrar…",
        "Rename": "Renombrar",          # Manager row menu (sits next to "Export")
        "Paste as plain text": "Pegar como texto sin formato",
        "Move to Trash": "Mover a la papelera",
        "Custom colour:": "Color personalizado:",

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "Amarillo",
        "Pink": "Rosa",
        "Blue": "Azul",
        "Green": "Verde",
        "Orange": "Naranja",
        "Purple": "Morado",
        "Peach": "Melocotón",
        "Cyan": "Cian",
        "Charcoal": "Carbón",
        "Graphite": "Grafito",
        "Slate": "Pizarra",
        "Teal": "Verde azulado",
        "Forest": "Verde bosque",
        "Wine": "Vino",
        "Plum": "Ciruela",
        "Umber": "Tierra de sombra",

        # ---- list styles (glyph kept) ----
        "●  Disc": "●  Círculo",
        "▪  Square": "▪  Cuadrado",
        "1.  Decimal": "1.  Números",
        "a.  Lower alpha": "a.  Minúsculas",
        "i.  Lower roman": "i.  Romanos minúsculos",
        "✕  Remove list": "✕  Quitar lista",

        # ---- rename dialog ----
        "Rename note": "Renombrar nota",
        "Note name:": "Nombre de la nota:",
        "Leave empty to use the automatic name (first line of the note).":
            "Déjalo vacío para usar el nombre automático (primera línea de la nota).",
        "Untitled": "Sin título",

        # ---- reminder dialog ----
        "Reminder": "Recordatorio",
        "Set reminder…": "Establecer recordatorio…",
        "Reminder: ": "Recordatorio: ",
        "Reminder: {} — change…": "Recordatorio: {} — cambiar…",
        "Current: ": "Actual: ",
        "Quick options:": "Opciones rápidas:",
        "Or a specific date and time:": "O una fecha y hora específicas:",
        "Date": "Fecha",
        "Time": "Hora",
        "In 10 min": "En 10 min",
        "In 30 min": "En 30 min",
        "In 1 hour": "En 1 hora",
        "In 3 hours": "En 3 horas",
        "In 8 hours": "En 8 horas",
        "In 24 hours": "En 24 horas",
        "Remove reminder": "Quitar recordatorio",

        # ---- export ----
        "Export Note": "Exportar nota",
        "Export Failed": "Error al exportar",
        "Plain text (.txt)": "Texto sin formato (.txt)",
        "OpenDocument (.odt)": "OpenDocument (.odt)",
        "PDF (.pdf)": "PDF (.pdf)",
        "Text files (*.txt)": "Archivos de texto (*.txt)",
        "OpenDocument (*.odt)": "OpenDocument (*.odt)",
        "PDF (*.pdf)": "PDF (*.pdf)",
        "(empty note)": "(nota vacía)",

        # ---- manager ----
        "Restore All": "Restaurar todo",
        "Delete All": "Eliminar todo",
        "Search notes…": "Buscar notas…",
        "Search notes": "Buscar notas",
        "Search Notes…": "Buscar notas…",
        "No matching notes": "No hay notas coincidentes",
        "Global shortcut for searching notes": "Atajo global para buscar notas",
        "Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Pulsa {} en cualquier lugar para abrir la paleta de búsqueda. Cámbialo en Configuración de GNOME → Teclado → Atajos personalizados.",
        "Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.":
            "Registra un atajo de GNOME ({}) para abrir un cuadro de búsqueda y encontrar una nota desde cualquier lugar.",
        "Restore": "Restaurar",

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "Activas: {} · Archivadas: {} · Papelera: {}",
        "Matches: {}": "Coincidencias: {}",
        "Notes exported: {}\nSaved to:\n{}": "Notas exportadas: {}\nGuardado en:\n{}",
        'A file named "{}" already exists. Replace it?': "Ya existe un archivo llamado «{}». ¿Reemplazarlo?",
        "Notes imported: {}": "Notas importadas: {}",
        "Could not be imported: {}": "No se pudieron importar: {}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "Restauradas: {}. Sin restaurar: {} — se alcanzó el límite de notas activas ({}).",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "¿Eliminar permanentemente todas las notas de la papelera ({})?\nEsta acción no se puede deshacer.",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "Notas activas: {}. Notas en el archivo de exportación: {}.\n\nSolo se pueden importar {} más. ¿Importarlas y omitir el resto?",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "Notas de «{name}» que no se pudieron abrir: {count}. Se conservaron sin cambios en el archivo, así que no se perdió nada.",
        "Delete permanently": "Eliminar permanentemente",
        "Active": "Activas",
        "Archive": "Archivo",

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "Archivar nota",
        "Trash": "Papelera",
        "Active ({})": "Activas ({})",
        "Active ({}/{})": "Activas ({}/{})",
        "Archive ({})": "Archivo ({})",
        "Archive ({}/{})": "Archivo ({}/{})",
        "Trash ({})": "Papelera ({})",
        "Trash ({}/{})": "Papelera ({}/{})",
        "Archive Full": "Archivo lleno",
        "Active Full": "Activas al máximo",
        "Partly Restored": "Restaurado parcialmente",
        "Archive is full ({} notes).\nRemove something from the Archive first.":
            "El archivo está lleno ({} notas).\nQuita algo del archivo primero.",
        "You already have {} active notes — the maximum.\nArchive or delete one first.":
            "Ya tienes {} notas activas — el máximo.\nArchiva o elimina una primero.",
        "You already have {} active notes — the maximum.":
            "Ya tienes {} notas activas — el máximo.",

        # ---- settings dialog ----
        "Start automatically on login": "Iniciar automáticamente al iniciar sesión",
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "No se pudo actualizar la entrada de inicio automático en ~/.config/autostart/. Comprueba que se puede escribir en la carpeta.",
        "Creates an autostart entry in ~/.config/autostart/":
            "Crea una entrada de inicio automático en ~/.config/autostart/",
        "Requires GNOME (gsettings). Bind a shortcut manually instead.":
            "Requiere GNOME (gsettings). Asigna un atajo manualmente en su lugar.",
        "Global shortcut for new note": "Atajo global para nueva nota",
        "Global shortcut for new note from clipboard":
            "Atajo global para nota desde el portapapeles",
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Este atajo no tiene teclas asignadas. Asígnalas en Configuración de GNOME → Teclado → Atajos personalizados.",
        "Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Pulsa {} en cualquier lugar para crear una nueva nota. Cámbialo en Configuración de GNOME → Teclado → Atajos personalizados.",
        "Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Pulsa {} en cualquier lugar para crear una nota desde el portapapeles. Cámbialo en Configuración de GNOME → Teclado → Atajos personalizados.",
        "Registers a GNOME shortcut ({}) to create a new note.":
            "Registra un atajo de GNOME ({}) para crear una nueva nota.",
        "Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.":
            "Registra un atajo de GNOME ({}) para crear una nota con el contenido del portapapeles ya incluido.",
        "UI Scale": "Escala de la interfaz",
        "Scales the whole interface, text and icons (100%–200%).":
            "Escala toda la interfaz, texto e iconos (100%–200%).",
        "Restart Sticky Notes to apply the new scale.":
            "Reinicia Sticky Notes para aplicar la nueva escala.",
        "Restart now": "Reiniciar ahora",
        "Default font size": "Tamaño de fuente predeterminado",
        "Choose Font": "Elegir fuente",
        "Search fonts…": "Buscar fuentes…",
        "Apply to New Notes": "Aplicar a notas nuevas",
        "Note": "Nota",
        "Default size for new notes": "Tamaño predeterminado de las notas nuevas",
        "Width": "Ancho",
        "Height": "Alto",
        "Background opacity": "Opacidad del fondo",
        "Makes the note paper see-through; text stays sharp. Applies to all current and future notes.":
            "Hace transparente el papel de la nota; el texto se mantiene nítido. Se aplica a todas las notas actuales y futuras.",
        "Auto backup every": "Copia de seguridad automática cada",
        "15 minutes": "15 minutos",
        "30 minutes": "30 minutos",
        "1 hour": "1 hora",
        "2 hours": "2 horas",
        "4 hours": "4 horas",
        "8 hours": "8 horas",
        "12 hours": "12 horas",
        "24 hours": "24 horas",
        "Disabled": "Desactivada",  # backup interval off (K-116)
        "Backup Now": "Hacer copia ahora",
        "Last backup: {}": "Última copia: {}",
        "No backup yet": "Todavía no hay copia",
        "Restore from Backup": "Restaurar desde copia de seguridad",
        "Notes recovery": "Recuperación de notas",
        "Some data files could not be read.": "Algunos archivos de datos no se pudieron leer.",
        'Saving failed': 'Error al guardar',
        'Your latest changes could not be saved. Close Sticky Notes anyway?': 'No se pudieron guardar tus últimos cambios. ¿Cerrar Sticky Notes de todos modos?',
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': 'Si continúas, esos cambios se perderán. Libera espacio en disco o comprueba que se pueda escribir en la carpeta y vuelve a intentarlo.',
        'Your changes could not be saved to "{name}".': "No se pudieron guardar tus cambios en «{name}».",
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': 'Comprueba que el disco no esté lleno y que se pueda escribir en la carpeta. Sticky Notes sigue intentándolo; hasta que lo consiga, tus últimos cambios solo existen en las notas abiertas, así que no cierres la aplicación.',
        'Backup failed': 'Error en la copia de seguridad',
        'A backup could not be created in the "{name}" folder.': 'No se pudo crear una copia de seguridad en la carpeta «{name}».',
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': 'Tus notas sí están guardadas, pero falta este punto de restauración. Comprueba que el disco no esté lleno y que se pueda escribir en la carpeta.',
        '"{name}" could not be read and no valid backup was found.':
            "«{name}» no se pudo leer y no se encontró ninguna copia de seguridad válida.",
        'The damaged file was kept as "{kept}".':
            "El archivo dañado se conservó como «{kept}».",
        'The damaged file was kept as "{kept}" so no data was overwritten.':
            "El archivo dañado se conservó como «{kept}» para no sobrescribir ningún dato.",
        "EXPORT / IMPORT": "EXPORTAR / IMPORTAR",
        "Export to JSON…": "Exportar a JSON…",
        "Import from JSON…": "Importar desde JSON…",
        "Language": "Idioma",
        "Language changes apply after restart.": "Los cambios de idioma se aplican tras reiniciar.",
        # settings tab labels
        "General": "General",
        "Backup": "Copia de seguridad",
        # snapping
        "Snapping && Tray": "Ajuste && bandeja",
        "Tray": "Bandeja",
        "Snap to grid": "Ajustar a la cuadrícula",
        "Snap to other notes": "Ajustar a otras notas",
        "Snap size to grid": "Ajustar tamaño a la cuadrícula",
        "Grid size": "Tamaño de la cuadrícula",
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.":
            "Las notas se ajustan al soltarlas o al terminar de cambiar su tamaño. Ajustar a la cuadrícula y ajustar tamaño a la cuadrícula alinean la posición y el tamaño de una nota a una cuadrícula invisible; ajustar a otras notas alinea los bordes con las notas cercanas. El tamaño de la cuadrícula de arriba define el espaciado.",

        # ---- about dialog ----
        "About Sticky Notes": "Acerca de Sticky Notes",
        "Version {}": "Versión {}",
        "A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6":
            "Una aplicación ligera de notas adhesivas\npara el escritorio de Ubuntu.\n\nCreado con Python y PyQt6",
        "View on GitHub": "Ver en GitHub",
        "Made by Nikola Javorina": "Creado por Nikola Javorina",
        "For the sharpest result, keep system scaling at 100% and use this.": "Para máxima nitidez, deja el escalado del sistema al 100% y usa esto.",
        "Buy me a coffee": "Invítame a un café",

        # ---- message boxes ----
        "Limit Reached": "Límite alcanzado",
        "Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.":
            "Se alcanzó el máximo de {} notas activas.\nArchiva o mueve algunas notas a la papelera antes de crear otras nuevas.",
        "Export Complete": "Exportación completada",
        "Export All": "Exportar todo",
        "Export": "Exportar",
        "There are no archived notes to export.": "No hay notas archivadas para exportar.",
        "Export all archived notes to a JSON file.": "Exporta todas las notas archivadas a un archivo JSON.",
        "Export writes a portable JSON file of your ACTIVE notes (to move to "
        "another computer or re-import). Import always brings notes in as active. "
        "To export archived notes, use \"Export All\" in the Manager's Archive tab.":
            "La exportación escribe un archivo JSON portátil de tus notas ACTIVAS (para moverlas a otro ordenador o reimportarlas). La importación siempre añade las notas como activas. Para exportar las archivadas, usa «Exportar todo» en la pestaña Archivo del Administrador.",
        "Import Complete": "Importación completada",
        "Import Failed": "Error al importar",
        "Import — Limit Reached": "Importar — límite alcanzado",
        "Could not read export file:\n{}": "No se pudo leer el archivo de exportación:\n{}",
        "You already have {} active notes — the maximum.\nMove some notes to Trash before importing.":
            "Ya tienes {} notas activas — el máximo.\nMueve algunas notas a la papelera antes de importar.",

        # ---- notifications ----
        "Sticky Notes — Reminder": "Sticky Notes — Recordatorio",
        "Snooze 10 min": "Posponer 10 min",

        # ---- settings: Note tab (auto-contrast + clean mode) ----
        "Adjust text & icon colour to note background":
            "Ajustar el color del texto e iconos al fondo de la nota",
        "Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.":
            "Las notas oscuras reciben iconos y texto claros automáticamente. Desactívalo para mantener la tinta oscura clásica.",
        "Auto-hide toolbar and header until you hover the note":
            "Ocultar automáticamente la barra de herramientas y el encabezado hasta pasar el ratón sobre la nota",
        "Note border": "Borde de la nota",
        "Off": "Desactivado",
        "Always": "Siempre",
        "Auto (light notes only)": "Automático (solo notas claras)",
        "Auto shows a border only on light notes, where it helps them stand out from a light background.":
            "Automático muestra un borde solo en notas claras, donde ayuda a que destaquen sobre un fondo claro.",
        "Notes show only their text at rest; hover the top of a note to bring the controls back. "
        "A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. "
        "Double-click a note's header to keep its controls open while you edit it; "
        "double-click again to hand that note back to auto-hide.":
            "En reposo, las notas muestran solo su texto; pasa el ratón por la parte superior de una nota para que "
            "vuelvan los controles. Un clic en el encabezado mantiene los controles visibles y permite mover la "
            "nota con las flechas del teclado; haz clic en otro lugar para volver a ocultarlos. "
            "Haz doble clic en el encabezado de una nota para mantener sus controles abiertos mientras la editas; "
            "doble clic de nuevo para devolverla al ocultamiento automático.",
        "Code block": "Bloque de código",
        "Inline code": "Código en línea",
        "Enable code blocks": "Habilitar bloques de código",
        "Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.":
            "Añade botones de bloque de código { } y código en línea a la barra de herramientas, y habilita sus atajos (Ctrl+M para código en línea, Ctrl+Shift+M para un bloque de código). Función específica — desactivada por defecto.",

        # ---- settings: appearance (theme) ----
        "Appearance": "Apariencia",
        "Window theme": "Tema de la ventana",
        "Theme": "Tema",
        "Light": "Claro",
        "Dark": "Oscuro",
        "Auto": "Automático",
        "Dark from": "Oscuro desde",
        "until": "hasta",
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.":
            "Automático cambia a Oscuro entre estas horas; el tema cambia dentro del minuto siguiente a cada límite. El «Cambiar tema» de la bandeja solo dura hasta el siguiente límite.",
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.":
            "Define el aspecto de las ventanas, menús y notas de la aplicación. Cambiar a Oscuro asigna un color oscuro predeterminado a cada nota sin color oscuro propio; cada nota conserva colores separados para Claro y Oscuro, así que volver atrás restaura el claro. Las notas y las ventanas principales cambian de color al instante; algunas ventanas auxiliares (Acerca de, la lista de atajos) se actualizan la próxima vez que se abren — sin necesidad de reiniciar.",

        # ---- settings: tray scroll ----
        "Scroll the tray icon to bring notes to front":
            "Desplaza sobre el icono de la bandeja para traer las notas al frente",
        "Scroll up on the tray icon to raise your visible notes above "
        "other windows. Pinned notes are unaffected.":
            "Desplaza hacia arriba sobre el icono de la bandeja para elevar tus notas visibles por "
            "encima de otras ventanas. Las notas fijadas no se ven afectadas.",

        # ---- settings: Backup tab + restore dialogs ----
        "Backups": "Copias de seguridad",
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': 'Las copias de seguridad guardan copias de TODAS tus notas (activas, archivadas y en la papelera) en una carpeta de copias de seguridad en este ordenador. «Hacer copia ahora», el intervalo de copia automática y la copia automática diaria añaden cada uno un nuevo punto de restauración; una copia automática se omite si no ha cambiado nada. Se conservan las 5 más recientes y, además, la última de cada uno de los 5 días más recientes. «Restaurar desde copia de seguridad…» te permite elegir a cuál volver (esto sobrescribe tus notas actuales).',
        "Restore from Backup…": "Restaurar desde copia de seguridad…",
        "Restore your notes from an earlier backup": "Restaura tus notas desde una copia de seguridad anterior",
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            'Las 5 copias de seguridad más recientes y, además, la última de cada uno de los 5 días más recientes. Restaurar sobrescribe tus notas actuales y no se puede deshacer — pulsa «Hacer copia ahora» primero si quieres conservarlas.',
        "No backups yet.": "Todavía no hay copias de seguridad.",
        "(latest)": "(más reciente)",
        "Restore selected": "Restaurar seleccionada",
        "Replace your current notes with the backup from {}?\n\n"
        "This overwrites your current notes and cannot be undone. "
        "Use \"Backup Now\" first if you want to keep them.":
            "¿Reemplazar tus notas actuales con la copia de seguridad de {}?\n\n"
            "Esto sobrescribe tus notas actuales y no se puede deshacer. "
            "Usa «Hacer copia ahora» primero si quieres conservarlas.",
        "Restore complete": "Restauración completada",
        "Restore failed": "Error al restaurar",
        "Your notes were restored from the selected backup.":
            "Tus notas se restauraron desde la copia de seguridad seleccionada.",
        "That backup could not be restored.": "Esa copia de seguridad no se pudo restaurar.",
        "\"{name}\" could not be read and was restored from the backup of {when}.":
            "«{name}» no se pudo leer y se restauró desde la copia de seguridad de {when}.",

        # ---- keyboard shortcuts (tray + cheat-sheet) ----
        "Keyboard shortcuts…": "Atajos de teclado…",
        "Keyboard shortcuts": "Atajos de teclado",

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "Nueva nota",
        "New note from clipboard": "Nueva nota desde el portapapeles",
        "Always on top": "Siempre visible",
        "Lock / unlock": "Bloquear / desbloquear",
        "Duplicate": "Duplicar",
        "Export…": "Exportar…",
        "Move to trash": "Mover a la papelera",
        "Move note": "Mover la nota",
        "Bold / Italic / Underline / Strikethrough": "Negrita / Cursiva / Subrayado / Tachado",
        "Font size": "Tamaño de fuente",
        "Move checklist item ↑ / ↓": "Mover elemento de la lista de tareas ↑ / ↓",
        "Indent list / checklist item": "Sangrar elemento de lista / lista de tareas",
        "Outdent list / checklist item": "Quitar sangría del elemento de lista / lista de tareas",
        "Exit code block": "Salir del bloque de código",
        "Keyboard shortcuts (this window)": "Atajos de teclado (esta ventana)",
        "Close dialog / manager": "Cerrar diálogo / administrador de notas",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Ctrl",
        "Shift": "Shift",
        "Enter": "Enter",
        "Click the note's header first": "Haz clic primero en el encabezado de la nota",
        "Makes it a sub-item of the one above": "Lo convierte en subelemento del de arriba",
        "Plain Ctrl+V keeps the source formatting": "Ctrl+V normal conserva el formato de origen",
        "Starts a plain line below; plain Enter stays in the block": "Empieza una línea normal debajo; Enter normal se queda en el bloque",
        "Turn these on or off in Settings.": "Actívalos o desactívalos en Ajustes.",
        # ---- cheat-sheet tabs + section notes (translated via tr(title), so the
        # AST scan in test_i18n_hr_complete can't see them — that test checks the
        # shortcuts catalog explicitly instead) ----
        "Global": "Global",
        "Text & lists": "Texto y listas",
        "Code": "Código",
        "Windows": "Ventanas",
        "These act on the note you are using right now.":
            "Estos actúan sobre la nota que estás usando ahora mismo.",
        "These only do anything while \"Enable code blocks\" is on (Settings → Note).":
            "Estos solo hacen algo mientras «Habilitar bloques de código» está activado (Ajustes → Nota).",

        # ---- export: PNG ----
        "Image (.png)": "Imagen (.png)",
        "PNG image (*.png)": "Imagen PNG (*.png)",
    },
    "fr": {
        # ---- link to a missing file/folder ----
        "File not found": "Fichier introuvable",
        "This file or folder no longer exists:": "Ce fichier ou dossier n'existe plus :",

        'OK': 'OK',
        'Cancel': 'Annuler',

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "Oui",
        "No": "Non",
        'Save': 'Enregistrer',
        'Close': 'Fermer',
        'Apply': 'Appliquer',
        'Select': 'Sélectionner',
        'Set': 'Définir',
        'Refresh': 'Actualiser',
        'Copy': 'Copier',
        'New Note': 'Nouvelle note',
        'Show All': 'Tout afficher',
        'Hide All': 'Tout masquer',
        'Lock All': 'Tout verrouiller',
        'Unlock All': 'Tout déverrouiller',
        'Notes Manager': 'Gestionnaire de notes',
        'Settings': 'Paramètres',
        'About': 'À propos',
        'Toggle theme': 'Changer de thème',
        'Quit': 'Quitter',
        'Note Options': 'Options de la note',
        'Toggle Toolbar': "Afficher/masquer la barre d'outils",
        'Lock / Unlock': 'Verrouiller / déverrouiller',
        'Hide Note': 'Masquer la note',

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "Afficher la note",
        "Pick a Colour": "Choisir une couleur",
        "Export Notes": "Exporter les notes",
        "Import Notes": "Importer des notes",
        "JSON Files (*.json)": "Fichiers JSON (*.json)",
        'Always on Top': 'Toujours au premier plan',
        'Favorite': 'Favori',
        'Add to Favorites': 'Ajouter aux favoris',
        'Remove from Favorites': 'Retirer des favoris',
        'Bold (Ctrl+B)': 'Gras (Ctrl+B)',
        'Italic (Ctrl+I)': 'Italique (Ctrl+I)',
        'Underline (Ctrl+U)': 'Souligné (Ctrl+U)',
        'Strikethrough (Ctrl+S)': 'Barré (Ctrl+S)',
        'Bullet list': 'Liste à puces',
        'Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder': 'Liste de tâches — Tab pour indenter, faites glisser une case ou Alt+↑/↓ pour réorganiser',
        'Checklist progress (done / total)': 'Progression de la liste (faites / total)',
        'Increase font size': 'Augmenter la taille de la police',
        'Decrease font size': 'Réduire la taille de la police',
        'Text Colour': 'Couleur du texte',
        'Default colour': 'Couleur par défaut',
        'Font family': 'Police',
        'Click to set exact size': 'Cliquez pour définir la taille exacte',
        'Click to open colour picker': 'Cliquez pour ouvrir le sélecteur de couleur',
        'Write your note here…': 'Écrivez votre note ici…',
        'More fonts…': 'Plus de polices…',
        'Change Colour…': 'Changer la couleur…',
        'Copy Note': 'Copier la note',
        'Rename…': 'Renommer…',
        'Rename': 'Renommer',
        'Paste as plain text': 'Coller comme texte brut',
        'Move to Trash': 'Déplacer vers la corbeille',
        'Custom colour:': 'Couleur personnalisée :',

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "Jaune",
        "Pink": "Rose",
        "Blue": "Bleu",
        "Green": "Vert",
        "Orange": "Orange",
        "Purple": "Violet",
        "Peach": "Pêche",
        "Cyan": "Cyan",
        "Charcoal": "Anthracite",
        "Graphite": "Graphite",
        "Slate": "Ardoise",
        "Teal": "Bleu canard",
        "Forest": "Vert forêt",
        "Wine": "Lie-de-vin",
        "Plum": "Prune",
        "Umber": "Terre d'ombre",
        '●  Disc': '●  Disque',
        '▪  Square': '▪  Carré',
        '1.  Decimal': '1.  Chiffres',
        'a.  Lower alpha': 'a.  Minuscules',
        'i.  Lower roman': 'i.  Chiffres romains',
        '✕  Remove list': '✕  Supprimer la liste',
        'Rename note': 'Renommer la note',
        'Note name:': 'Nom de la note :',
        'Leave empty to use the automatic name (first line of the note).': 'Laissez vide pour utiliser le nom automatique (première ligne de la note).',
        'Untitled': 'Sans titre',
        'Reminder': 'Rappel',
        'Set reminder…': 'Définir un rappel…',
        'Reminder: ': 'Rappel : ',
        'Reminder: {} — change…': 'Rappel : {} — modifier…',
        'Current: ': 'Actuel : ',
        'Quick options:': 'Options rapides :',
        'Or a specific date and time:': 'Ou une date et heure précises :',
        'Date': 'Date',
        'Time': 'Heure',
        'In 10 min': 'Dans 10 min',
        'In 30 min': 'Dans 30 min',
        'In 1 hour': 'Dans 1 heure',
        'In 3 hours': 'Dans 3 heures',
        'In 8 hours': 'Dans 8 heures',
        'In 24 hours': 'Dans 24 heures',
        'Remove reminder': 'Supprimer le rappel',
        'Export Note': 'Exporter la note',
        'Export Failed': "Échec de l'export",
        'Plain text (.txt)': 'Texte brut (.txt)',
        'OpenDocument (.odt)': 'OpenDocument (.odt)',
        'PDF (.pdf)': 'PDF (.pdf)',
        'Text files (*.txt)': 'Fichiers texte (*.txt)',
        'OpenDocument (*.odt)': 'OpenDocument (*.odt)',
        'PDF (*.pdf)': 'PDF (*.pdf)',
        '(empty note)': '(note vide)',
        'Restore All': 'Tout restaurer',
        'Delete All': 'Tout supprimer',
        'Search notes…': 'Rechercher des notes…',
        'Search notes': 'Rechercher des notes',
        'Search Notes…': 'Rechercher des notes…',
        'No matching notes': 'Aucune note correspondante',
        'Global shortcut for searching notes': 'Raccourci global pour rechercher des notes',
        'Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.': "Appuyez sur {} n'importe où pour ouvrir la palette de recherche. Modifiable dans Paramètres GNOME → Clavier → Raccourcis personnalisés.",
        'Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.': "Enregistre un raccourci GNOME ({}) pour ouvrir un champ de recherche permettant de trouver une note depuis n'importe où.",
        'Restore': 'Restaurer',

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "Actives : {} · Archivées : {} · Corbeille : {}",
        "Matches: {}": "Résultats : {}",
        "Notes exported: {}\nSaved to:\n{}": "Notes exportées : {}\nEnregistré dans :\n{}",
        'A file named "{}" already exists. Replace it?': "Un fichier nommé « {} » existe déjà. Le remplacer ?",
        "Notes imported: {}": "Notes importées : {}",
        "Could not be imported: {}": "N'ont pas pu être importées : {}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "Restaurées : {}. Non restaurées : {} — la limite de notes actives ({}) est atteinte.",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "Supprimer définitivement toutes les notes de la corbeille ({}) ?\nCette action est irréversible.",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "Notes actives : {}. Notes dans le fichier d'export : {}.\n\nSeules {} de plus peuvent être importées. Les importer et ignorer le reste ?",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "Notes de « {name} » qui n'ont pas pu être ouvertes : {count}. Elles ont été conservées telles quelles dans le fichier : rien n'a été perdu.",
        'Delete permanently': 'Supprimer définitivement',
        'Active': 'Actives',
        'Archive': 'Archive',

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "Archiver la note",
        'Trash': 'Corbeille',
        'Active ({})': 'Actives ({})',
        'Active ({}/{})': 'Actives ({}/{})',
        'Archive ({})': 'Archive ({})',
        'Archive ({}/{})': 'Archive ({}/{})',
        'Trash ({})': 'Corbeille ({})',
        'Trash ({}/{})': 'Corbeille ({}/{})',
        'Archive Full': 'Archive pleine',
        'Active Full': 'Actives au maximum',
        'Partly Restored': 'Partiellement restauré',
        'Archive is full ({} notes).\nRemove something from the Archive first.': "L'archive est pleine ({} notes).\nSupprimez d'abord quelque chose de l'archive.",
        'You already have {} active notes — the maximum.\nArchive or delete one first.': "Vous avez déjà {} notes actives — le maximum.\nArchivez ou supprimez-en une d'abord.",
        'You already have {} active notes — the maximum.': 'Vous avez déjà {} notes actives — le maximum.',
        'Start automatically on login': 'Démarrer automatiquement à la connexion',
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "Impossible de mettre à jour l'entrée de démarrage automatique dans ~/.config/autostart/. Vérifiez que le dossier est accessible en écriture.",
        'Creates an autostart entry in ~/.config/autostart/': 'Crée une entrée de démarrage automatique dans ~/.config/autostart/',
        'Requires GNOME (gsettings). Bind a shortcut manually instead.': 'Nécessite GNOME (gsettings). Définissez plutôt un raccourci manuellement.',
        'Global shortcut for new note': 'Raccourci global pour une nouvelle note',
        'Global shortcut for new note from clipboard': 'Raccourci global pour une note depuis le presse-papiers',
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Ce raccourci n'a aucune touche attribuée. Définissez-la dans Paramètres GNOME → Clavier → Raccourcis personnalisés.",
        'Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.': "Appuyez sur {} n'importe où pour créer une nouvelle note. Modifiable dans Paramètres GNOME → Clavier → Raccourcis personnalisés.",
        'Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.': "Appuyez sur {} n'importe où pour créer une note à partir du presse-papiers. Modifiable dans Paramètres GNOME → Clavier → Raccourcis personnalisés.",
        'Registers a GNOME shortcut ({}) to create a new note.': 'Enregistre un raccourci GNOME ({}) pour créer une nouvelle note.',
        'Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.': 'Enregistre un raccourci GNOME ({}) pour créer une note pré-remplie avec le contenu du presse-papiers.',
        'UI Scale': "Échelle de l'interface",
        'Scales the whole interface, text and icons (100%–200%).': "Redimensionne toute l'interface, le texte et les icônes (100 %–200 %).",
        'Restart Sticky Notes to apply the new scale.': 'Redémarrez Sticky Notes pour appliquer la nouvelle échelle.',
        'Restart now': 'Redémarrer maintenant',
        'Default font size': 'Taille de police par défaut',
        'Choose Font': 'Choisir une police',
        'Search fonts…': 'Rechercher des polices…',
        'Apply to New Notes': 'Appliquer aux nouvelles notes',
        'Note': 'Note',
        'Default size for new notes': 'Taille par défaut des nouvelles notes',
        'Width': 'Largeur',
        'Height': 'Hauteur',
        'Background opacity': "Opacité de l'arrière-plan",
        'Makes the note paper see-through; text stays sharp. Applies to all current and future notes.': "Rend le papier de la note transparent ; le texte reste net. S'applique à toutes les notes actuelles et futures.",
        'Auto backup every': 'Sauvegarde automatique toutes les',
        '15 minutes': '15 minutes',
        '30 minutes': '30 minutes',
        '1 hour': '1 heure',
        '2 hours': '2 heures',
        '4 hours': '4 heures',
        '8 hours': '8 heures',
        '12 hours': '12 heures',
        '24 hours': '24 heures',
        'Disabled': 'Désactivée',  # backup interval off (K-116)
        'Backup Now': 'Sauvegarder maintenant',
        'Last backup: {}': 'Dernière sauvegarde : {}',
        'No backup yet': "Aucune sauvegarde pour l'instant",
        'Restore from Backup': 'Restaurer depuis une sauvegarde',
        'Notes recovery': 'Récupération des notes',
        'Some data files could not be read.': "Certains fichiers de données n'ont pas pu être lus.",
        'Saving failed': "Échec de l'enregistrement",
        'Your latest changes could not be saved. Close Sticky Notes anyway?': "Vos dernières modifications n'ont pas pu être enregistrées. Fermer Sticky Notes quand même ?",
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': "Si vous continuez, ces modifications seront perdues. Libérez de l'espace disque ou vérifiez que le dossier est accessible en écriture, puis réessayez.",
        'Your changes could not be saved to "{name}".': "Vos modifications n'ont pas pu être enregistrées dans « {name} ».",
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': "Vérifiez que le disque n'est pas plein et que le dossier est accessible en écriture. Sticky Notes continue d'essayer ; tant que cela n'aboutit pas, vos dernières modifications n'existent que dans les notes ouvertes, alors ne quittez pas l'application.",
        'Backup failed': 'Échec de la sauvegarde',
        'A backup could not be created in the "{name}" folder.': 'Impossible de créer une sauvegarde dans le dossier « {name} ».',
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': "Vos notes elles-mêmes sont enregistrées, mais ce point de restauration manque. Vérifiez que le disque n'est pas plein et que le dossier est accessible en écriture.",
        '"{name}" could not be read and no valid backup was found.': "« {name} » n'a pas pu être lu et aucune sauvegarde valide n'a été trouvée.",
        'The damaged file was kept as "{kept}".': 'Le fichier endommagé a été conservé sous le nom « {kept} ».',
        'The damaged file was kept as "{kept}" so no data was overwritten.': "Le fichier endommagé a été conservé sous le nom « {kept} » afin qu'aucune donnée ne soit écrasée.",
        'EXPORT / IMPORT': 'EXPORT / IMPORT',
        'Export to JSON…': 'Exporter en JSON…',
        'Import from JSON…': 'Importer depuis JSON…',
        'Language': 'Langue',
        'Language changes apply after restart.': "Les changements de langue s'appliquent après redémarrage.",
        'General': 'Général',
        'Backup': 'Sauvegarde',
        'Snapping && Tray': 'Alignement && Zone de notification',
        'Tray': 'Zone de notification',
        'Snap to grid': 'Aligner sur la grille',
        'Snap to other notes': 'Aligner sur les autres notes',
        'Snap size to grid': 'Aligner la taille sur la grille',
        'Grid size': 'Taille de la grille',
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.": "Les notes s'alignent lorsque vous les déposez ou terminez leur redimensionnement. Aligner sur la grille et aligner la taille sur la grille alignent la position et la taille d'une note sur une grille invisible ; aligner sur les autres notes fait correspondre les bords avec les notes voisines. La taille de la grille ci-dessus définit l'espacement.",
        'About Sticky Notes': 'À propos de Sticky Notes',
        'Version {}': 'Version {}',
        'A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6':
            'Une application légère de notes autocollantes\npour le bureau Ubuntu.\n\nCréé avec Python et PyQt6',
        'View on GitHub': 'Voir sur GitHub',
        'Made by Nikola Javorina': 'Créé par Nikola Javorina',
        'For the sharpest result, keep system scaling at 100% and use this.': 'Pour une image nette, réglez le zoom du système à 100% et utilisez ceci.',
        'Buy me a coffee': 'Offrez-moi un café',
        'Limit Reached': 'Limite atteinte',
        'Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.': "Maximum de {} notes actives atteint.\nArchivez ou déplacez des notes vers la corbeille avant d'en créer de nouvelles.",
        'Export Complete': 'Export terminé',
        'Export All': 'Tout exporter',
        'Export': 'Exporter',
        'There are no archived notes to export.': "Il n'y a aucune note archivée à exporter.",
        'Export all archived notes to a JSON file.': 'Exporte toutes les notes archivées dans un fichier JSON.',
        "Export writes a portable JSON file of your ACTIVE notes (to move to another computer or re-import). Import always brings notes in as active. To export archived notes, use \"Export All\" in the Manager's Archive tab.": "L'export écrit un fichier JSON portable de vos notes ACTIVES (pour les transférer sur un autre ordinateur ou les réimporter). L'import ajoute toujours les notes comme actives. Pour exporter les notes archivées, utilisez « Tout exporter » dans l'onglet Archive du Gestionnaire.",
        'Import Complete': 'Import terminé',
        'Import Failed': "Échec de l'import",
        'Import — Limit Reached': 'Import — limite atteinte',
        'Could not read export file:\n{}': "Impossible de lire le fichier d'export :\n{}",
        'You already have {} active notes — the maximum.\nMove some notes to Trash before importing.': "Vous avez déjà {} notes actives — le maximum.\nDéplacez des notes vers la corbeille avant d'importer.",
        'Sticky Notes — Reminder': 'Sticky Notes — Rappel',
        'Snooze 10 min': 'Reporter de 10 min',
        'Adjust text & icon colour to note background': "Adapter la couleur du texte et des icônes à l'arrière-plan de la note",
        'Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.': "Les notes sombres reçoivent automatiquement des icônes et du texte clairs. Désactivez pour conserver l'encre sombre classique.",
        'Auto-hide toolbar and header until you hover the note': "Masquer automatiquement la barre d'outils et l'en-tête jusqu'à ce que vous survoliez la note",
        'Note border': 'Bordure de la note',
        'Off': 'Désactivée',
        'Always': 'Toujours',
        'Auto (light notes only)': 'Automatique (notes claires uniquement)',
        'Auto shows a border only on light notes, where it helps them stand out from a light background.': "Automatique affiche une bordure uniquement sur les notes claires, où elle les aide à se détacher d'un arrière-plan clair.",
        "Notes show only their text at rest; hover the top of a note to bring the controls back. A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. Double-click a note's header to keep its controls open while you edit it; double-click again to hand that note back to auto-hide.": "Au repos, les notes n'affichent que leur texte ; survolez le haut d'une note pour faire réapparaître les commandes. Un simple clic sur l'en-tête garde les commandes visibles et permet de déplacer la note avec les touches fléchées ; cliquez ailleurs pour les masquer à nouveau. Double-cliquez sur l'en-tête d'une note pour garder ses commandes ouvertes pendant que vous la modifiez ; double-cliquez à nouveau pour rendre cette note au masquage automatique.",
        'Code block': 'Bloc de code',
        'Inline code': 'Code en ligne',
        'Enable code blocks': 'Activer les blocs de code',
        'Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.': "Ajoute des boutons bloc de code { } et code en ligne à la barre d'outils, et active leurs raccourcis (Ctrl+M pour le code en ligne, Ctrl+Maj+M pour un bloc de code). Fonctionnalité de niche — désactivée par défaut.",
        'Appearance': 'Apparence',
        'Window theme': 'Thème de la fenêtre',
        'Theme': 'Thème',
        'Light': 'Clair',
        'Dark': 'Sombre',
        'Auto': 'Automatique',
        'Dark from': 'Sombre à partir de',
        'until': "jusqu'à",
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.": "Automatique passe au thème Sombre entre ces horaires ; le thème change dans la minute suivant chaque limite. Le « Changer de thème » de la zone de notification ne dure alors que jusqu'à la limite suivante.",
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.": "Définit l'apparence des fenêtres, menus et notes de l'application. Passer au thème Sombre donne à chaque note sans couleur sombre propre une couleur sombre par défaut ; chaque note conserve des couleurs distinctes pour Clair et Sombre, donc revenir en arrière restaure la couleur claire. Les notes et les fenêtres principales changent de couleur instantanément ; quelques fenêtres auxiliaires (À propos, la liste des raccourcis) se mettent à jour à la prochaine ouverture — aucun redémarrage requis.",
        'Scroll the tray icon to bring notes to front': "Défiler sur l'icône de la zone de notification pour amener les notes au premier plan",
        'Scroll up on the tray icon to raise your visible notes above other windows. Pinned notes are unaffected.': "Défilez vers le haut sur l'icône de la zone de notification pour faire passer vos notes visibles au-dessus des autres fenêtres. Les notes épinglées ne sont pas affectées.",
        'Backups': 'Sauvegardes',
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': "Les sauvegardes enregistrent des copies de TOUTES vos notes (actives, archivées et corbeille) dans un dossier de sauvegardes sur cet ordinateur. « Sauvegarder maintenant », l'intervalle de sauvegarde automatique et la sauvegarde automatique quotidienne ajoutent chacun un nouveau point de restauration ; une sauvegarde automatique est ignorée si rien n'a changé. Sont conservés les 5 plus récents, ainsi que le dernier de chacun des 5 derniers jours. « Restaurer depuis une sauvegarde… » vous permet de choisir celle vers laquelle revenir (cela écrase vos notes actuelles).",
        'Restore from Backup…': 'Restaurer depuis une sauvegarde…',
        'Restore your notes from an earlier backup': "Restaurez vos notes à partir d'une sauvegarde antérieure",
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            "Les 5 sauvegardes les plus récentes, ainsi que la dernière de chacun des 5 derniers jours. La restauration écrase vos notes actuelles et ne peut pas être annulée — appuyez d'abord sur « Sauvegarder maintenant » si vous souhaitez les conserver.",
        'No backups yet.': "Aucune sauvegarde pour l'instant.",
        '(latest)': '(la plus récente)',
        'Restore selected': 'Restaurer la sélection',
        'Replace your current notes with the backup from {}?\n\nThis overwrites your current notes and cannot be undone. Use "Backup Now" first if you want to keep them.': "Remplacer vos notes actuelles par la sauvegarde du {} ?\n\nCela écrase vos notes actuelles et ne peut pas être annulé. Utilisez d'abord « Sauvegarder maintenant » si vous souhaitez les conserver.",
        'Restore complete': 'Restauration terminée',
        'Restore failed': 'Échec de la restauration',
        'Your notes were restored from the selected backup.': 'Vos notes ont été restaurées à partir de la sauvegarde sélectionnée.',
        'That backup could not be restored.': "Cette sauvegarde n'a pas pu être restaurée.",
        '"{name}" could not be read and was restored from the backup of {when}.': "« {name} » n'a pas pu être lu et a été restauré à partir de la sauvegarde du {when}.",
        'Keyboard shortcuts…': 'Raccourcis clavier…',
        'Keyboard shortcuts': 'Raccourcis clavier',

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "Nouvelle note",
        "New note from clipboard": "Nouvelle note depuis le presse-papiers",
        "Always on top": "Toujours au premier plan",
        "Lock / unlock": "Verrouiller / déverrouiller",
        "Duplicate": "Dupliquer",
        "Export…": "Exporter…",
        "Move to trash": "Déplacer vers la corbeille",
        "Move note": "Déplacer la note",
        "Bold / Italic / Underline / Strikethrough": "Gras / Italique / Souligné / Barré",
        "Font size": "Taille de police",
        "Move checklist item ↑ / ↓": "Déplacer un élément de liste de tâches ↑ / ↓",
        "Indent list / checklist item": "Indenter un élément de liste / liste de tâches",
        "Outdent list / checklist item": "Désindenter un élément de liste / liste de tâches",
        "Exit code block": "Sortir du bloc de code",
        "Keyboard shortcuts (this window)": "Raccourcis clavier (cette fenêtre)",
        "Close dialog / manager": "Fermer la boîte de dialogue / le gestionnaire",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Ctrl",
        "Shift": "Maj",
        "Enter": "Entrée",
        "Click the note's header first": "Cliquez d'abord sur l'en-tête de la note",
        "Makes it a sub-item of the one above": "En fait un sous-élément de celui du dessus",
        "Plain Ctrl+V keeps the source formatting": "Ctrl+V simple conserve la mise en forme d'origine",
        "Starts a plain line below; plain Enter stays in the block": "Commence une ligne normale en dessous ; Entrée simple reste dans le bloc",
        'Turn these on or off in Settings.': 'Activez-les ou désactivez-les dans les Paramètres.',
        'Global': 'Global',
        'Text & lists': 'Texte et listes',
        'Code': 'Code',
        'Windows': 'Fenêtres',
        'These act on the note you are using right now.': 'Ceux-ci agissent sur la note que vous utilisez actuellement.',
        'These only do anything while "Enable code blocks" is on (Settings → Note).': "Ceux-ci n'ont d'effet que lorsque « Activer les blocs de code » est activé (Paramètres → Note).",
        'Image (.png)': 'Image (.png)',
        'PNG image (*.png)': 'Image PNG (*.png)',
    },
    "hr": {
        # ---- link to a missing file/folder ----
        "File not found": "Datoteka nije pronađena",
        "This file or folder no longer exists:": "Ova datoteka ili mapa više ne postoji:",

        # ---- generic actions / buttons ----
        "OK": "U redu",
        "Cancel": "Odustani",

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "Da",
        "No": "Ne",
        "Save": "Spremi",
        "Close": "Zatvori",
        "Apply": "Primijeni",
        "Select": "Odaberi",
        "Set": "Postavi",
        "Refresh": "Osvježi",
        "Copy": "Kopiraj",

        # ---- tray menu ----
        "New Note": "Nova bilješka",
        "Show All": "Prikaži sve",
        "Hide All": "Sakrij sve",
        "Lock All": "Zaključaj sve",
        "Unlock All": "Otključaj sve",
        "Notes Manager": "Upravitelj bilješki",
        "Settings": "Postavke",
        "About": "O programu",
        "Toggle theme": "Prebaci temu",
        "Quit": "Izlaz",

        # ---- note header / toolbar ----
        "Note Options": "Opcije bilješke",
        "Toggle Toolbar": "Prikaži/sakrij alatnu traku",
        "Lock / Unlock": "Zaključaj / otključaj",
        "Hide Note": "Sakrij bilješku",

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "Prikaži bilješku",
        "Pick a Colour": "Odaberi boju",
        "Export Notes": "Izvoz bilješki",
        "Import Notes": "Uvoz bilješki",
        "JSON Files (*.json)": "JSON datoteke (*.json)",
        "Always on Top": "Uvijek na vrhu",
        "Favorite": "Favorit",
        "Add to Favorites": "Dodaj u favorite",
        "Remove from Favorites": "Ukloni iz favorita",
        "Bold (Ctrl+B)": "Podebljano (Ctrl+B)",
        "Italic (Ctrl+I)": "Kurziv (Ctrl+I)",
        "Underline (Ctrl+U)": "Podcrtano (Ctrl+U)",
        "Strikethrough (Ctrl+S)": "Precrtano (Ctrl+S)",
        "Bullet list": "Lista s oznakama",
        "Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder":
            "Lista zadataka — Tab za uvlačenje, povucite okvir ili Alt+↑/↓ za presloživanje",
        "Checklist progress (done / total)": "Napredak liste (gotovo / ukupno)",
        "Increase font size": "Povećaj veličinu fonta",
        "Decrease font size": "Smanji veličinu fonta",
        "Text Colour": "Boja teksta",
        "Default colour": "Zadana boja",
        "Font family": "Vrsta fonta",
        "Click to set exact size": "Kliknite za točnu veličinu",
        "Click to open colour picker": "Kliknite za birač boja",
        "Write your note here…": "Napišite bilješku ovdje…",
        "More fonts…": "Više fontova…",

        # ---- note context menu ----
        "Change Colour…": "Promijeni boju…",
        "Copy Note": "Kopiraj bilješku",
        "Rename…": "Preimenuj…",
        "Rename": "Preimenuj",          # Manager row menu (sits next to "Export")
        "Paste as plain text": "Zalijepi kao čisti tekst",
        "Move to Trash": "Premjesti u smeće",
        "Custom colour:": "Prilagođena boja:",

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "Žuta",
        "Pink": "Ružičasta",
        "Blue": "Plava",
        "Green": "Zelena",
        "Orange": "Narančasta",
        "Purple": "Ljubičasta",
        "Peach": "Breskva",
        "Cyan": "Cijan",
        "Charcoal": "Antracit",
        "Graphite": "Grafit",
        "Slate": "Škriljevac",
        "Teal": "Plavozelena",
        "Forest": "Šumska zelena",
        "Wine": "Vinska crvena",
        "Plum": "Šljiva",
        "Umber": "Umbra",

        # ---- list styles (glyph kept) ----
        "●  Disc": "●  Krug",
        "▪  Square": "▪  Kvadrat",
        "1.  Decimal": "1.  Brojevi",
        "a.  Lower alpha": "a.  Mala slova",
        "i.  Lower roman": "i.  Mali rimski",
        "✕  Remove list": "✕  Ukloni listu",

        # ---- rename dialog ----
        "Rename note": "Preimenuj bilješku",
        "Note name:": "Naziv bilješke:",
        "Leave empty to use the automatic name (first line of the note).":
            "Ostavite prazno za automatski naziv (prvi red bilješke).",
        "Untitled": "Bez naziva",

        # ---- reminder dialog ----
        "Reminder": "Podsjetnik",
        "Set reminder…": "Postavi podsjetnik…",
        "Reminder: ": "Podsjetnik: ",
        "Reminder: {} — change…": "Podsjetnik: {} — promijeni…",
        "Current: ": "Trenutno: ",
        "Quick options:": "Brze opcije:",
        "Or a specific date and time:": "Ili određeni datum i vrijeme:",
        "Date": "Datum",
        "Time": "Vrijeme",
        "In 10 min": "Za 10 min",
        "In 30 min": "Za 30 min",
        "In 1 hour": "Za 1 sat",
        "In 3 hours": "Za 3 sata",
        "In 8 hours": "Za 8 sati",
        "In 24 hours": "Za 24 sata",
        "Remove reminder": "Ukloni podsjetnik",

        # ---- export ----
        "Export Note": "Izvoz bilješke",
        "Export Failed": "Izvoz nije uspio",
        "Plain text (.txt)": "Obični tekst (.txt)",
        "OpenDocument (.odt)": "OpenDocument (.odt)",
        "PDF (.pdf)": "PDF (.pdf)",
        "Text files (*.txt)": "Tekstualne datoteke (*.txt)",
        "OpenDocument (*.odt)": "OpenDocument (*.odt)",
        "PDF (*.pdf)": "PDF (*.pdf)",
        "(empty note)": "(prazna bilješka)",

        # ---- manager ----
        "Restore All": "Vrati sve",
        "Delete All": "Izbriši sve",
        "Search notes…": "Pretraži bilješke…",
        "Search notes": "Pretraži bilješke",
        "Search Notes…": "Pretraži bilješke…",
        "No matching notes": "Nema podudarnih bilješki",
        "Global shortcut for searching notes": "Globalni prečac za pretragu bilješki",
        "Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Pritisnite {} bilo gdje za otvaranje pretrage. Promijenite ga u GNOME Postavke → Tipkovnica → Prilagođeni prečaci.",
        "Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.":
            "Registrira GNOME prečac ({}) za otvaranje pretrage bilješki s bilo kojeg mjesta.",
        "Restore": "Vrati",

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "Aktivne: {} · Arhivirane: {} · Smeće: {}",
        "Matches: {}": "Podudaranja: {}",
        "Notes exported: {}\nSaved to:\n{}": "Izvezene bilješke: {}\nSpremljeno u:\n{}",
        'A file named "{}" already exists. Replace it?': "Datoteka „{}” već postoji. Zamijeniti je?",
        "Notes imported: {}": "Uvezene bilješke: {}",
        "Could not be imported: {}": "Nije bilo moguće uvesti: {}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "Vraćeno: {}. Nije vraćeno: {} — dosegnut je limit aktivnih ({}).",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "Trajno izbrisati sve bilješke u smeću ({})?\nOvo se ne može poništiti.",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "Aktivne bilješke: {}. Bilješke u datoteci izvoza: {}.\n\nMože se uvesti još samo {}. Uvesti njih i preskočiti ostatak?",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "Bilješke iz „{name}” koje nije moguće otvoriti: {count}. Sačuvane su nepromijenjene u datoteci, pa ništa nije izgubljeno.",
        "Delete permanently": "Trajno izbriši",
        "Active": "Aktivne",
        "Archive": "Arhiva",

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "Arhiviraj bilješku",
        "Trash": "Smeće",
        "Active ({})": "Aktivne ({})",
        "Active ({}/{})": "Aktivne ({}/{})",
        "Archive ({})": "Arhiva ({})",
        "Archive ({}/{})": "Arhiva ({}/{})",
        "Trash ({})": "Smeće ({})",
        "Trash ({}/{})": "Smeće ({}/{})",
        "Archive Full": "Arhiva puna",
        "Active Full": "Aktivne pune",
        "Partly Restored": "Djelomično vraćeno",
        "Archive is full ({} notes).\nRemove something from the Archive first.":
            "Arhiva je puna ({} bilješki).\nPrvo uklonite nešto iz arhive.",
        "You already have {} active notes — the maximum.\nArchive or delete one first.":
            "Već imate {} aktivnih bilješki — maksimum.\nPrvo neku arhivirajte ili izbrišite.",
        "You already have {} active notes — the maximum.":
            "Već imate {} aktivnih bilješki — maksimum.",

        # ---- settings dialog ----
        "Start automatically on login": "Automatski pokreni pri prijavi",
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "Stavka automatskog pokretanja u ~/.config/autostart/ nije se mogla ažurirati. Provjerite može li se pisati u mapu.",
        "Creates an autostart entry in ~/.config/autostart/":
            "Stvara stavku automatskog pokretanja u ~/.config/autostart/",
        "Requires GNOME (gsettings). Bind a shortcut manually instead.":
            "Zahtijeva GNOME (gsettings). Umjesto toga ručno postavite prečac.",
        "Global shortcut for new note": "Globalni prečac za novu bilješku",
        "Global shortcut for new note from clipboard":
            "Globalni prečac za bilješku iz međuspremnika",
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Ovaj prečac nema dodijeljene tipke. Postavite ih u GNOME Postavke → Tipkovnica → Prilagođeni prečaci.",
        "Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Pritisnite {} bilo gdje za novu bilješku. Promijenite ga u GNOME Postavke → Tipkovnica → Prilagođeni prečaci.",
        "Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Pritisnite {} bilo gdje za bilješku iz međuspremnika. Promijenite ga u GNOME Postavke → Tipkovnica → Prilagođeni prečaci.",
        "Registers a GNOME shortcut ({}) to create a new note.":
            "Registrira GNOME prečac ({}) za stvaranje nove bilješke.",
        "Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.":
            "Registrira GNOME prečac ({}) za bilješku ispunjenu sadržajem međuspremnika.",
        "UI Scale": "Veličina sučelja",
        "Scales the whole interface, text and icons (100%–200%).":
            "Skalira cijelo sučelje, tekst i ikone (100%–200%).",
        "Restart Sticky Notes to apply the new scale.":
            "Ponovno pokrenite Sticky Notes za primjenu novog mjerila.",
        "Restart now": "Ponovno pokreni sada",
        "Default font size": "Zadana veličina fonta",
        "Choose Font": "Odaberi font",
        "Search fonts…": "Pretraži fontove…",
        "Apply to New Notes": "Primijeni na nove bilješke",
        "Note": "Bilješka",
        "Default size for new notes": "Zadana veličina novih bilješki",
        "Width": "Širina",
        "Height": "Visina",
        "Background opacity": "Neprozirnost pozadine",
        "Makes the note paper see-through; text stays sharp. Applies to all current and future notes.":
            "Čini podlogu bilješke prozirnom; tekst ostaje oštar. Vrijedi za sve trenutne i buduće bilješke.",
        "Auto backup every": "Automatska kopija svakih",
        "15 minutes": "15 minuta",
        "30 minutes": "30 minuta",
        "1 hour": "1 sat",
        "2 hours": "2 sata",
        "4 hours": "4 sata",
        "8 hours": "8 sati",
        "12 hours": "12 sati",
        "24 hours": "24 sata",
        "Disabled": "Isključeno",  # backup interval off (K-116)
        "Backup Now": "Napravi kopiju sada",
        "Last backup: {}": "Zadnja kopija: {}",
        "No backup yet": "Još nema kopije",
        "Restore from Backup": "Vrati iz sigurnosne kopije",
        "Notes recovery": "Oporavak bilješki",
        "Some data files could not be read.": "Neke datoteke s podacima nije bilo moguće pročitati.",
        'Saving failed': 'Spremanje nije uspjelo',
        'Your latest changes could not be saved. Close Sticky Notes anyway?': 'Vaše zadnje izmjene nisu spremljene. Ipak zatvoriti Sticky Notes?',
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': 'Ako nastavite, te izmjene se gube. Oslobodite mjesto na disku ili provjerite može li se u mapu pisati, pa pokušajte ponovno.',
        'Your changes could not be saved to "{name}".': 'Vaše izmjene nije bilo moguće spremiti u „{name}”.',
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': 'Provjerite da disk nije pun i da se u mapu može pisati. Sticky Notes nastavlja pokušavati; dok ne uspije, vaše zadnje izmjene postoje samo u otvorenim bilješkama, zato ne zatvarajte aplikaciju.',
        'Backup failed': 'Sigurnosna kopija nije uspjela',
        'A backup could not be created in the "{name}" folder.': 'Sigurnosna kopija nije se mogla napraviti u mapi „{name}”.',
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': "Same bilješke su spremljene, ali ova točka vraćanja nedostaje. Provjerite da disk nije pun i da se u mapu može pisati.",
        '"{name}" could not be read and no valid backup was found.':
            "„{name}” nije bilo moguće pročitati i nije nađena valjana sigurnosna kopija.",
        'The damaged file was kept as "{kept}".':
            "Oštećena datoteka sačuvana je kao „{kept}”.",
        'The damaged file was kept as "{kept}" so no data was overwritten.':
            "Oštećena datoteka sačuvana je kao „{kept}” pa ništa nije prepisano.",
        "EXPORT / IMPORT": "IZVOZ / UVOZ",
        "Export to JSON…": "Izvezi u JSON…",
        "Import from JSON…": "Uvezi iz JSON…",
        "Language": "Jezik",
        "Language changes apply after restart.": "Promjena jezika primjenjuje se nakon ponovnog pokretanja.",
        # settings tab labels
        "General": "Općenito",
        "Backup": "Sigurnosne kopije",
        # snapping
        "Snapping && Tray": "Prianjanje && traka",
        "Tray": "Traka",
        "Snap to grid": "Prianjanje uz mrežu",
        "Snap to other notes": "Prianjanje uz druge bilješke",
        "Snap size to grid": "Prianjanje veličine uz mrežu",
        "Grid size": "Veličina mreže",
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.":
            "Bilješke prianjaju kad ih pustite ili završite promjenu veličine. Prianjanje uz mrežu i prianjanje veličine uz mrežu poravnavaju položaj i veličinu bilješke uz nevidljivu mrežu; prianjanje uz druge bilješke poravnava rubove sa susjednim bilješkama. Veličina mreže iznad određuje razmak.",

        # ---- about dialog ----
        "About Sticky Notes": "O programu Sticky Notes",
        "Version {}": "Verzija {}",
        "A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6":
            "Lagana aplikacija za ljepljive bilješke\nza Ubuntu radnu površinu.\n\nIzrađeno u Pythonu uz PyQt6",
        "View on GitHub": "Pogledaj na GitHubu",
        "Made by Nikola Javorina": "Izradio Nikola Javorina",
        "For the sharpest result, keep system scaling at 100% and use this.": "Za najoštriju sliku ostavite sistemsko skaliranje na 100% i koristite ovo.",
        "Buy me a coffee": "Časti me kavom",

        # ---- message boxes ----
        "Limit Reached": "Dosegnuto ograničenje",
        "Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.":
            "Dosegnut je maksimum od {} aktivnih bilješki.\nArhivirajte ili premjestite neke u smeće prije stvaranja novih.",
        "Export Complete": "Izvoz dovršen",
        "Export All": "Izvezi sve",
        "Export": "Izvezi",
        "There are no archived notes to export.": "Nema arhiviranih bilješki za izvoz.",
        "Export all archived notes to a JSON file.": "Izvezi sve arhivirane bilješke u JSON datoteku.",
        "Export writes a portable JSON file of your ACTIVE notes (to move to "
        "another computer or re-import). Import always brings notes in as active. "
        "To export archived notes, use \"Export All\" in the Manager's Archive tab.":
            "Izvoz zapisuje prenosivu JSON datoteku vaših AKTIVNIH bilješki (za prijenos na drugo računalo ili ponovni uvoz). Uvoz uvijek dodaje bilješke kao aktivne. Za izvoz arhiviranih koristite „Izvezi sve” u kartici Arhiva u Upravitelju bilješki.",
        "Import Complete": "Uvoz dovršen",
        "Import Failed": "Uvoz nije uspio",
        "Import — Limit Reached": "Uvoz — dosegnuto ograničenje",
        "Could not read export file:\n{}": "Datoteku izvoza nije moguće pročitati:\n{}",
        "You already have {} active notes — the maximum.\nMove some notes to Trash before importing.":
            "Već imate {} aktivnih bilješki — maksimum.\nPremjestite neke u smeće prije uvoza.",

        # ---- notifications ----
        "Sticky Notes — Reminder": "Sticky Notes — Podsjetnik",
        "Snooze 10 min": "Odgodi 10 min",

        # ---- settings: Note tab (auto-contrast + clean mode) ----
        "Adjust text & icon colour to note background":
            "Prilagodi boju teksta i ikona pozadini bilješke",
        "Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.":
            "Tamne bilješke automatski dobivaju svijetle ikone i tekst. Isključite za klasičnu tamnu tintu.",
        "Auto-hide toolbar and header until you hover the note":
            "Sakrij alatnu traku i zaglavlje dok ne prijeđete mišem preko bilješke",
        "Note border": "Obrub bilješke",
        "Off": "Isključeno",
        "Always": "Uvijek",
        "Auto (light notes only)": "Automatski (samo svijetle bilješke)",
        "Auto shows a border only on light notes, where it helps them stand out from a light background.":
            "Automatski prikazuje obrub samo na svijetlim bilješkama, gdje pomaže da se odvoje od svijetle pozadine.",
        "Notes show only their text at rest; hover the top of a note to bring the controls back. "
        "A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. "
        "Double-click a note's header to keep its controls open while you edit it; "
        "double-click again to hand that note back to auto-hide.":
            "Bilješke u mirovanju prikazuju samo tekst; prijeđite mišem preko vrha bilješke da vratite kontrole. Jedan klik na zaglavlje drži kontrole otvorenima i omogućuje pomicanje bilješke strelicama; klik drugdje ih ponovno skrije. Dvoklik na zaglavlje bilješke drži njezine kontrole otvorenima dok je uređujete; ponovni dvoklik vraća tu bilješku na automatsko skrivanje.",
        "Code block": "Blok koda",
        "Inline code": "Inline kod",
        "Enable code blocks": "Omogući blokove koda",
        "Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.":
            "Dodaje gumbe za blok koda { } i inline kod u alatnu traku te uključuje njihove prečace (Ctrl+M za inline kod, Ctrl+Shift+M za blok koda). Rijetko potrebno — isključeno po zadanom.",

        # ---- settings: appearance (theme) ----
        "Appearance": "Izgled",
        "Window theme": "Tema prozora",
        "Theme": "Tema",
        "Light": "Svijetla",
        "Dark": "Tamna",
        "Auto": "Automatski",
        "Dark from": "Tamna od",
        "until": "do",
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.":
            "Automatski prelazi na tamnu između ovih vremena; tema se mijenja unutar minute od svake granice. „Prebaci temu” iz trake tada vrijedi samo do iduće granice.",
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.":
            "Postavlja izgled prozora, izbornika i bilješki aplikacije. Prebacivanje na Tamnu daje svakoj bilješci bez vlastite tamne boje zadanu tamnu boju; svaka bilješka pamti zasebne boje za Svijetlu i Tamnu, pa povratak vraća svijetlu. Bilješke i glavni prozori preboje se odmah; nekoliko pomoćnih prozora (O programu, popis prečaca) osvježi se kad ih idući put otvorite — bez ponovnog pokretanja.",

        # ---- settings: tray scroll ----
        "Scroll the tray icon to bring notes to front":
            "Kotačić miša na ikoni u traci diže bilješke naprijed",
        "Scroll up on the tray icon to raise your visible notes above "
        "other windows. Pinned notes are unaffected.":
            "Kotačić miša prema gore na ikoni u traci diže vidljive bilješke iznad ostalih prozora. Bilješke „Uvijek na vrhu” ostaju netaknute.",

        # ---- settings: Backup tab + restore dialogs ----
        "Backups": "Sigurnosne kopije",
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': 'Sigurnosne kopije spremaju kopije SVIH bilješki (aktivne, arhivirane i smeće) u backups mapu na ovom računalu. „Napravi kopiju sada”, interval automatske kopije i dnevna automatska kopija svaki dodaju novu točku vraćanja; automatska se preskače ako se ništa nije promijenilo. Čuva se 5 najnovijih i uz njih zadnja iz svakog od 5 najnovijih dana. „Vrati iz sigurnosne kopije…” omogućuje odabir na koju se vratiti (ovo prepisuje trenutne bilješke).',
        "Restore from Backup…": "Vrati iz sigurnosne kopije…",
        "Restore your notes from an earlier backup": "Vrati bilješke iz ranije sigurnosne kopije",
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            '5 najnovijih sigurnosnih kopija i uz njih zadnja iz svakog od 5 najnovijih dana. Vraćanje prepisuje trenutne bilješke i ne može se poništiti — prvo pritisnite „Napravi kopiju sada” ako ih želite zadržati.',
        "No backups yet.": "Još nema sigurnosnih kopija.",
        "(latest)": "(najnovija)",
        "Restore selected": "Vrati odabrano",
        "Replace your current notes with the backup from {}?\n\n"
        "This overwrites your current notes and cannot be undone. "
        "Use \"Backup Now\" first if you want to keep them.":
            "Zamijeniti trenutne bilješke kopijom od {}?\n\nOvo prepisuje trenutne bilješke i ne može se poništiti. Prvo upotrijebite „Napravi kopiju sada” ako ih želite zadržati.",
        "Restore complete": "Vraćanje dovršeno",
        "Restore failed": "Vraćanje nije uspjelo",
        "Your notes were restored from the selected backup.":
            "Bilješke su vraćene iz odabrane sigurnosne kopije.",
        "That backup could not be restored.": "Tu sigurnosnu kopiju nije bilo moguće vratiti.",
        "\"{name}\" could not be read and was restored from the backup of {when}.":
            "„{name}” nije bilo moguće pročitati i vraćena je iz sigurnosne kopije od {when}.",

        # ---- keyboard shortcuts (tray + cheat-sheet) ----
        "Keyboard shortcuts…": "Tipkovnički prečaci…",
        "Keyboard shortcuts": "Tipkovnički prečaci",

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "Nova bilješka",
        "New note from clipboard": "Nova bilješka iz međuspremnika",
        "Always on top": "Uvijek na vrhu",
        "Lock / unlock": "Zaključaj / otključaj",
        "Duplicate": "Udvostruči",
        "Export…": "Izvezi…",
        "Move to trash": "Premjesti u smeće",
        "Move note": "Pomakni bilješku",
        "Bold / Italic / Underline / Strikethrough": "Podebljano / kurziv / podcrtano / precrtano",
        "Font size": "Veličina fonta",
        "Move checklist item ↑ / ↓": "Pomakni stavku liste zadataka ↑ / ↓",
        "Indent list / checklist item": "Uvuci stavku liste / liste zadataka",
        "Outdent list / checklist item": "Smanji uvlaku stavke liste / liste zadataka",
        "Exit code block": "Izađi iz bloka koda",
        "Keyboard shortcuts (this window)": "Tipkovnički prečaci (ovaj prozor)",
        "Close dialog / manager": "Zatvori dijalog / upravitelj",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Ctrl",
        "Shift": "Shift",
        "Enter": "Enter",
        "Click the note's header first": "Najprije kliknite zaglavlje bilješke",
        "Makes it a sub-item of the one above": "Postaje podstavka one iznad",
        "Plain Ctrl+V keeps the source formatting": "Obični Ctrl+V zadržava izvorno oblikovanje",
        "Starts a plain line below; plain Enter stays in the block": "Započinje običan red ispod; obični Enter ostaje u bloku",
        "Turn these on or off in Settings.": "Uključite ili isključite ih u Postavkama.",
        # ---- cheat-sheet tabs + section notes (translated via tr(title), so the
        # AST scan in test_i18n_hr_complete can't see them — that test checks the
        # shortcuts catalog explicitly instead) ----
        "Global": "Globalno",
        "Text & lists": "Tekst i liste",
        "Code": "Kod",
        "Windows": "Prozori",
        "These act on the note you are using right now.":
            "Ovo djeluje na bilješku koju trenutno koristite.",
        "These only do anything while \"Enable code blocks\" is on (Settings → Note).":
            "Ovo radi samo kad je uključeno „Omogući blokove koda” (Postavke → Bilješka).",

        # ---- export: PNG ----
        "Image (.png)": "Slika (.png)",
        "PNG image (*.png)": "PNG slika (*.png)",
    },
    "ru": {
        # ---- link to a missing file/folder ----
        "File not found": "Файл не найден",
        "This file or folder no longer exists:": "Этот файл или папка больше не существует:",

        'OK': 'ОК',
        'Cancel': 'Отмена',

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "Да",
        "No": "Нет",
        'Save': 'Сохранить',
        'Close': 'Закрыть',
        'Apply': 'Применить',
        'Select': 'Выбрать',
        'Set': 'Установить',
        'Refresh': 'Обновить',
        'Copy': 'Копировать',
        'New Note': 'Новая заметка',
        'Show All': 'Показать все',
        'Hide All': 'Скрыть все',
        'Lock All': 'Заблокировать все',
        'Unlock All': 'Разблокировать все',
        'Notes Manager': 'Менеджер заметок',
        'Settings': 'Настройки',
        'About': 'О программе',
        'Toggle theme': 'Переключить тему',
        'Quit': 'Выход',
        'Note Options': 'Параметры заметки',
        'Toggle Toolbar': 'Показать/скрыть панель инструментов',
        'Lock / Unlock': 'Заблокировать / разблокировать',
        'Hide Note': 'Скрыть заметку',

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "Показать заметку",
        "Pick a Colour": "Выберите цвет",
        "Export Notes": "Экспорт заметок",
        "Import Notes": "Импорт заметок",
        "JSON Files (*.json)": "Файлы JSON (*.json)",
        'Always on Top': 'Поверх всех окон',
        'Favorite': 'Избранное',
        'Add to Favorites': 'Добавить в избранное',
        'Remove from Favorites': 'Удалить из избранного',
        'Bold (Ctrl+B)': 'Жирный (Ctrl+B)',
        'Italic (Ctrl+I)': 'Курсив (Ctrl+I)',
        'Underline (Ctrl+U)': 'Подчёркнутый (Ctrl+U)',
        'Strikethrough (Ctrl+S)': 'Зачёркнутый (Ctrl+S)',
        'Bullet list': 'Маркированный список',
        'Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder': 'Список задач — Tab для отступа, перетащите флажок или Alt+↑/↓ для изменения порядка',
        'Checklist progress (done / total)': 'Прогресс списка (выполнено / всего)',
        'Increase font size': 'Увеличить размер шрифта',
        'Decrease font size': 'Уменьшить размер шрифта',
        'Text Colour': 'Цвет текста',
        'Default colour': 'Цвет по умолчанию',
        'Font family': 'Семейство шрифтов',
        'Click to set exact size': 'Нажмите, чтобы задать точный размер',
        'Click to open colour picker': 'Нажмите, чтобы открыть выбор цвета',
        'Write your note here…': 'Напишите заметку здесь…',
        'More fonts…': 'Больше шрифтов…',
        'Change Colour…': 'Изменить цвет…',
        'Copy Note': 'Копировать заметку',
        'Rename…': 'Переименовать…',
        'Rename': 'Переименовать',
        'Paste as plain text': 'Вставить как обычный текст',
        'Move to Trash': 'Переместить в корзину',
        'Custom colour:': 'Свой цвет:',

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "Жёлтый",
        "Pink": "Розовый",
        "Blue": "Голубой",
        "Green": "Зелёный",
        "Orange": "Оранжевый",
        "Purple": "Фиолетовый",
        "Peach": "Персиковый",
        "Cyan": "Бирюзовый",
        "Charcoal": "Угольный",
        "Graphite": "Графитовый",
        "Slate": "Сланцевый",
        "Teal": "Сине-зелёный",
        "Forest": "Лесной зелёный",
        "Wine": "Винный",
        "Plum": "Сливовый",
        "Umber": "Умбра",
        '●  Disc': '●  Круг',
        '▪  Square': '▪  Квадрат',
        '1.  Decimal': '1.  Числа',
        'a.  Lower alpha': 'a.  Строчные буквы',
        'i.  Lower roman': 'i.  Строчные римские',
        '✕  Remove list': '✕  Удалить список',
        'Rename note': 'Переименовать заметку',
        'Note name:': 'Название заметки:',
        'Leave empty to use the automatic name (first line of the note).': 'Оставьте пустым для автоматического названия (первая строка заметки).',
        'Untitled': 'Без названия',
        'Reminder': 'Напоминание',
        'Set reminder…': 'Установить напоминание…',
        'Reminder: ': 'Напоминание: ',
        'Reminder: {} — change…': 'Напоминание: {} — изменить…',
        'Current: ': 'Текущее: ',
        'Quick options:': 'Быстрые варианты:',
        'Or a specific date and time:': 'Или конкретная дата и время:',
        'Date': 'Дата',
        'Time': 'Время',
        'In 10 min': 'Через 10 мин',
        'In 30 min': 'Через 30 мин',
        'In 1 hour': 'Через 1 час',
        'In 3 hours': 'Через 3 часа',
        'In 8 hours': 'Через 8 часов',
        'In 24 hours': 'Через 24 часа',
        'Remove reminder': 'Удалить напоминание',
        'Export Note': 'Экспорт заметки',
        'Export Failed': 'Экспорт не удался',
        'Plain text (.txt)': 'Обычный текст (.txt)',
        'OpenDocument (.odt)': 'OpenDocument (.odt)',
        'PDF (.pdf)': 'PDF (.pdf)',
        'Text files (*.txt)': 'Текстовые файлы (*.txt)',
        'OpenDocument (*.odt)': 'OpenDocument (*.odt)',
        'PDF (*.pdf)': 'PDF (*.pdf)',
        '(empty note)': '(пустая заметка)',
        'Restore All': 'Восстановить все',
        'Delete All': 'Удалить все',
        'Search notes…': 'Поиск заметок…',
        'Search notes': 'Поиск заметок',
        'Search Notes…': 'Поиск заметок…',
        'No matching notes': 'Нет подходящих заметок',
        'Global shortcut for searching notes': 'Глобальное сочетание клавиш для поиска заметок',
        'Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.': "Нажмите {} в любом месте, чтобы открыть панель поиска. Измените сочетание в Параметрах GNOME → Клавиатура → Пользовательские комбинации клавиш.",
        'Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.': 'Регистрирует сочетание клавиш GNOME ({}) для открытия поля поиска заметок из любого места.',
        'Restore': 'Восстановить',

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "Активные: {} · В архиве: {} · В корзине: {}",
        "Matches: {}": "Совпадений: {}",
        "Notes exported: {}\nSaved to:\n{}": "Экспортировано заметок: {}\nСохранено в:\n{}",
        'A file named "{}" already exists. Replace it?': "Файл «{}» уже существует. Заменить его?",
        "Notes imported: {}": "Импортировано заметок: {}",
        "Could not be imported: {}": "Не удалось импортировать: {}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "Восстановлено: {}. Не восстановлено: {} — достигнут лимит активных ({}).",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "Удалить навсегда все заметки в корзине ({})?\nЭто действие нельзя отменить.",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "Активных заметок: {}. Заметок в файле экспорта: {}.\n\nМожно импортировать ещё только {}. Импортировать их и пропустить остальные?",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "Не удалось открыть заметки из «{name}»: {count}. Они сохранены в файле без изменений, ничего не потеряно.",
        'Delete permanently': 'Удалить навсегда',
        'Active': 'Активные',
        'Archive': 'Архив',

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "Архивировать заметку",
        'Trash': 'Корзина',
        'Active ({})': 'Активные ({})',
        'Active ({}/{})': 'Активные ({}/{})',
        'Archive ({})': 'Архив ({})',
        'Archive ({}/{})': 'Архив ({}/{})',
        'Trash ({})': 'Корзина ({})',
        'Trash ({}/{})': 'Корзина ({}/{})',
        'Archive Full': 'Архив заполнен',
        'Active Full': 'Активные заполнены',
        'Partly Restored': 'Частично восстановлено',
        'Archive is full ({} notes).\nRemove something from the Archive first.': 'Архив заполнен ({} заметок).\nСначала удалите что-нибудь из архива.',
        'You already have {} active notes — the maximum.\nArchive or delete one first.': 'У вас уже есть {} активных заметок — это максимум.\nСначала архивируйте или удалите одну.',
        'You already have {} active notes — the maximum.': 'У вас уже есть {} активных заметок — это максимум.',
        'Start automatically on login': 'Запускать автоматически при входе',
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "Не удалось обновить запись автозапуска в ~/.config/autostart/. Проверьте, доступна ли папка для записи.",
        'Creates an autostart entry in ~/.config/autostart/': 'Создаёт запись автозапуска в ~/.config/autostart/',
        'Requires GNOME (gsettings). Bind a shortcut manually instead.': 'Требуется GNOME (gsettings). Вместо этого назначьте сочетание клавиш вручную.',
        'Global shortcut for new note': 'Глобальное сочетание клавиш для новой заметки',
        'Global shortcut for new note from clipboard': 'Глобальное сочетание клавиш для заметки из буфера обмена',
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Этому сочетанию не назначены клавиши. Задайте их в Параметрах GNOME → Клавиатура → Пользовательские комбинации клавиш.",
        'Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.': "Нажмите {} в любом месте, чтобы создать новую заметку. Измените сочетание в Параметрах GNOME → Клавиатура → Пользовательские комбинации клавиш.",
        'Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.': "Нажмите {} в любом месте, чтобы создать заметку из буфера обмена. Измените сочетание в Параметрах GNOME → Клавиатура → Пользовательские комбинации клавиш.",
        'Registers a GNOME shortcut ({}) to create a new note.': 'Регистрирует сочетание клавиш GNOME ({}) для создания новой заметки.',
        'Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.': 'Регистрирует сочетание клавиш GNOME ({}) для создания заметки с содержимым буфера обмена.',
        'UI Scale': 'Масштаб интерфейса',
        'Scales the whole interface, text and icons (100%–200%).': 'Масштабирует весь интерфейс, текст и значки (100%–200%).',
        'Restart Sticky Notes to apply the new scale.': 'Перезапустите Sticky Notes, чтобы применить новый масштаб.',
        'Restart now': 'Перезапустить сейчас',
        'Default font size': 'Размер шрифта по умолчанию',
        'Choose Font': 'Выбрать шрифт',
        'Search fonts…': 'Поиск шрифтов…',
        'Apply to New Notes': 'Применить к новым заметкам',
        'Note': 'Заметка',
        'Default size for new notes': 'Размер новых заметок по умолчанию',
        'Width': 'Ширина',
        'Height': 'Высота',
        'Background opacity': "Непрозрачность фона",
        'Makes the note paper see-through; text stays sharp. Applies to all current and future notes.': 'Делает бумагу заметки прозрачной; текст остаётся чётким. Применяется ко всем текущим и будущим заметкам.',
        'Auto backup every': 'Автосохранение копии каждые',
        '15 minutes': '15 минут',
        '30 minutes': '30 минут',
        '1 hour': '1 час',
        '2 hours': '2 часа',
        '4 hours': '4 часа',
        '8 hours': '8 часов',
        '12 hours': '12 часов',
        '24 hours': '24 часа',
        'Disabled': 'Отключено',  # backup interval off (K-116)
        'Backup Now': 'Создать копию сейчас',
        'Last backup: {}': 'Последняя копия: {}',
        'No backup yet': 'Копий ещё нет',
        'Restore from Backup': 'Восстановить из копии',
        'Notes recovery': 'Восстановление заметок',
        'Some data files could not be read.': 'Некоторые файлы данных не удалось прочитать.',
        'Saving failed': 'Не удалось сохранить',
        'Your latest changes could not be saved. Close Sticky Notes anyway?': 'Не удалось сохранить последние изменения. Всё равно закрыть Sticky Notes?',
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': 'Если продолжить, эти изменения будут потеряны. Освободите место на диске или проверьте, можно ли записывать в папку, и повторите попытку.',
        'Your changes could not be saved to "{name}".': 'Не удалось сохранить ваши изменения в «{name}».',
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': 'Проверьте, не заполнен ли диск и можно ли записывать в папку. Sticky Notes продолжает попытки; пока они не удадутся, последние изменения есть только в открытых заметках, поэтому не закрывайте приложение.',
        'Backup failed': 'Не удалось создать резервную копию',
        'A backup could not be created in the "{name}" folder.': 'Не удалось создать резервную копию в папке «{name}».',
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': 'Сами заметки сохранены, но этой точки восстановления нет. Проверьте, что диск не заполнен и в папку можно записывать.',
        '"{name}" could not be read and no valid backup was found.': '«{name}» не удалось прочитать, и подходящая резервная копия не найдена.',
        'The damaged file was kept as "{kept}".': 'Повреждённый файл сохранён как «{kept}».',
        'The damaged file was kept as "{kept}" so no data was overwritten.': 'Повреждённый файл сохранён как «{kept}», поэтому данные не были перезаписаны.',
        'EXPORT / IMPORT': 'ЭКСПОРТ / ИМПОРТ',
        'Export to JSON…': 'Экспорт в JSON…',
        'Import from JSON…': 'Импорт из JSON…',
        'Language': 'Язык',
        'Language changes apply after restart.': 'Изменение языка применяется после перезапуска.',
        'General': 'Общие',
        'Backup': 'Резервные копии',
        'Snapping && Tray': 'Привязка && трей',
        'Tray': 'Трей',
        'Snap to grid': 'Привязка к сетке',
        'Snap to other notes': 'Привязка к другим заметкам',
        'Snap size to grid': 'Привязка размера к сетке',
        'Grid size': 'Размер сетки',
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.": 'Заметки привязываются при отпускании или после изменения размера. Привязка к сетке и привязка размера к сетке выравнивают положение и размер заметки по невидимой сетке; привязка к другим заметкам выравнивает края по соседним заметкам. Размер сетки выше задаёт шаг.',
        'About Sticky Notes': 'О программе Sticky Notes',
        'Version {}': 'Версия {}',
        'A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6':
            'Лёгкое приложение для стикеров\nдля рабочего стола Ubuntu.\n\nСоздано с помощью Python и PyQt6',
        'View on GitHub': 'Открыть на GitHub',
        'Made by Nikola Javorina': 'Автор: Никола Яворина',
        'For the sharpest result, keep system scaling at 100% and use this.': 'Для максимальной чёткости оставьте системное масштабирование на 100% и используйте это.',
        'Buy me a coffee': 'Угостить меня кофе',
        'Limit Reached': 'Достигнут лимит',
        'Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.': 'Достигнут максимум в {} активных заметок.\nАрхивируйте или переместите некоторые в корзину перед созданием новых.',
        'Export Complete': 'Экспорт завершён',
        'Export All': 'Экспортировать все',
        'Export': 'Экспорт',
        'There are no archived notes to export.': 'Нет архивных заметок для экспорта.',
        'Export all archived notes to a JSON file.': 'Экспортировать все архивные заметки в файл JSON.',
        "Export writes a portable JSON file of your ACTIVE notes (to move to another computer or re-import). Import always brings notes in as active. To export archived notes, use \"Export All\" in the Manager's Archive tab.": 'Экспорт создаёт переносимый файл JSON с вашими АКТИВНЫМИ заметками (для переноса на другой компьютер или повторного импорта). Импорт всегда добавляет заметки как активные. Чтобы экспортировать архивные заметки, используйте «Экспортировать все» на вкладке «Архив» в менеджере.',
        'Import Complete': 'Импорт завершён',
        'Import Failed': 'Импорт не удался',
        'Import — Limit Reached': 'Импорт — достигнут лимит',
        'Could not read export file:\n{}': 'Не удалось прочитать файл экспорта:\n{}',
        'You already have {} active notes — the maximum.\nMove some notes to Trash before importing.': 'У вас уже есть {} активных заметок — это максимум.\nПеред импортом переместите некоторые в корзину.',
        'Sticky Notes — Reminder': 'Sticky Notes — Напоминание',
        'Snooze 10 min': 'Отложить на 10 мин',
        'Adjust text & icon colour to note background': 'Подстраивать цвет текста и значков под фон заметки',
        'Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.': 'Тёмные заметки автоматически получают светлые значки и текст. Отключите, чтобы сохранить классические тёмные чернила.',
        'Auto-hide toolbar and header until you hover the note': 'Автоматически скрывать панель инструментов и заголовок, пока курсор не наведён на заметку',
        'Note border': 'Рамка заметки',
        'Off': 'Выключено',
        'Always': 'Всегда',
        'Auto (light notes only)': 'Автоматически (только светлые заметки)',
        'Auto shows a border only on light notes, where it helps them stand out from a light background.': 'Автоматический режим показывает рамку только на светлых заметках, где она помогает выделить их на светлом фоне.',
        "Notes show only their text at rest; hover the top of a note to bring the controls back. A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. Double-click a note's header to keep its controls open while you edit it; double-click again to hand that note back to auto-hide.": 'В состоянии покоя заметки показывают только текст; наведите курсор на верх заметки, чтобы вернуть элементы управления. Один щелчок по заголовку удерживает элементы управления открытыми и позволяет перемещать заметку клавишами со стрелками; щелчок в другом месте снова скрывает их. Двойной щелчок по заголовку заметки удерживает её элементы управления открытыми во время редактирования; повторный двойной щелчок возвращает заметку в режим автоскрытия.',
        'Code block': 'Блок кода',
        'Inline code': 'Встроенный код',
        'Enable code blocks': 'Включить блоки кода',
        'Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.': 'Добавляет кнопки блока кода { } и встроенного кода на панель инструментов, а также включает их сочетания клавиш (Ctrl+M для встроенного кода, Ctrl+Shift+M для блока кода). Редко используется — по умолчанию выключено.',
        'Appearance': 'Внешний вид',
        'Window theme': 'Тема окон',
        'Theme': 'Тема',
        'Light': 'Светлая',
        'Dark': 'Тёмная',
        'Auto': 'Автоматически',
        'Dark from': 'Тёмная с',
        'until': 'до',
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.": 'Автоматический режим переключается на тёмную тему между этими временами; тема меняется в течение минуты после каждой границы. Переключение темы из трея действует только до следующей границы.',
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.": 'Задаёт внешний вид окон, меню и заметок приложения. Переключение на тёмную тему даёт каждой заметке без собственного тёмного цвета тёмный цвет по умолчанию; каждая заметка хранит отдельные цвета для светлой и тёмной темы, поэтому обратное переключение восстанавливает светлый цвет. Заметки и главные окна перекрашиваются мгновенно; несколько вспомогательных окон (О программе, список сочетаний клавиш) обновляются при следующем открытии — перезапуск не требуется.',
        'Scroll the tray icon to bring notes to front': 'Прокрутка на значке в трее выводит заметки на передний план',
        'Scroll up on the tray icon to raise your visible notes above other windows. Pinned notes are unaffected.': 'Прокрутите вверх на значке в трее, чтобы поднять видимые заметки над другими окнами. Закреплённые заметки не затрагиваются.',
        'Backups': 'Резервные копии',
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': 'Резервные копии сохраняют копии ВСЕХ ваших заметок (активные, архивные и корзина) в папке backups на этом компьютере. «Создать копию сейчас», интервал автосохранения и ежедневное автосохранение каждый раз добавляют новую точку восстановления; автоматическая копия пропускается, если ничего не изменилось. Хранятся 5 последних, а также последняя за каждый из 5 последних дней. «Восстановить из копии…» позволяет выбрать, к какой точке вернуться (это перезапишет текущие заметки).',
        'Restore from Backup…': 'Восстановить из копии…',
        'Restore your notes from an earlier backup': 'Восстановить заметки из более ранней резервной копии',
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            '5 последних резервных копий, а также последняя за каждый из 5 последних дней. Восстановление перезаписывает текущие заметки и не может быть отменено — сначала нажмите «Создать копию сейчас», если хотите их сохранить.',
        'No backups yet.': 'Резервных копий ещё нет.',
        '(latest)': '(последняя)',
        'Restore selected': 'Восстановить выбранное',
        'Replace your current notes with the backup from {}?\n\nThis overwrites your current notes and cannot be undone. Use "Backup Now" first if you want to keep them.': 'Заменить текущие заметки резервной копией от {}?\n\nЭто перезапишет текущие заметки и не может быть отменено. Сначала используйте «Создать копию сейчас», если хотите их сохранить.',
        'Restore complete': 'Восстановление завершено',
        'Restore failed': 'Восстановление не удалось',
        'Your notes were restored from the selected backup.': 'Ваши заметки восстановлены из выбранной резервной копии.',
        'That backup could not be restored.': 'Эту резервную копию не удалось восстановить.',
        '"{name}" could not be read and was restored from the backup of {when}.': "«{name}» не удалось прочитать, и он восстановлен из резервной копии от {when}.",
        'Keyboard shortcuts…': 'Сочетания клавиш…',
        'Keyboard shortcuts': 'Сочетания клавиш',

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "Новая заметка",
        "New note from clipboard": "Новая заметка из буфера обмена",
        "Always on top": "Поверх всех окон",
        "Lock / unlock": "Заблокировать / разблокировать",
        "Duplicate": "Дублировать",
        "Export…": "Экспорт…",
        "Move to trash": "Переместить в корзину",
        "Move note": "Переместить заметку",
        "Bold / Italic / Underline / Strikethrough": "Жирный / Курсив / Подчёркнутый / Зачёркнутый",
        "Font size": "Размер шрифта",
        "Move checklist item ↑ / ↓": "Переместить пункт списка задач ↑ / ↓",
        "Indent list / checklist item": "Увеличить отступ пункта списка / списка задач",
        "Outdent list / checklist item": "Уменьшить отступ пункта списка / списка задач",
        "Exit code block": "Выйти из блока кода",
        "Keyboard shortcuts (this window)": "Сочетания клавиш (это окно)",
        "Close dialog / manager": "Закрыть диалог / менеджер",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Ctrl",
        "Shift": "Shift",
        "Enter": "Enter",
        "Click the note's header first": "Сначала щёлкните по заголовку заметки",
        "Makes it a sub-item of the one above": "Делает его подпунктом пункта выше",
        "Plain Ctrl+V keeps the source formatting": "Обычное Ctrl+V сохраняет исходное форматирование",
        "Starts a plain line below; plain Enter stays in the block": "Начинает обычную строку ниже; обычный Enter остаётся в блоке",
        'Turn these on or off in Settings.': 'Включите или отключите их в настройках.',
        'Global': "Глобальные",
        'Text & lists': 'Текст и списки',
        'Code': 'Код',
        'Windows': 'Окна',
        'These act on the note you are using right now.': 'Эти действия относятся к заметке, с которой вы сейчас работаете.',
        'These only do anything while "Enable code blocks" is on (Settings → Note).': 'Эти действия работают только при включённой опции «Включить блоки кода» (Настройки → Заметка).',
        'Image (.png)': 'Изображение (.png)',
        'PNG image (*.png)': 'Изображение PNG (*.png)',
    },

    "zh": {
        # ---- link to a missing file/folder ----
        "File not found": "未找到文件",
        "This file or folder no longer exists:": "此文件或文件夹已不存在：",

        'OK': '确定',
        'Cancel': '取消',

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "是",
        "No": "否",
        'Save': '保存',
        'Close': '关闭',
        'Apply': '应用',
        'Select': '选择',
        'Set': '设置',
        'Refresh': '刷新',
        'Copy': '复制',
        'New Note': '新建便签',
        'Show All': '显示全部',
        'Hide All': '隐藏全部',
        'Lock All': '全部锁定',
        'Unlock All': '全部解锁',
        'Notes Manager': '便签管理器',
        'Settings': '设置',
        'About': '关于',
        'Toggle theme': '切换主题',
        'Quit': '退出',
        'Note Options': '便签选项',
        'Toggle Toolbar': '显示/隐藏工具栏',
        'Lock / Unlock': '锁定 / 解锁',
        'Hide Note': '隐藏便签',

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "显示便签",
        "Pick a Colour": "选择颜色",
        "Export Notes": "导出便签",
        "Import Notes": "导入便签",
        "JSON Files (*.json)": "JSON 文件 (*.json)",
        'Always on Top': '始终置顶',
        'Favorite': '收藏',
        'Add to Favorites': '添加到收藏',
        'Remove from Favorites': '从收藏中移除',
        'Bold (Ctrl+B)': '粗体 (Ctrl+B)',
        'Italic (Ctrl+I)': '斜体 (Ctrl+I)',
        'Underline (Ctrl+U)': '下划线 (Ctrl+U)',
        'Strikethrough (Ctrl+S)': '删除线 (Ctrl+S)',
        'Bullet list': '项目符号列表',
        'Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder': '清单列表 — 按 Tab 缩进，拖动方框或按 Alt+↑/↓ 重新排序',
        'Checklist progress (done / total)': '清单进度（已完成 / 总数）',
        'Increase font size': '增大字号',
        'Decrease font size': '减小字号',
        'Text Colour': '文字颜色',
        'Default colour': '默认颜色',
        'Font family': '字体',
        'Click to set exact size': '点击设置精确大小',
        'Click to open colour picker': '点击打开颜色选择器',
        'Write your note here…': '在此处输入便签内容…',
        'More fonts…': '更多字体…',
        'Change Colour…': '更改颜色…',
        'Copy Note': '复制便签',
        'Rename…': '重命名…',
        'Rename': '重命名',
        'Paste as plain text': '粘贴为纯文本',
        'Move to Trash': '移到回收站',
        'Custom colour:': '自定义颜色：',

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "黄色",
        "Pink": "粉色",
        "Blue": "蓝色",
        "Green": "绿色",
        "Orange": "橙色",
        "Purple": "紫色",
        "Peach": "蜜桃色",
        "Cyan": "青色",
        "Charcoal": "炭黑色",
        "Graphite": "石墨色",
        "Slate": "石板灰",
        "Teal": "蓝绿色",
        "Forest": "森林绿",
        "Wine": "酒红色",
        "Plum": "梅子色",
        "Umber": "棕褐色",
        '●  Disc': '●  圆点',
        '▪  Square': '▪  方块',
        '1.  Decimal': '1.  数字',
        'a.  Lower alpha': 'a.  小写字母',
        'i.  Lower roman': 'i.  小写罗马数字',
        '✕  Remove list': '✕  移除列表',
        'Rename note': '重命名便签',
        'Note name:': '便签名称：',
        'Leave empty to use the automatic name (first line of the note).': '留空则使用自动名称（便签的第一行）。',
        'Untitled': '无标题',
        'Reminder': '提醒',
        'Set reminder…': '设置提醒…',
        'Reminder: ': '提醒：',
        'Reminder: {} — change…': '提醒：{} — 更改…',
        'Current: ': '当前：',
        'Quick options:': '快捷选项：',
        'Or a specific date and time:': '或指定日期和时间：',
        'Date': '日期',
        'Time': '时间',
        'In 10 min': '10 分钟后',
        'In 30 min': '30 分钟后',
        'In 1 hour': '1 小时后',
        'In 3 hours': '3 小时后',
        'In 8 hours': '8 小时后',
        'In 24 hours': '24 小时后',
        'Remove reminder': '移除提醒',
        'Export Note': '导出便签',
        'Export Failed': '导出失败',
        'Plain text (.txt)': '纯文本 (.txt)',
        'OpenDocument (.odt)': 'OpenDocument (.odt)',
        'PDF (.pdf)': 'PDF (.pdf)',
        'Text files (*.txt)': '文本文件 (*.txt)',
        'OpenDocument (*.odt)': 'OpenDocument (*.odt)',
        'PDF (*.pdf)': 'PDF (*.pdf)',
        '(empty note)': '(空便签)',
        'Restore All': '全部恢复',
        'Delete All': '全部删除',
        'Search notes…': '搜索便签…',
        'Search notes': '搜索便签',
        'Search Notes…': '搜索便签…',
        'No matching notes': '没有匹配的便签',
        'Global shortcut for searching notes': '搜索便签的全局快捷键',
        'Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.': '在任意位置按 {} 即可打开搜索面板。可在 GNOME 设置 → 键盘 → 自定义快捷键中重新绑定。',
        'Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.': '注册一个 GNOME 快捷键（{}），可在任意位置打开搜索框查找便签。',
        'Restore': '恢复',

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "活动：{} · 已归档：{} · 回收站：{}",
        "Matches: {}": "匹配：{}",
        "Notes exported: {}\nSaved to:\n{}": "已导出便签：{}\n保存到：\n{}",
        'A file named "{}" already exists. Replace it?': "名为“{}”的文件已存在。要替换它吗？",
        "Notes imported: {}": "已导入便签：{}",
        "Could not be imported: {}": "无法导入：{}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "已恢复：{}。未恢复：{}——已达到活动上限（{}）。",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "永久删除回收站中的所有便签（{}）？\n此操作无法撤销。",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "活动便签：{}。导出文件中的便签：{}。\n\n最多还能导入 {} 条。是否导入这些并跳过其余部分？",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "“{name}”中无法打开的便签：{count}。它们已原样保留在文件中，没有丢失任何内容。",
        'Delete permanently': '永久删除',
        'Active': '活动',
        'Archive': '归档',

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "归档便签",
        'Trash': '回收站',
        'Active ({})': '活动 ({})',
        'Active ({}/{})': '活动 ({}/{})',
        'Archive ({})': '归档 ({})',
        'Archive ({}/{})': '归档 ({}/{})',
        'Trash ({})': '回收站 ({})',
        'Trash ({}/{})': '回收站 ({}/{})',
        'Archive Full': '归档已满',
        'Active Full': '活动已满',
        'Partly Restored': '部分已恢复',
        'Archive is full ({} notes).\nRemove something from the Archive first.': '归档已满（{} 条便签）。\n请先从归档中移除一些内容。',
        'You already have {} active notes — the maximum.\nArchive or delete one first.': '你已经有 {} 条活动便签——已达上限。\n请先归档或删除一条。',
        'You already have {} active notes — the maximum.': '你已经有 {} 条活动便签——已达上限。',
        'Start automatically on login': '登录时自动启动',
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "无法更新 ~/.config/autostart/ 中的自动启动项。请检查该文件夹是否可写。",
        'Creates an autostart entry in ~/.config/autostart/': '在 ~/.config/autostart/ 中创建自动启动项',
        'Requires GNOME (gsettings). Bind a shortcut manually instead.': '需要 GNOME（gsettings）。请改为手动绑定快捷键。',
        'Global shortcut for new note': '新建便签的全局快捷键',
        'Global shortcut for new note from clipboard': '从剪贴板新建便签的全局快捷键',
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "此快捷键未指定按键。请在 GNOME 设置 → 键盘 → 自定义快捷键中设置。",
        'Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.': '在任意位置按 {} 即可新建便签。可在 GNOME 设置 → 键盘 → 自定义快捷键中重新绑定。',
        'Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.': '在任意位置按 {} 即可从剪贴板内容新建便签。可在 GNOME 设置 → 键盘 → 自定义快捷键中重新绑定。',
        'Registers a GNOME shortcut ({}) to create a new note.': '注册一个 GNOME 快捷键（{}）用于新建便签。',
        'Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.': '注册一个 GNOME 快捷键（{}），用于创建预填剪贴板内容的便签。',
        'UI Scale': '界面缩放',
        'Scales the whole interface, text and icons (100%–200%).': '缩放整个界面、文字和图标（100%–200%）。',
        'Restart Sticky Notes to apply the new scale.': '重启 Sticky Notes 以应用新的缩放比例。',
        'Restart now': '立即重启',
        'Default font size': '默认字号',
        'Choose Font': '选择字体',
        'Search fonts…': '搜索字体…',
        'Apply to New Notes': '应用到新便签',
        'Note': '便签',
        'Default size for new notes': '新便签的默认大小',
        'Width': '宽度',
        'Height': '高度',
        'Background opacity': '背景不透明度',
        'Makes the note paper see-through; text stays sharp. Applies to all current and future notes.': '使便签纸张变得透明；文字仍保持清晰。适用于所有当前及以后的便签。',
        'Auto backup every': '自动备份间隔',
        '15 minutes': '15 分钟',
        '30 minutes': '30 分钟',
        '1 hour': '1 小时',
        '2 hours': '2 小时',
        '4 hours': '4 小时',
        '8 hours': '8 小时',
        '12 hours': '12 小时',
        '24 hours': '24 小时',
        'Disabled': '已关闭',  # backup interval off (K-116)
        'Backup Now': '立即备份',
        'Last backup: {}': '上次备份：{}',
        'No backup yet': '尚无备份',
        'Restore from Backup': '从备份恢复',
        'Notes recovery': '便签恢复',
        'Some data files could not be read.': '部分数据文件无法读取。',
        'Saving failed': '保存失败',
        'Your latest changes could not be saved. Close Sticky Notes anyway?': '你最近的更改无法保存。仍要关闭 Sticky Notes 吗？',
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': '如果继续，这些更改将会丢失。请释放磁盘空间或检查文件夹是否可写，然后重试。',
        'Your changes could not be saved to "{name}".': '无法将你的更改保存到“{name}”。',
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': '请检查磁盘是否已满，以及该文件夹是否可写。Sticky Notes 会继续尝试；在成功之前，你最近的更改只存在于打开的便签中，所以请不要退出应用。',
        'Backup failed': '备份失败',
        'A backup could not be created in the "{name}" folder.': '无法在“{name}”文件夹中创建备份。',
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': '便签本身已保存，但缺少这个还原点。请检查磁盘是否已满，以及该文件夹是否可写入。',
        '"{name}" could not be read and no valid backup was found.': "“{name}”无法读取，且未找到有效备份。",
        'The damaged file was kept as "{kept}".': "损坏的文件已保留为“{kept}”。",
        'The damaged file was kept as "{kept}" so no data was overwritten.': "损坏的文件已保留为“{kept}”，因此没有数据被覆盖。",
        'EXPORT / IMPORT': '导出 / 导入',
        'Export to JSON…': '导出为 JSON…',
        'Import from JSON…': '从 JSON 导入…',
        'Language': '语言',
        'Language changes apply after restart.': '语言更改将在重启后生效。',
        'General': '常规',
        'Backup': '备份',
        'Snapping && Tray': '吸附 && 托盘',
        'Tray': '托盘',
        'Snap to grid': '吸附到网格',
        'Snap to other notes': '吸附到其他便签',
        'Snap size to grid': '尺寸吸附到网格',
        'Grid size': '网格大小',
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.": '释放便签或完成调整大小时会发生吸附。“吸附到网格”和“尺寸吸附到网格”会将便签的位置和大小对齐到隐形网格；“吸附到其他便签”会将边缘与附近的便签对齐。上方的网格大小用于设置间距。',
        'About Sticky Notes': '关于 Sticky Notes',
        'Version {}': '版本 {}',
        'A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6':
            '一款适用于 Ubuntu 桌面的\n轻量级便签应用。\n\n使用 Python 和 PyQt6 构建',
        'View on GitHub': '在 GitHub 上查看',
        'Made by Nikola Javorina': '作者：Nikola Javorina',
        'For the sharpest result, keep system scaling at 100% and use this.': '为获得最清晰的效果，请将系统缩放保持为 100% 并使用此选项。',
        'Buy me a coffee': '请我喝杯咖啡',
        'Limit Reached': '已达上限',
        'Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.': '已达到最多 {} 条活动便签的上限。\n请先归档或将部分便签移至回收站，再创建新便签。',
        'Export Complete': '导出完成',
        'Export All': '导出全部',
        'Export': '导出',
        'There are no archived notes to export.': '没有可导出的归档便签。',
        'Export all archived notes to a JSON file.': '将所有归档便签导出为 JSON 文件。',
        "Export writes a portable JSON file of your ACTIVE notes (to move to another computer or re-import). Import always brings notes in as active. To export archived notes, use \"Export All\" in the Manager's Archive tab.": '导出会为你的活动便签生成一个可移植的 JSON 文件（用于转移到其他电脑或重新导入）。导入时始终会将便签作为活动便签导入。要导出归档便签，请使用管理器归档标签页中的“导出全部”。',
        'Import Complete': '导入完成',
        'Import Failed': '导入失败',
        'Import — Limit Reached': '导入 — 已达上限',
        'Could not read export file:\n{}': '无法读取导出文件：\n{}',
        'You already have {} active notes — the maximum.\nMove some notes to Trash before importing.': '你已经有 {} 条活动便签——已达上限。\n请先将部分便签移至回收站，再导入。',
        'Sticky Notes — Reminder': 'Sticky Notes — 提醒',
        'Snooze 10 min': '延迟 10 分钟',
        'Adjust text & icon colour to note background': '根据便签背景调整文字和图标颜色',
        'Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.': '深色便签会自动获得浅色图标和文字。关闭此选项可保留经典的深色墨迹。',
        'Auto-hide toolbar and header until you hover the note': '自动隐藏工具栏和标题栏，直到鼠标悬停在便签上',
        'Note border': '便签边框',
        'Off': '关闭',
        'Always': '始终',
        'Auto (light notes only)': '自动（仅浅色便签）',
        'Auto shows a border only on light notes, where it helps them stand out from a light background.': '自动模式仅在浅色便签上显示边框，帮助它们从浅色背景中凸显出来。',
        "Notes show only their text at rest; hover the top of a note to bring the controls back. A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. Double-click a note's header to keep its controls open while you edit it; double-click again to hand that note back to auto-hide.": '便签在静止状态下只显示文字；将鼠标悬停在便签顶部即可唤出控件。单击标题栏可让控件保持显示，并可用方向键微调便签位置；点击其他位置会再次隐藏控件。双击便签的标题栏可在编辑时保持控件常开；再次双击可让该便签恢复自动隐藏。',
        'Code block': '代码块',
        'Inline code': '行内代码',
        'Enable code blocks': '启用代码块',
        'Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.': '在工具栏中添加代码块 { } 和行内代码按钮，并启用相应快捷键（Ctrl+M 用于行内代码，Ctrl+Shift+M 用于代码块）。小众功能——默认关闭。',
        'Appearance': '外观',
        'Window theme': '窗口主题',
        'Theme': '主题',
        'Light': '浅色',
        'Dark': '深色',
        'Auto': '自动',
        'Dark from': '深色开始于',
        'until': '至',
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.": '自动模式会在这段时间内切换为深色主题；主题会在每个边界时间的一分钟内变化。此后托盘的“切换主题”仅在下一个边界前有效。',
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.": '设置应用窗口、菜单和便签的外观。切换到深色主题时，没有自定义深色的便签会使用默认深色；每张便签会分别保存浅色和深色两种颜色，因此切换回来会恢复浅色。便签和主窗口会立即变色；少数辅助窗口（关于、快捷键列表）会在下次打开时更新——无需重启。',
        'Scroll the tray icon to bring notes to front': '在托盘图标上滚动以将便签置于最前',
        'Scroll up on the tray icon to raise your visible notes above other windows. Pinned notes are unaffected.': '在托盘图标上向上滚动，可将可见便签提升到其他窗口之上。置顶便签不受影响。',
        'Backups': '备份',
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': '备份会将你所有便签（活动、归档和回收站）的副本保存在本机的 backups 文件夹中。“立即备份”、自动备份间隔和每日自动备份每次都会新增一个还原点；如果没有任何更改，自动备份会被跳过。保留最近 5 个，另外保留最近 5 天中每天的最后一个。“从备份恢复…”可让你选择要还原到哪一个（这会覆盖当前便签）。',
        'Restore from Backup…': '从备份恢复…',
        'Restore your notes from an earlier backup': '从较早的备份恢复便签',
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            '最近的 5 个备份，以及最近 5 天中每天的最后一个备份。恢复会覆盖当前便签且无法撤销——如果想保留当前便签，请先点击“立即备份”。',
        'No backups yet.': '尚无备份。',
        '(latest)': '(最新)',
        'Restore selected': '恢复所选',
        'Replace your current notes with the backup from {}?\n\nThis overwrites your current notes and cannot be undone. Use "Backup Now" first if you want to keep them.': '要用来自 {} 的备份替换当前便签吗？\n\n此操作会覆盖当前便签且无法撤销。如果想保留当前便签，请先使用“立即备份”。',
        'Restore complete': '恢复完成',
        'Restore failed': '恢复失败',
        'Your notes were restored from the selected backup.': '你的便签已从所选备份中恢复。',
        'That backup could not be restored.': '无法恢复该备份。',
        '"{name}" could not be read and was restored from the backup of {when}.': "“{name}”无法读取，已从 {when} 的备份中恢复。",
        'Keyboard shortcuts…': '键盘快捷键…',
        'Keyboard shortcuts': '键盘快捷键',

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "新建便签",
        "New note from clipboard": "从剪贴板新建便签",
        "Always on top": "始终置顶",
        "Lock / unlock": "锁定 / 解锁",
        "Duplicate": "创建副本",
        "Export…": "导出…",
        "Move to trash": "移到回收站",
        "Move note": "移动便签",
        "Bold / Italic / Underline / Strikethrough": "粗体 / 斜体 / 下划线 / 删除线",
        "Font size": "字号",
        "Move checklist item ↑ / ↓": "移动清单项 ↑ / ↓",
        "Indent list / checklist item": "缩进列表 / 清单项",
        "Outdent list / checklist item": "取消缩进列表 / 清单项",
        "Exit code block": "退出代码块",
        "Keyboard shortcuts (this window)": "键盘快捷键（本窗口）",
        "Close dialog / manager": "关闭对话框 / 管理器",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Ctrl",
        "Shift": "Shift",
        "Enter": "Enter",
        "Click the note's header first": "请先点击便签标题栏",
        "Makes it a sub-item of the one above": "使其成为上一项的子项",
        "Plain Ctrl+V keeps the source formatting": "普通 Ctrl+V 会保留原格式",
        "Starts a plain line below; plain Enter stays in the block": "在下方开始普通行；普通 Enter 仍留在代码块中",
        'Turn these on or off in Settings.': '可在设置中开启或关闭这些功能。',
        'Global': '全局',
        'Text & lists': '文本与列表',
        'Code': '代码',
        'Windows': '窗口',
        'These act on the note you are using right now.': '这些操作作用于你当前正在使用的便签。',
        'These only do anything while "Enable code blocks" is on (Settings → Note).': '这些操作仅在开启“启用代码块”时才有效（设置 → 便签）。',
        'Image (.png)': "图片 (.png)",
        'PNG image (*.png)': 'PNG 图片 (*.png)',
    },
    "pt": {
        # ---- link to a missing file/folder ----
        "File not found": "Arquivo não encontrado",
        "This file or folder no longer exists:": "Este arquivo ou pasta não existe mais:",

        # ---- generic actions / buttons ----
        "OK": "OK",
        "Cancel": "Cancelar",

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "Sim",
        "No": "Não",
        "Save": "Salvar",
        "Close": "Fechar",
        "Apply": "Aplicar",
        "Select": "Selecionar",
        "Set": "Definir",
        "Refresh": "Atualizar",
        "Copy": "Copiar",

        # ---- tray menu ----
        "New Note": "Nova nota",
        "Show All": "Mostrar todas",
        "Hide All": "Ocultar todas",
        "Lock All": "Bloquear todas",
        "Unlock All": "Desbloquear todas",
        "Notes Manager": "Gerenciador de notas",
        "Settings": "Configurações",
        "About": "Sobre",
        "Toggle theme": "Alternar tema",
        "Quit": "Sair",

        # ---- note header / toolbar ----
        "Note Options": "Opções da nota",
        "Toggle Toolbar": "Mostrar/ocultar barra de ferramentas",
        "Lock / Unlock": "Bloquear / desbloquear",
        "Hide Note": "Ocultar nota",

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "Mostrar nota",
        "Pick a Colour": "Escolher uma cor",
        "Export Notes": "Exportar notas",
        "Import Notes": "Importar notas",
        "JSON Files (*.json)": "Arquivos JSON (*.json)",
        "Always on Top": "Sempre no topo",
        "Favorite": "Favorito",
        "Add to Favorites": "Adicionar aos favoritos",
        "Remove from Favorites": "Remover dos favoritos",
        "Bold (Ctrl+B)": "Negrito (Ctrl+B)",
        "Italic (Ctrl+I)": "Itálico (Ctrl+I)",
        "Underline (Ctrl+U)": "Sublinhado (Ctrl+U)",
        "Strikethrough (Ctrl+S)": "Tachado (Ctrl+S)",
        "Bullet list": "Lista com marcadores",
        "Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder":
            "Lista de tarefas — Tab para recuar, arraste uma caixa ou Alt+↑/↓ para reordenar",
        "Checklist progress (done / total)": "Progresso da lista (concluído / total)",
        "Increase font size": "Aumentar tamanho da fonte",
        "Decrease font size": "Diminuir tamanho da fonte",
        "Text Colour": "Cor do texto",
        "Default colour": "Cor padrão",
        "Font family": "Tipo de fonte",
        "Click to set exact size": "Clique para definir o tamanho exato",
        "Click to open colour picker": "Clique para abrir o seletor de cores",
        "Write your note here…": "Escreva sua nota aqui…",
        "More fonts…": "Mais fontes…",

        # ---- note context menu ----
        "Change Colour…": "Mudar cor…",
        "Copy Note": "Copiar nota",
        "Rename…": "Renomear…",
        "Rename": "Renomear",
        "Paste as plain text": "Colar como texto simples",
        "Move to Trash": "Mover para a lixeira",
        "Custom colour:": "Cor personalizada:",

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "Amarelo",
        "Pink": "Rosa",
        "Blue": "Azul",
        "Green": "Verde",
        "Orange": "Laranja",
        "Purple": "Roxo",
        "Peach": "Pêssego",
        "Cyan": "Ciano",
        "Charcoal": "Carvão",
        "Graphite": "Grafite",
        "Slate": "Ardósia",
        "Teal": "Azul-petróleo",
        "Forest": "Verde-floresta",
        "Wine": "Vinho",
        "Plum": "Ameixa",
        "Umber": "Terra de sombra",

        # ---- list styles (glyph kept) ----
        "●  Disc": "●  Círculo",
        "▪  Square": "▪  Quadrado",
        "1.  Decimal": "1.  Números",
        "a.  Lower alpha": "a.  Letras minúsculas",
        "i.  Lower roman": "i.  Romanos minúsculos",
        "✕  Remove list": "✕  Remover lista",

        # ---- rename dialog ----
        "Rename note": "Renomear nota",
        "Note name:": "Nome da nota:",
        "Leave empty to use the automatic name (first line of the note).":
            "Deixe em branco para usar o nome automático (primeira linha da nota).",
        "Untitled": "Sem título",

        # ---- reminder dialog ----
        "Reminder": "Lembrete",
        "Set reminder…": "Definir lembrete…",
        "Reminder: ": "Lembrete: ",
        "Reminder: {} — change…": "Lembrete: {} — alterar…",
        "Current: ": "Atual: ",
        "Quick options:": "Opções rápidas:",
        "Or a specific date and time:": "Ou uma data e horário específicos:",
        "Date": "Data",
        "Time": "Hora",
        "In 10 min": "Em 10 min",
        "In 30 min": "Em 30 min",
        "In 1 hour": "Em 1 hora",
        "In 3 hours": "Em 3 horas",
        "In 8 hours": "Em 8 horas",
        "In 24 hours": "Em 24 horas",
        "Remove reminder": "Remover lembrete",

        # ---- export ----
        "Export Note": "Exportar nota",
        "Export Failed": "Falha na exportação",
        "Plain text (.txt)": "Texto simples (.txt)",
        "OpenDocument (.odt)": "OpenDocument (.odt)",
        "PDF (.pdf)": "PDF (.pdf)",
        "Text files (*.txt)": "Arquivos de texto (*.txt)",
        "OpenDocument (*.odt)": "OpenDocument (*.odt)",
        "PDF (*.pdf)": "PDF (*.pdf)",
        "(empty note)": "(nota vazia)",

        # ---- manager ----
        "Restore All": "Restaurar todas",
        "Delete All": "Excluir todas",
        "Search notes…": "Buscar notas…",
        "Search notes": "Buscar notas",
        "Search Notes…": "Buscar notas…",
        "No matching notes": "Nenhuma nota encontrada",
        "Global shortcut for searching notes": "Atalho global para buscar notas",
        "Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Pressione {} em qualquer lugar para abrir a busca. Altere o atalho em Configurações do GNOME → Teclado → Atalhos personalizados.",
        "Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.":
            "Registra um atalho do GNOME ({}) para abrir uma caixa de busca de notas de qualquer lugar.",
        "Restore": "Restaurar",

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "Ativas: {} · Arquivadas: {} · Lixeira: {}",
        "Matches: {}": "Correspondências: {}",
        "Notes exported: {}\nSaved to:\n{}": "Notas exportadas: {}\nSalvo em:\n{}",
        'A file named "{}" already exists. Replace it?': 'Já existe um arquivo chamado "{}". Substituí-lo?',
        "Notes imported: {}": "Notas importadas: {}",
        "Could not be imported: {}": "Não foi possível importar: {}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "Restauradas: {}. Não restauradas: {} — o limite de notas ativas ({}) foi atingido.",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "Excluir permanentemente todas as notas da lixeira ({})?\nIsso não pode ser desfeito.",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "Notas ativas: {}. Notas no arquivo de exportação: {}.\n\nSó é possível importar mais {}. Importar essas e ignorar o restante?",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "Notas em \"{name}\" que não puderam ser abertas: {count}. Elas foram mantidas sem alterações no arquivo, então nada foi perdido.",
        "Delete permanently": "Excluir permanentemente",
        "Active": "Ativas",
        "Archive": "Arquivo",

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "Arquivar nota",
        "Trash": "Lixeira",
        "Active ({})": "Ativas ({})",
        "Active ({}/{})": "Ativas ({}/{})",
        "Archive ({})": "Arquivo ({})",
        "Archive ({}/{})": "Arquivo ({}/{})",
        "Trash ({})": "Lixeira ({})",
        "Trash ({}/{})": "Lixeira ({}/{})",
        "Archive Full": "Arquivo cheio",
        "Active Full": "Ativas no limite",
        "Partly Restored": "Restaurado parcialmente",
        "Archive is full ({} notes).\nRemove something from the Archive first.":
            "O arquivo está cheio ({} notas).\nRemova algo do arquivo primeiro.",
        "You already have {} active notes — the maximum.\nArchive or delete one first.":
            "Você já tem {} notas ativas — o máximo.\nArquive ou exclua uma primeiro.",
        "You already have {} active notes — the maximum.":
            "Você já tem {} notas ativas — o máximo.",

        # ---- settings dialog ----
        "Start automatically on login": "Iniciar automaticamente ao entrar",
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "Não foi possível atualizar a entrada de inicialização automática em ~/.config/autostart/. Verifique se a pasta pode ser gravada.",
        "Creates an autostart entry in ~/.config/autostart/":
            "Cria uma entrada de inicialização automática em ~/.config/autostart/",
        "Requires GNOME (gsettings). Bind a shortcut manually instead.":
            "Requer GNOME (gsettings). Defina um atalho manualmente.",
        "Global shortcut for new note": "Atalho global para nova nota",
        "Global shortcut for new note from clipboard":
            "Atalho global para nota a partir da área de transferência",
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Este atalho não tem teclas atribuídas. Defina-as em Configurações do GNOME → Teclado → Atalhos personalizados.",
        "Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Pressione {} em qualquer lugar para criar uma nova nota. Altere o atalho em Configurações do GNOME → Teclado → Atalhos personalizados.",
        "Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Pressione {} em qualquer lugar para criar uma nota a partir da área de transferência. Altere o atalho em Configurações do GNOME → Teclado → Atalhos personalizados.",
        "Registers a GNOME shortcut ({}) to create a new note.":
            "Registra um atalho do GNOME ({}) para criar uma nova nota.",
        "Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.":
            "Registra um atalho do GNOME ({}) para criar uma nota preenchida com o conteúdo da área de transferência.",
        "UI Scale": "Escala da interface",
        "Scales the whole interface, text and icons (100%–200%).":
            "Redimensiona toda a interface, texto e ícones (100%–200%).",
        "Restart Sticky Notes to apply the new scale.":
            "Reinicie o Sticky Notes para aplicar a nova escala.",
        "Restart now": "Reiniciar agora",
        "Default font size": "Tamanho padrão da fonte",
        "Choose Font": "Escolher fonte",
        "Search fonts…": "Buscar fontes…",
        "Apply to New Notes": "Aplicar às novas notas",
        "Note": "Nota",
        "Default size for new notes": "Tamanho padrão das novas notas",
        "Width": "Largura",
        "Height": "Altura",
        "Background opacity": "Opacidade do fundo",
        "Makes the note paper see-through; text stays sharp. Applies to all current and future notes.":
            "Torna o papel da nota transparente; o texto permanece nítido. Aplica-se a todas as notas atuais e futuras.",
        "Auto backup every": "Cópia de segurança automática a cada",
        "15 minutes": "15 minutos",
        "30 minutes": "30 minutos",
        "1 hour": "1 hora",
        "2 hours": "2 horas",
        "4 hours": "4 horas",
        "8 hours": "8 horas",
        "12 hours": "12 horas",
        "24 hours": "24 horas",
        "Disabled": "Desativada",  # backup interval off (K-116)
        "Backup Now": "Fazer cópia agora",
        "Last backup: {}": "Última cópia: {}",
        "No backup yet": "Ainda não há cópia",
        "Restore from Backup": "Restaurar de uma cópia",
        "Notes recovery": "Recuperação de notas",
        "Some data files could not be read.": "Alguns arquivos de dados não puderam ser lidos.",
        'Saving failed': 'Falha ao salvar',
        'Your latest changes could not be saved. Close Sticky Notes anyway?': 'Não foi possível salvar suas últimas alterações. Fechar o Sticky Notes mesmo assim?',
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': 'Se continuar, essas alterações serão perdidas. Libere espaço em disco ou verifique se a pasta permite gravação e tente novamente.',
        'Your changes could not be saved to "{name}".': 'Não foi possível salvar suas alterações em "{name}".',
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': 'Verifique se o disco não está cheio e se a pasta permite gravação. O Sticky Notes continua tentando; até conseguir, suas últimas alterações existem apenas nas notas abertas, então não feche o aplicativo.',
        'Backup failed': 'Falha na cópia de segurança',
        'A backup could not be created in the "{name}" folder.': 'Não foi possível criar uma cópia de segurança na pasta "{name}".',
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': 'Suas notas em si estão salvas, mas este ponto de restauração está faltando. Verifique se o disco não está cheio e se é possível gravar na pasta.',
        '"{name}" could not be read and no valid backup was found.':
            "\"{name}\" não pôde ser lido e nenhuma cópia de segurança válida foi encontrada.",
        'The damaged file was kept as "{kept}".': 'O arquivo danificado foi mantido como "{kept}".',
        'The damaged file was kept as "{kept}" so no data was overwritten.':
            'O arquivo danificado foi mantido como "{kept}" para que nenhum dado fosse sobrescrito.',
        "EXPORT / IMPORT": "EXPORTAR / IMPORTAR",
        "Export to JSON…": "Exportar para JSON…",
        "Import from JSON…": "Importar de JSON…",
        "Language": "Idioma",
        "Language changes apply after restart.":
            "As alterações de idioma se aplicam após reiniciar.",
        # settings tab labels
        "General": "Geral",
        "Backup": "Cópia de segurança",
        # snapping
        "Snapping && Tray": "Alinhamento && bandeja",
        "Tray": "Bandeja",
        "Snap to grid": "Alinhar à grade",
        "Snap to other notes": "Alinhar a outras notas",
        "Snap size to grid": "Alinhar tamanho à grade",
        "Grid size": "Tamanho da grade",
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.":
            "As notas se alinham ao soltá-las ou ao terminar de redimensioná-las. Alinhar à grade e alinhar tamanho à grade ajustam a posição e o tamanho da nota a uma grade invisível; alinhar a outras notas alinha as bordas com notas próximas. O tamanho da grade acima define o espaçamento.",

        # ---- about dialog ----
        "About Sticky Notes": "Sobre o Sticky Notes",
        "Version {}": "Versão {}",
        "A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6":
            "Um aplicativo leve de notas adesivas\npara o desktop Ubuntu.\n\nDesenvolvido com Python e PyQt6",
        "View on GitHub": "Ver no GitHub",
        "Made by Nikola Javorina": "Feito por Nikola Javorina",
        "For the sharpest result, keep system scaling at 100% and use this.": "Para máxima nitidez, mantenha o dimensionamento do sistema em 100% e use isto.",
        "Buy me a coffee": "Pague-me um café",

        # ---- message boxes ----
        "Limit Reached": "Limite atingido",
        "Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.":
            "Máximo de {} notas ativas atingido.\nArquive ou mova algumas notas para a lixeira antes de criar novas.",
        "Export Complete": "Exportação concluída",
        "Export All": "Exportar todas",
        "Export": "Exportar",
        "There are no archived notes to export.": "Não há notas arquivadas para exportar.",
        "Export all archived notes to a JSON file.":
            "Exporta todas as notas arquivadas para um arquivo JSON.",
        "Export writes a portable JSON file of your ACTIVE notes (to move to another computer or re-import). Import always brings notes in as active. To export archived notes, use \"Export All\" in the Manager's Archive tab.":
            "A exportação grava um arquivo JSON portátil das suas notas ATIVAS (para mover para outro computador ou reimportar). A importação sempre traz as notas como ativas. Para exportar notas arquivadas, use \"Exportar todas\" na aba Arquivo do Gerenciador.",
        "Import Complete": "Importação concluída",
        "Import Failed": "Falha na importação",
        "Import — Limit Reached": "Importação — limite atingido",
        "Could not read export file:\n{}": "Não foi possível ler o arquivo de exportação:\n{}",
        "You already have {} active notes — the maximum.\nMove some notes to Trash before importing.":
            "Você já tem {} notas ativas — o máximo.\nMova algumas notas para a lixeira antes de importar.",

        # ---- notifications ----
        "Sticky Notes — Reminder": "Sticky Notes — Lembrete",
        "Snooze 10 min": "Adiar 10 min",

        # ---- settings: Note tab (auto-contrast + clean mode) ----
        "Adjust text & icon colour to note background":
            "Ajustar cor do texto e dos ícones ao fundo da nota",
        "Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.":
            "Notas escuras recebem ícones e texto claros automaticamente. Desative para manter a tinta escura clássica.",
        "Auto-hide toolbar and header until you hover the note":
            "Ocultar automaticamente a barra de ferramentas e o cabeçalho até passar o mouse sobre a nota",
        "Note border": "Borda da nota",
        "Off": "Desativada",
        "Always": "Sempre",
        "Auto (light notes only)": "Automático (apenas notas claras)",
        "Auto shows a border only on light notes, where it helps them stand out from a light background.":
            "O modo automático mostra a borda apenas em notas claras, onde ajuda a destacá-las de um fundo claro.",
        "Notes show only their text at rest; hover the top of a note to bring the controls back. A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. Double-click a note's header to keep its controls open while you edit it; double-click again to hand that note back to auto-hide.":
            "Em repouso, as notas mostram apenas o texto; passe o mouse sobre o topo da nota para trazer os controles de volta. Um único clique no cabeçalho mantém os controles visíveis e permite mover a nota com as teclas de seta; clicar em outro lugar os oculta novamente. Duplo clique no cabeçalho de uma nota mantém seus controles abertos enquanto você a edita; duplo clique novamente devolve a nota ao modo de ocultação automática.",
        "Code block": "Bloco de código",
        "Inline code": "Código em linha",
        "Enable code blocks": "Ativar blocos de código",
        "Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.":
            "Adiciona os botões de bloco de código { } e código em linha à barra de ferramentas e ativa seus atalhos (Ctrl+M para código em linha, Ctrl+Shift+M para bloco de código). Recurso específico — desativado por padrão.",

        # ---- settings: appearance (theme) ----
        "Appearance": "Aparência",
        "Window theme": "Tema da janela",
        "Theme": "Tema",
        "Light": "Claro",
        "Dark": "Escuro",
        "Auto": "Automático",
        "Dark from": "Escuro a partir das",
        "until": "até",
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.":
            "O modo automático muda para escuro entre esses horários; o tema muda em até um minuto de cada limite. O alternar tema da bandeja então dura apenas até o próximo limite.",
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.":
            "Define a aparência das janelas, menus e notas do aplicativo. Mudar para escuro dá a cada nota sem cor escura própria uma cor escura padrão; cada nota mantém cores separadas para claro e escuro, então voltar restaura a clara. As notas e as janelas principais mudam de cor instantaneamente; algumas janelas auxiliares (Sobre, lista de atalhos) são atualizadas na próxima vez que você as abrir — sem necessidade de reiniciar.",

        # ---- settings: tray scroll ----
        "Scroll the tray icon to bring notes to front":
            "Role o ícone da bandeja para trazer as notas para frente",
        "Scroll up on the tray icon to raise your visible notes above other windows. Pinned notes are unaffected.":
            "Role para cima no ícone da bandeja para elevar suas notas visíveis acima de outras janelas. Notas fixadas não são afetadas.",

        # ---- settings: Backup tab + restore dialogs ----
        "Backups": "Cópias de segurança",
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': 'As cópias de segurança salvam cópias de TODAS as suas notas (ativas, arquivadas e na lixeira) em uma pasta backups neste computador. "Fazer cópia agora", o intervalo de cópia automática e a cópia automática diária adicionam um novo ponto de restauração; uma cópia automática é ignorada quando nada mudou. São mantidas as 5 mais recentes e, além delas, a última de cada um dos 5 dias mais recentes. "Restaurar de uma cópia…" permite escolher para qual voltar (isso sobrescreve suas notas atuais).',
        "Restore from Backup…": "Restaurar de uma cópia…",
        "Restore your notes from an earlier backup":
            "Restaure suas notas a partir de uma cópia anterior",
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            'As 5 cópias de segurança mais recentes e, além delas, a última de cada um dos 5 dias mais recentes. Restaurar sobrescreve suas notas atuais e não pode ser desfeito — pressione "Fazer cópia agora" primeiro se quiser mantê-las.',
        "No backups yet.": "Ainda não há cópias de segurança.",
        "(latest)": "(mais recente)",
        "Restore selected": "Restaurar selecionada",
        'Replace your current notes with the backup from {}?\n\nThis overwrites your current notes and cannot be undone. Use "Backup Now" first if you want to keep them.':
            'Substituir suas notas atuais pela cópia de segurança de {}?\n\nIsso sobrescreve suas notas atuais e não pode ser desfeito. Use "Fazer cópia agora" primeiro se quiser mantê-las.',
        "Restore complete": "Restauração concluída",
        "Restore failed": "Falha na restauração",
        "Your notes were restored from the selected backup.":
            "Suas notas foram restauradas a partir da cópia de segurança selecionada.",
        "That backup could not be restored.": "Não foi possível restaurar essa cópia de segurança.",
        '"{name}" could not be read and was restored from the backup of {when}.':
            "\"{name}\" não pôde ser lido e foi restaurado a partir da cópia de segurança de {when}.",

        # ---- keyboard shortcuts (tray + cheat-sheet) ----
        "Keyboard shortcuts…": "Atalhos de teclado…",
        "Keyboard shortcuts": "Atalhos de teclado",

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "Nova nota",
        "New note from clipboard": "Nova nota da área de transferência",
        "Always on top": "Sempre no topo",
        "Lock / unlock": "Bloquear / desbloquear",
        "Duplicate": "Duplicar",
        "Export…": "Exportar…",
        "Move to trash": "Mover para a lixeira",
        "Move note": "Mover a nota",
        "Bold / Italic / Underline / Strikethrough": "Negrito / Itálico / Sublinhado / Tachado",
        "Font size": "Tamanho da fonte",
        "Move checklist item ↑ / ↓": "Mover item da lista de tarefas ↑ / ↓",
        "Indent list / checklist item": "Recuar item da lista / lista de tarefas",
        "Outdent list / checklist item": "Remover recuo do item da lista / lista de tarefas",
        "Exit code block": "Sair do bloco de código",
        "Keyboard shortcuts (this window)": "Atalhos de teclado (esta janela)",
        "Close dialog / manager": "Fechar diálogo / gerenciador",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Ctrl",
        "Shift": "Shift",
        "Enter": "Enter",
        "Click the note's header first": "Clique primeiro no cabeçalho da nota",
        "Makes it a sub-item of the one above": "Torna-o um subitem do item acima",
        "Plain Ctrl+V keeps the source formatting": "Ctrl+V normal mantém a formatação de origem",
        "Starts a plain line below; plain Enter stays in the block": "Inicia uma linha normal abaixo; Enter normal permanece no bloco",
        "Turn these on or off in Settings.": "Ative ou desative isso nas Configurações.",
        # ---- cheat-sheet tabs + section notes (translated via tr(title), so the
        # AST scan in test_i18n_hr_complete can't see them — that test checks the
        # shortcuts catalog explicitly instead) ----
        "Global": "Global",
        "Text & lists": "Texto e listas",
        "Code": "Código",
        "Windows": "Janelas",
        "These act on the note you are using right now.":
            "Eles agem sobre a nota que você está usando agora.",
        'These only do anything while "Enable code blocks" is on (Settings → Note).':
            'Eles só têm efeito enquanto "Ativar blocos de código" estiver ativado (Configurações → Nota).',

        # ---- export: PNG ----
        "Image (.png)": "Imagem (.png)",
        "PNG image (*.png)": "Imagem PNG (*.png)",
    },
    "it": {
        # ---- link to a missing file/folder ----
        "File not found": "File non trovato",
        "This file or folder no longer exists:": "Questo file o cartella non esiste più:",

        # ---- generic actions / buttons ----
        "OK": "OK",
        "Cancel": "Annulla",

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "Sì",
        "No": "No",
        "Save": "Salva",
        "Close": "Chiudi",
        "Apply": "Applica",
        "Select": "Seleziona",
        "Set": "Imposta",
        "Refresh": "Aggiorna",
        "Copy": "Copia",

        # ---- tray menu ----
        "New Note": "Nuova nota",
        "Show All": "Mostra tutte",
        "Hide All": "Nascondi tutte",
        "Lock All": "Blocca tutte",
        "Unlock All": "Sblocca tutte",
        "Notes Manager": "Gestione note",
        "Settings": "Impostazioni",
        "About": "Informazioni",
        "Toggle theme": "Cambia tema",
        "Quit": "Esci",

        # ---- note header / toolbar ----
        "Note Options": "Opzioni nota",
        "Toggle Toolbar": "Mostra/nascondi barra degli strumenti",
        "Lock / Unlock": "Blocca / sblocca",
        "Hide Note": "Nascondi nota",

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "Mostra nota",
        "Pick a Colour": "Scegli un colore",
        "Export Notes": "Esporta note",
        "Import Notes": "Importa note",
        "JSON Files (*.json)": "File JSON (*.json)",
        "Always on Top": "Sempre in primo piano",
        "Favorite": "Preferita",
        "Add to Favorites": "Aggiungi ai preferiti",
        "Remove from Favorites": "Rimuovi dai preferiti",
        "Bold (Ctrl+B)": "Grassetto (Ctrl+B)",
        "Italic (Ctrl+I)": "Corsivo (Ctrl+I)",
        "Underline (Ctrl+U)": "Sottolineato (Ctrl+U)",
        "Strikethrough (Ctrl+S)": "Barrato (Ctrl+S)",
        "Bullet list": "Elenco puntato",
        "Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder":
            "Lista di controllo — Tab per rientrare, trascina una casella oppure Alt+↑/↓ per riordinare",
        "Checklist progress (done / total)": "Avanzamento lista (fatte / totali)",
        "Increase font size": "Aumenta dimensione carattere",
        "Decrease font size": "Riduci dimensione carattere",
        "Text Colour": "Colore testo",
        "Default colour": "Colore predefinito",
        "Font family": "Tipo di carattere",
        "Click to set exact size": "Clicca per impostare la dimensione esatta",
        "Click to open colour picker": "Clicca per aprire il selettore colori",
        "Write your note here…": "Scrivi qui la tua nota…",
        "More fonts…": "Altri caratteri…",

        # ---- note context menu ----
        "Change Colour…": "Cambia colore…",
        "Copy Note": "Copia nota",
        "Rename…": "Rinomina…",
        "Rename": "Rinomina",          # Manager row menu (sits next to "Export")
        "Paste as plain text": "Incolla come testo semplice",
        "Move to Trash": "Sposta nel cestino",
        "Custom colour:": "Colore personalizzato:",

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "Giallo",
        "Pink": "Rosa",
        "Blue": "Azzurro",
        "Green": "Verde",
        "Orange": "Arancione",
        "Purple": "Viola",
        "Peach": "Pesca",
        "Cyan": "Ciano",
        "Charcoal": "Antracite",
        "Graphite": "Grafite",
        "Slate": "Ardesia",
        "Teal": "Ottanio",
        "Forest": "Verde foresta",
        "Wine": "Vinaccia",
        "Plum": "Prugna",
        "Umber": "Terra d'ombra",

        # ---- list styles (glyph kept) ----
        "●  Disc": "●  Cerchio",
        "▪  Square": "▪  Quadrato",
        "1.  Decimal": "1.  Numeri",
        "a.  Lower alpha": "a.  Lettere minuscole",
        "i.  Lower roman": "i.  Numeri romani minuscoli",
        "✕  Remove list": "✕  Rimuovi elenco",

        # ---- rename dialog ----
        "Rename note": "Rinomina nota",
        "Note name:": "Nome nota:",
        "Leave empty to use the automatic name (first line of the note).":
            "Lascia vuoto per usare il nome automatico (prima riga della nota).",
        "Untitled": "Senza titolo",

        # ---- reminder dialog ----
        "Reminder": "Promemoria",
        "Set reminder…": "Imposta promemoria…",
        "Reminder: ": "Promemoria: ",
        "Reminder: {} — change…": "Promemoria: {} — modifica…",
        "Current: ": "Attuale: ",
        "Quick options:": "Opzioni rapide:",
        "Or a specific date and time:": "Oppure una data e ora specifiche:",
        "Date": "Data",
        "Time": "Ora",
        "In 10 min": "Tra 10 min",
        "In 30 min": "Tra 30 min",
        "In 1 hour": "Tra 1 ora",
        "In 3 hours": "Tra 3 ore",
        "In 8 hours": "Tra 8 ore",
        "In 24 hours": "Tra 24 ore",
        "Remove reminder": "Rimuovi promemoria",

        # ---- export ----
        "Export Note": "Esporta nota",
        "Export Failed": "Esportazione non riuscita",
        "Plain text (.txt)": "Testo semplice (.txt)",
        "OpenDocument (.odt)": "OpenDocument (.odt)",
        "PDF (.pdf)": "PDF (.pdf)",
        "Text files (*.txt)": "File di testo (*.txt)",
        "OpenDocument (*.odt)": "OpenDocument (*.odt)",
        "PDF (*.pdf)": "PDF (*.pdf)",
        "(empty note)": "(nota vuota)",

        # ---- manager ----
        "Restore All": "Ripristina tutte",
        "Delete All": "Elimina tutte",
        "Search notes…": "Cerca nelle note…",
        "Search notes": "Cerca nelle note",
        "Search Notes…": "Cerca nelle note…",
        "No matching notes": "Nessuna nota corrispondente",
        "Global shortcut for searching notes": "Scorciatoia globale per cercare le note",
        "Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Premi {} ovunque per aprire la ricerca. Modifica la scorciatoia in GNOME Impostazioni → Tastiera → Scorciatoie personalizzate.",
        "Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.":
            "Registra una scorciatoia GNOME ({}) per aprire la ricerca delle note da qualsiasi punto.",
        "Restore": "Ripristina",

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "Attive: {} · Archiviate: {} · Cestino: {}",
        "Matches: {}": "Corrispondenze: {}",
        "Notes exported: {}\nSaved to:\n{}": "Note esportate: {}\nSalvate in:\n{}",
        'A file named "{}" already exists. Replace it?': "Esiste già un file chiamato «{}». Sostituirlo?",
        "Notes imported: {}": "Note importate: {}",
        "Could not be imported: {}": "Non è stato possibile importare: {}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "Ripristinate: {}. Non ripristinate: {} — è stato raggiunto il limite di note attive ({}).",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "Eliminare definitivamente tutte le note nel cestino ({})?\nL'operazione non può essere annullata.",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "Note attive: {}. Note nel file di esportazione: {}.\n\nSe ne possono importare ancora solo {}. Importarle e saltare le altre?",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "Note in «{name}» che non è stato possibile aprire: {count}. Sono state conservate invariate nel file, quindi non è andato perso nulla.",
        "Delete permanently": "Elimina definitivamente",
        "Active": "Attive",
        "Archive": "Archivio",

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "Archivia nota",
        "Trash": "Cestino",
        "Active ({})": "Attive ({})",
        "Active ({}/{})": "Attive ({}/{})",
        "Archive ({})": "Archivio ({})",
        "Archive ({}/{})": "Archivio ({}/{})",
        "Trash ({})": "Cestino ({})",
        "Trash ({}/{})": "Cestino ({}/{})",
        "Archive Full": "Archivio pieno",
        "Active Full": "Attive al completo",
        "Partly Restored": "Ripristino parziale",
        "Archive is full ({} notes).\nRemove something from the Archive first.":
            "L'archivio è pieno ({} note).\nRimuovi prima qualcosa dall'archivio.",
        "You already have {} active notes — the maximum.\nArchive or delete one first.":
            "Hai già {} note attive — il massimo consentito.\nArchivia o elimina prima una nota.",
        "You already have {} active notes — the maximum.":
            "Hai già {} note attive — il massimo consentito.",

        # ---- settings dialog ----
        "Start automatically on login": "Avvia automaticamente all'accesso",
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "Impossibile aggiornare la voce di avvio automatico in ~/.config/autostart/. Verifica che la cartella sia scrivibile.",
        "Creates an autostart entry in ~/.config/autostart/":
            "Crea una voce di avvio automatico in ~/.config/autostart/",
        "Requires GNOME (gsettings). Bind a shortcut manually instead.":
            "Richiede GNOME (gsettings). Associa invece una scorciatoia manualmente.",
        "Global shortcut for new note": "Scorciatoia globale per una nuova nota",
        "Global shortcut for new note from clipboard":
            "Scorciatoia globale per una nota dagli appunti",
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Questa scorciatoia non ha tasti assegnati. Impostali in GNOME Impostazioni → Tastiera → Scorciatoie personalizzate.",
        "Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Premi {} ovunque per creare una nuova nota. Modifica la scorciatoia in GNOME Impostazioni → Tastiera → Scorciatoie personalizzate.",
        "Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Premi {} ovunque per creare una nota dagli appunti. Modifica la scorciatoia in GNOME Impostazioni → Tastiera → Scorciatoie personalizzate.",
        "Registers a GNOME shortcut ({}) to create a new note.":
            "Registra una scorciatoia GNOME ({}) per creare una nuova nota.",
        "Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.":
            "Registra una scorciatoia GNOME ({}) per creare una nota precompilata con il contenuto degli appunti.",
        "UI Scale": "Scala interfaccia",
        "Scales the whole interface, text and icons (100%–200%).":
            "Ridimensiona l'intera interfaccia, testo e icone (100%–200%).",
        "Restart Sticky Notes to apply the new scale.":
            "Riavvia Sticky Notes per applicare la nuova scala.",
        "Restart now": "Riavvia ora",
        "Default font size": "Dimensione carattere predefinita",
        "Choose Font": "Scegli carattere",
        "Search fonts…": "Cerca caratteri…",
        "Apply to New Notes": "Applica alle nuove note",
        "Note": "Nota",
        "Default size for new notes": "Dimensione predefinita delle nuove note",
        "Width": "Larghezza",
        "Height": "Altezza",
        "Background opacity": "Opacità dello sfondo",
        "Makes the note paper see-through; text stays sharp. Applies to all current and future notes.":
            "Rende trasparente il foglio della nota; il testo resta nitido. Si applica a tutte le note attuali e future.",
        "Auto backup every": "Copia di sicurezza automatica ogni",
        "15 minutes": "15 minuti",
        "30 minutes": "30 minuti",
        "1 hour": "1 ora",
        "2 hours": "2 ore",
        "4 hours": "4 ore",
        "8 hours": "8 ore",
        "12 hours": "12 ore",
        "24 hours": "24 ore",
        "Disabled": "Disattivata",  # backup interval off (K-116)
        "Backup Now": "Crea copia ora",
        "Last backup: {}": "Ultima copia: {}",
        "No backup yet": "Nessuna copia ancora",
        "Restore from Backup": "Ripristina da copia di sicurezza",
        "Notes recovery": "Recupero note",
        "Some data files could not be read.": "Alcuni file di dati non è stato possibile leggerli.",
        'Saving failed': 'Salvataggio non riuscito',
        'Your latest changes could not be saved. Close Sticky Notes anyway?': 'Non è stato possibile salvare le ultime modifiche. Chiudere comunque Sticky Notes?',
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': 'Se continui, queste modifiche andranno perse. Libera spazio su disco o verifica che nella cartella si possa scrivere, poi riprova.',
        'Your changes could not be saved to "{name}".': "Non è stato possibile salvare le modifiche in «{name}».",
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': "Verifica che il disco non sia pieno e che nella cartella si possa scrivere. Sticky Notes continua a riprovare; finché non ci riesce, le ultime modifiche esistono solo nelle note aperte, quindi non chiudere l'app.",
        'Backup failed': 'Copia di sicurezza non riuscita',
        'A backup could not be created in the "{name}" folder.': 'Impossibile creare una copia di sicurezza nella cartella «{name}».',
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': 'Le note in sé sono salvate, ma manca questo punto di ripristino. Controlla che il disco non sia pieno e che nella cartella si possa scrivere.',
        '"{name}" could not be read and no valid backup was found.':
            "«{name}» non è stato possibile leggerlo e non è stata trovata alcuna copia di sicurezza valida.",
        'The damaged file was kept as "{kept}".':
            "Il file danneggiato è stato conservato come «{kept}».",
        'The damaged file was kept as "{kept}" so no data was overwritten.':
            "Il file danneggiato è stato conservato come «{kept}» così nessun dato è stato sovrascritto.",
        "EXPORT / IMPORT": "ESPORTA / IMPORTA",
        "Export to JSON…": "Esporta in JSON…",
        "Import from JSON…": "Importa da JSON…",
        "Language": "Lingua",
        "Language changes apply after restart.": "Le modifiche alla lingua si applicano dopo il riavvio.",
        # settings tab labels
        "General": "Generali",
        "Backup": "Copie di sicurezza",
        # snapping
        "Snapping && Tray": "Aggancio && barra",
        "Tray": "Barra",
        "Snap to grid": "Aggancia alla griglia",
        "Snap to other notes": "Aggancia alle altre note",
        "Snap size to grid": "Aggancia dimensione alla griglia",
        "Grid size": "Dimensione griglia",
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.":
            "Le note si agganciano quando le rilasci o finisci di ridimensionarle. Aggancia alla griglia e aggancia dimensione alla griglia allineano posizione e dimensione di una nota a una griglia invisibile; aggancia alle altre note allinea i bordi con le note vicine. La dimensione della griglia sopra imposta la spaziatura.",

        # ---- about dialog ----
        "About Sticky Notes": "Informazioni su Sticky Notes",
        "Version {}": "Versione {}",
        "A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6":
            "Un'applicazione leggera per note adesive\nper il desktop Ubuntu.\n\nRealizzata con Python e PyQt6",
        "View on GitHub": "Vedi su GitHub",
        "Made by Nikola Javorina": "Realizzato da Nikola Javorina",
        "For the sharpest result, keep system scaling at 100% and use this.": "Per la massima nitidezza, mantieni il ridimensionamento di sistema al 100% e usa questo.",
        "Buy me a coffee": "Offrimi un caffè",

        # ---- message boxes ----
        "Limit Reached": "Limite raggiunto",
        "Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.":
            "Raggiunto il massimo di {} note attive.\nArchivia o sposta alcune note nel cestino prima di crearne di nuove.",
        "Export Complete": "Esportazione completata",
        "Export All": "Esporta tutte",
        "Export": "Esporta",
        "There are no archived notes to export.": "Non ci sono note archiviate da esportare.",
        "Export all archived notes to a JSON file.": "Esporta tutte le note archiviate in un file JSON.",
        "Export writes a portable JSON file of your ACTIVE notes (to move to "
        "another computer or re-import). Import always brings notes in as active. "
        "To export archived notes, use \"Export All\" in the Manager's Archive tab.":
            "L'esportazione crea un file JSON portatile delle tue note ATTIVE (per "
            "spostarle su un altro computer o reimportarle). L'importazione aggiunge "
            "sempre le note come attive. Per esportare le note archiviate, usa «Esporta "
            "tutte» nella scheda Archivio di Gestione note.",
        "Import Complete": "Importazione completata",
        "Import Failed": "Importazione non riuscita",
        "Import — Limit Reached": "Importazione — limite raggiunto",
        "Could not read export file:\n{}": "Impossibile leggere il file di esportazione:\n{}",
        "You already have {} active notes — the maximum.\nMove some notes to Trash before importing.":
            "Hai già {} note attive — il massimo consentito.\nSposta alcune note nel cestino prima di importare.",

        # ---- notifications ----
        "Sticky Notes — Reminder": "Sticky Notes — Promemoria",
        "Snooze 10 min": "Rimanda 10 min",

        # ---- settings: Note tab (auto-contrast + clean mode) ----
        "Adjust text & icon colour to note background":
            "Adatta il colore di testo e icone allo sfondo della nota",
        "Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.":
            "Le note scure ottengono automaticamente icone e testo chiari. Disattiva per mantenere il classico inchiostro scuro.",
        "Auto-hide toolbar and header until you hover the note":
            "Nascondi automaticamente barra degli strumenti e intestazione finché non passi sopra la nota",
        "Note border": "Bordo nota",
        "Off": "Disattivato",
        "Always": "Sempre",
        "Auto (light notes only)": "Automatico (solo note chiare)",
        "Auto shows a border only on light notes, where it helps them stand out from a light background.":
            "Automatico mostra un bordo solo sulle note chiare, dove aiuta a distinguerle da uno sfondo chiaro.",
        "Notes show only their text at rest; hover the top of a note to bring the controls back. "
        "A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. "
        "Double-click a note's header to keep its controls open while you edit it; "
        "double-click again to hand that note back to auto-hide.":
            "A riposo le note mostrano solo il testo; passa il mouse sulla parte superiore per far ricomparire i controlli. "
            "Un singolo clic sull'intestazione mantiene i controlli visibili e permette di spostare la nota con i tasti freccia; un clic altrove li nasconde di nuovo. "
            "Doppio clic sull'intestazione di una nota per mantenere i suoi controlli aperti mentre la modifichi; "
            "un altro doppio clic riporta quella nota all'auto-nascondimento.",
        "Code block": "Blocco di codice",
        "Inline code": "Codice in linea",
        "Enable code blocks": "Abilita blocchi di codice",
        "Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.":
            "Aggiunge i pulsanti per blocco di codice { } e codice in linea alla barra degli strumenti e abilita le relative scorciatoie (Ctrl+M per il codice in linea, Ctrl+Shift+M per un blocco di codice). Di nicchia — disattivato per impostazione predefinita.",

        # ---- settings: appearance (theme) ----
        "Appearance": "Aspetto",
        "Window theme": "Tema finestra",
        "Theme": "Tema",
        "Light": "Chiaro",
        "Dark": "Scuro",
        "Auto": "Automatico",
        "Dark from": "Scuro dalle",
        "until": "alle",
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.":
            "Automatico passa allo scuro tra questi orari; il tema cambia entro un minuto da ogni limite. Il Cambia tema della barra vale allora solo fino al limite successivo.",
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.":
            "Imposta l'aspetto di finestre, menu e note dell'applicazione. Passare allo scuro assegna un colore scuro predefinito a ogni nota priva di un proprio colore scuro; ogni nota mantiene colori separati per chiaro e scuro, quindi tornando indietro si ripristina quello chiaro. Le note e le finestre principali cambiano colore all'istante; alcune finestre secondarie (Informazioni, l'elenco scorciatoie) si aggiornano la prossima volta che le apri — nessun riavvio necessario.",

        # ---- settings: tray scroll ----
        "Scroll the tray icon to bring notes to front":
            "Scorri sull'icona nella barra per portare le note in primo piano",
        "Scroll up on the tray icon to raise your visible notes above "
        "other windows. Pinned notes are unaffected.":
            "Scorri verso l'alto sull'icona nella barra per alzare le note visibili "
            "sopra le altre finestre. Le note fissate non sono interessate.",

        # ---- settings: Backup tab + restore dialogs ----
        "Backups": "Copie di sicurezza",
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': "Le copie di sicurezza salvano copie di TUTTE le tue note (attive, archiviate e cestino) in una cartella backups su questo computer. «Crea copia ora», l'intervallo della copia automatica e la copia automatica giornaliera aggiungono ciascuno un nuovo punto di ripristino; una copia automatica viene saltata se non è cambiato nulla. Si conservano le 5 più recenti e, in più, l'ultima di ciascuno dei 5 giorni più recenti. «Ripristina da copia di sicurezza…» permette di scegliere a quale tornare (questo sovrascrive le note attuali).",
        "Restore from Backup…": "Ripristina da copia di sicurezza…",
        "Restore your notes from an earlier backup": "Ripristina le tue note da una copia precedente",
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            "Le 5 copie di sicurezza più recenti e, in più, l'ultima di ciascuno dei 5 giorni più recenti. Il ripristino sovrascrive le note attuali e non può essere annullato — premi prima «Crea copia ora» se vuoi conservarle.",
        "No backups yet.": "Ancora nessuna copia di sicurezza.",
        "(latest)": "(più recente)",
        "Restore selected": "Ripristina selezionata",
        "Replace your current notes with the backup from {}?\n\n"
        "This overwrites your current notes and cannot be undone. "
        "Use \"Backup Now\" first if you want to keep them.":
            "Sostituire le note attuali con la copia del {}?\n\n"
            "Questo sovrascrive le note attuali e non può essere annullato. Usa prima "
            "«Crea copia ora» se vuoi conservarle.",
        "Restore complete": "Ripristino completato",
        "Restore failed": "Ripristino non riuscito",
        "Your notes were restored from the selected backup.":
            "Le tue note sono state ripristinate dalla copia di sicurezza selezionata.",
        "That backup could not be restored.": "Non è stato possibile ripristinare quella copia di sicurezza.",
        "\"{name}\" could not be read and was restored from the backup of {when}.":
            "«{name}» non è stato possibile leggerlo ed è stato ripristinato dalla copia di sicurezza del {when}.",

        # ---- keyboard shortcuts (tray + cheat-sheet) ----
        "Keyboard shortcuts…": "Scorciatoie da tastiera…",
        "Keyboard shortcuts": "Scorciatoie da tastiera",

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "Nuova nota",
        "New note from clipboard": "Nuova nota dagli appunti",
        "Always on top": "Sempre in primo piano",
        "Lock / unlock": "Blocca / sblocca",
        "Duplicate": "Duplica",
        "Export…": "Esporta…",
        "Move to trash": "Sposta nel cestino",
        "Move note": "Sposta la nota",
        "Bold / Italic / Underline / Strikethrough": "Grassetto / Corsivo / Sottolineato / Barrato",
        "Font size": "Dimensione carattere",
        "Move checklist item ↑ / ↓": "Sposta elemento della lista di controllo ↑ / ↓",
        "Indent list / checklist item": "Aumenta rientro elemento di elenco / lista di controllo",
        "Outdent list / checklist item": "Riduci rientro elemento di elenco / lista di controllo",
        "Exit code block": "Esci dal blocco di codice",
        "Keyboard shortcuts (this window)": "Scorciatoie da tastiera (questa finestra)",
        "Close dialog / manager": "Chiudi finestra di dialogo / Gestione note",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Ctrl",
        "Shift": "Shift",
        "Enter": "Invio",
        "Click the note's header first": "Fai prima clic sull'intestazione della nota",
        "Makes it a sub-item of the one above": "Lo rende un sotto-elemento di quello sopra",
        "Plain Ctrl+V keeps the source formatting": "Ctrl+V normale mantiene la formattazione originale",
        "Starts a plain line below; plain Enter stays in the block": "Inizia una riga normale sotto; Invio normale resta nel blocco",
        "Turn these on or off in Settings.": "Attivale o disattivale nelle Impostazioni.",
        # ---- cheat-sheet tabs + section notes (translated via tr(title), so the
        # AST scan in test_i18n_hr_complete can't see them — that test checks the
        # shortcuts catalog explicitly instead) ----
        "Global": "Globali",
        "Text & lists": "Testo ed elenchi",
        "Code": "Codice",
        "Windows": "Finestre",
        "These act on the note you are using right now.":
            "Agiscono sulla nota che stai usando in questo momento.",
        "These only do anything while \"Enable code blocks\" is on (Settings → Note).":
            "Funzionano solo quando «Abilita blocchi di codice» è attivo (Impostazioni → Nota).",

        # ---- export: PNG ----
        "Image (.png)": "Immagine (.png)",
        "PNG image (*.png)": "Immagine PNG (*.png)",
    },
    "pl": {
        # ---- link to a missing file/folder ----
        "File not found": "Nie znaleziono pliku",
        "This file or folder no longer exists:": "Ten plik lub folder już nie istnieje:",

        # ---- generic actions / buttons ----
        "OK": "OK",
        "Cancel": "Anuluj",

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "Tak",
        "No": "Nie",
        "Save": "Zapisz",
        "Close": "Zamknij",
        "Apply": "Zastosuj",
        "Select": "Wybierz",
        "Set": "Ustaw",
        "Refresh": "Odśwież",
        "Copy": "Kopiuj",

        # ---- tray menu ----
        "New Note": "Nowa notatka",
        "Show All": "Pokaż wszystkie",
        "Hide All": "Ukryj wszystkie",
        "Lock All": "Zablokuj wszystkie",
        "Unlock All": "Odblokuj wszystkie",
        "Notes Manager": "Menedżer notatek",
        "Settings": "Ustawienia",
        "About": "O programie",
        "Toggle theme": "Przełącz motyw",
        "Quit": "Zakończ",

        # ---- note header / toolbar ----
        "Note Options": "Opcje notatki",
        "Toggle Toolbar": "Pokaż/ukryj pasek narzędzi",
        "Lock / Unlock": "Zablokuj / odblokuj",
        "Hide Note": "Ukryj notatkę",

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "Pokaż notatkę",
        "Pick a Colour": "Wybierz kolor",
        "Export Notes": "Eksportuj notatki",
        "Import Notes": "Importuj notatki",
        "JSON Files (*.json)": "Pliki JSON (*.json)",
        "Always on Top": "Zawsze na wierzchu",
        "Favorite": "Ulubione",
        "Add to Favorites": "Dodaj do ulubionych",
        "Remove from Favorites": "Usuń z ulubionych",
        "Bold (Ctrl+B)": "Pogrubienie (Ctrl+B)",
        "Italic (Ctrl+I)": "Kursywa (Ctrl+I)",
        "Underline (Ctrl+U)": "Podkreślenie (Ctrl+U)",
        "Strikethrough (Ctrl+S)": "Przekreślenie (Ctrl+S)",
        "Bullet list": "Lista punktowana",
        "Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder":
            "Lista zadań — Tab, aby wciąć, przeciągnij pole lub Alt+↑/↓, aby zmienić kolejność",
        "Checklist progress (done / total)": "Postęp listy (zrobione / razem)",
        "Increase font size": "Zwiększ rozmiar czcionki",
        "Decrease font size": "Zmniejsz rozmiar czcionki",
        "Text Colour": "Kolor tekstu",
        "Default colour": "Kolor domyślny",
        "Font family": "Rodzaj czcionki",
        "Click to set exact size": "Kliknij, aby ustawić dokładny rozmiar",
        "Click to open colour picker": "Kliknij, aby otworzyć wybór koloru",
        "Write your note here…": "Napisz notatkę tutaj…",
        "More fonts…": "Więcej czcionek…",

        # ---- note context menu ----
        "Change Colour…": "Zmień kolor…",
        "Copy Note": "Kopiuj notatkę",
        "Rename…": "Zmień nazwę…",
        "Rename": "Zmień nazwę",          # Manager row menu (sits next to "Export")
        "Paste as plain text": "Wklej jako zwykły tekst",
        "Move to Trash": "Przenieś do kosza",
        "Custom colour:": "Własny kolor:",

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "Żółty",
        "Pink": "Różowy",
        "Blue": "Niebieski",
        "Green": "Zielony",
        "Orange": "Pomarańczowy",
        "Purple": "Fioletowy",
        "Peach": "Brzoskwiniowy",
        "Cyan": "Cyjan",
        "Charcoal": "Antracytowy",
        "Graphite": "Grafitowy",
        "Slate": "Łupkowy",
        "Teal": "Morski",
        "Forest": "Leśna zieleń",
        "Wine": "Bordowy",
        "Plum": "Śliwkowy",
        "Umber": "Umbra",

        # ---- list styles (glyph kept) ----
        "●  Disc": "●  Kółko",
        "▪  Square": "▪  Kwadrat",
        "1.  Decimal": "1.  Liczby",
        "a.  Lower alpha": "a.  Małe litery",
        "i.  Lower roman": "i.  Małe rzymskie",
        "✕  Remove list": "✕  Usuń listę",

        # ---- rename dialog ----
        "Rename note": "Zmień nazwę notatki",
        "Note name:": "Nazwa notatki:",
        "Leave empty to use the automatic name (first line of the note).":
            "Pozostaw puste, aby użyć automatycznej nazwy (pierwszy wiersz notatki).",
        "Untitled": "Bez nazwy",

        # ---- reminder dialog ----
        "Reminder": "Przypomnienie",
        "Set reminder…": "Ustaw przypomnienie…",
        "Reminder: ": "Przypomnienie: ",
        "Reminder: {} — change…": "Przypomnienie: {} — zmień…",
        "Current: ": "Obecnie: ",
        "Quick options:": "Szybkie opcje:",
        "Or a specific date and time:": "Lub konkretna data i godzina:",
        "Date": "Data",
        "Time": "Godzina",
        "In 10 min": "Za 10 min",
        "In 30 min": "Za 30 min",
        "In 1 hour": "Za 1 godzinę",
        "In 3 hours": "Za 3 godziny",
        "In 8 hours": "Za 8 godzin",
        "In 24 hours": "Za 24 godziny",
        "Remove reminder": "Usuń przypomnienie",

        # ---- export ----
        "Export Note": "Eksportuj notatkę",
        "Export Failed": "Eksport nie powiódł się",
        "Plain text (.txt)": "Zwykły tekst (.txt)",
        "OpenDocument (.odt)": "OpenDocument (.odt)",
        "PDF (.pdf)": "PDF (.pdf)",
        "Text files (*.txt)": "Pliki tekstowe (*.txt)",
        "OpenDocument (*.odt)": "OpenDocument (*.odt)",
        "PDF (*.pdf)": "PDF (*.pdf)",
        "(empty note)": "(pusta notatka)",

        # ---- manager ----
        "Restore All": "Przywróć wszystkie",
        "Delete All": "Usuń wszystkie",
        "Search notes…": "Szukaj notatek…",
        "Search notes": "Szukaj notatek",
        "Search Notes…": "Szukaj notatek…",
        "No matching notes": "Brak pasujących notatek",
        "Global shortcut for searching notes": "Globalny skrót do wyszukiwania notatek",
        "Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Naciśnij {} w dowolnym miejscu, aby otworzyć wyszukiwanie. Zmień skrót w GNOME Ustawienia → Klawiatura → Niestandardowe skróty.",
        "Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.":
            "Rejestruje skrót GNOME ({}) do otwierania wyszukiwania notatek z dowolnego miejsca.",
        "Restore": "Przywróć",

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "Aktywne: {} · Zarchiwizowane: {} · Kosz: {}",
        "Matches: {}": "Dopasowania: {}",
        "Notes exported: {}\nSaved to:\n{}": "Wyeksportowane notatki: {}\nZapisano w:\n{}",
        'A file named "{}" already exists. Replace it?': "Plik o nazwie „{}” już istnieje. Zastąpić go?",
        "Notes imported: {}": "Zaimportowane notatki: {}",
        "Could not be imported: {}": "Nie udało się zaimportować: {}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "Przywrócono: {}. Nie przywrócono: {} — osiągnięto limit aktywnych ({}).",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "Trwale usunąć wszystkie notatki z kosza ({})?\nTej operacji nie można cofnąć.",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "Aktywne notatki: {}. Notatki w pliku eksportu: {}.\n\nMożna zaimportować jeszcze tylko {}. Zaimportować je i pominąć resztę?",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "Notatki w „{name}”, których nie udało się otworzyć: {count}. Zostały zachowane w pliku bez zmian, więc nic nie zginęło.",
        "Delete permanently": "Usuń trwale",
        "Active": "Aktywne",
        "Archive": "Archiwum",

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "Zarchiwizuj notatkę",
        "Trash": "Kosz",
        "Active ({})": "Aktywne ({})",
        "Active ({}/{})": "Aktywne ({}/{})",
        "Archive ({})": "Archiwum ({})",
        "Archive ({}/{})": "Archiwum ({}/{})",
        "Trash ({})": "Kosz ({})",
        "Trash ({}/{})": "Kosz ({}/{})",
        "Archive Full": "Archiwum pełne",
        "Active Full": "Aktywne pełne",
        "Partly Restored": "Częściowo przywrócone",
        "Archive is full ({} notes).\nRemove something from the Archive first.":
            "Archiwum jest pełne ({} notatek).\nNajpierw usuń coś z archiwum.",
        "You already have {} active notes — the maximum.\nArchive or delete one first.":
            "Masz już {} aktywnych notatek — to maksimum.\nNajpierw zarchiwizuj lub usuń jedną.",
        "You already have {} active notes — the maximum.":
            "Masz już {} aktywnych notatek — to maksimum.",

        # ---- settings dialog ----
        "Start automatically on login": "Uruchamiaj automatycznie przy logowaniu",
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "Nie udało się zaktualizować wpisu autostartu w ~/.config/autostart/. Sprawdź, czy folder jest zapisywalny.",
        "Creates an autostart entry in ~/.config/autostart/":
            "Tworzy wpis autostartu w ~/.config/autostart/",
        "Requires GNOME (gsettings). Bind a shortcut manually instead.":
            "Wymaga GNOME (gsettings). Zamiast tego ustaw skrót ręcznie.",
        "Global shortcut for new note": "Globalny skrót do nowej notatki",
        "Global shortcut for new note from clipboard":
            "Globalny skrót do notatki ze schowka",
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Ten skrót nie ma przypisanych klawiszy. Ustaw je w GNOME Ustawienia → Klawiatura → Niestandardowe skróty.",
        "Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Naciśnij {} w dowolnym miejscu, aby utworzyć nową notatkę. Zmień skrót w GNOME Ustawienia → Klawiatura → Niestandardowe skróty.",
        "Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "Naciśnij {} w dowolnym miejscu, aby utworzyć notatkę ze schowka. Zmień skrót w GNOME Ustawienia → Klawiatura → Niestandardowe skróty.",
        "Registers a GNOME shortcut ({}) to create a new note.":
            "Rejestruje skrót GNOME ({}) do tworzenia nowej notatki.",
        "Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.":
            "Rejestruje skrót GNOME ({}) do tworzenia notatki wypełnionej zawartością schowka.",
        "UI Scale": "Skala interfejsu",
        "Scales the whole interface, text and icons (100%–200%).":
            "Skaluje cały interfejs, tekst i ikony (100%–200%).",
        "Restart Sticky Notes to apply the new scale.":
            "Uruchom ponownie Sticky Notes, aby zastosować nową skalę.",
        "Restart now": "Uruchom ponownie teraz",
        "Default font size": "Domyślny rozmiar czcionki",
        "Choose Font": "Wybierz czcionkę",
        "Search fonts…": "Szukaj czcionek…",
        "Apply to New Notes": "Zastosuj do nowych notatek",
        "Note": "Notatka",
        "Default size for new notes": "Domyślny rozmiar nowych notatek",
        "Width": "Szerokość",
        "Height": "Wysokość",
        "Background opacity": "Krycie tła",
        "Makes the note paper see-through; text stays sharp. Applies to all current and future notes.":
            "Sprawia, że kartka notatki jest przezroczysta; tekst pozostaje ostry. Dotyczy wszystkich obecnych i przyszłych notatek.",
        "Auto backup every": "Automatyczna kopia co",
        "15 minutes": "15 minut",
        "30 minutes": "30 minut",
        "1 hour": "1 godzinę",
        "2 hours": "2 godziny",
        "4 hours": "4 godziny",
        "8 hours": "8 godzin",
        "12 hours": "12 godzin",
        "24 hours": "24 godziny",
        "Disabled": "Wyłączona",  # backup interval off (K-116)
        "Backup Now": "Utwórz kopię teraz",
        "Last backup: {}": "Ostatnia kopia: {}",
        "No backup yet": "Jeszcze brak kopii",
        "Restore from Backup": "Przywróć z kopii zapasowej",
        "Notes recovery": "Odzyskiwanie notatek",
        "Some data files could not be read.": "Niektórych plików danych nie udało się odczytać.",
        'Saving failed': 'Zapisywanie nie powiodło się',
        'Your latest changes could not be saved. Close Sticky Notes anyway?': 'Nie udało się zapisać ostatnich zmian. Mimo to zamknąć Sticky Notes?',
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': 'Jeśli będziesz kontynuować, te zmiany zostaną utracone. Zwolnij miejsce na dysku lub sprawdź, czy do folderu można zapisywać, i spróbuj ponownie.',
        'Your changes could not be saved to "{name}".': "Nie udało się zapisać zmian w „{name}”.",
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': 'Sprawdź, czy dysk nie jest pełny i czy do folderu można zapisywać. Sticky Notes próbuje dalej; dopóki się nie uda, ostatnie zmiany istnieją tylko w otwartych notatkach, więc nie zamykaj aplikacji.',
        'Backup failed': 'Kopia zapasowa nie powiodła się',
        'A backup could not be created in the "{name}" folder.': 'Nie udało się utworzyć kopii zapasowej w folderze „{name}”.',
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': 'Same notatki są zapisane, ale brakuje tego punktu przywracania. Sprawdź, czy dysk nie jest pełny i czy do folderu można zapisywać.',
        '"{name}" could not be read and no valid backup was found.':
            "„{name}” nie udało się odczytać i nie znaleziono prawidłowej kopii zapasowej.",
        'The damaged file was kept as "{kept}".':
            "Uszkodzony plik zachowano jako „{kept}”.",
        'The damaged file was kept as "{kept}" so no data was overwritten.':
            "Uszkodzony plik zachowano jako „{kept}”, więc żadne dane nie zostały nadpisane.",
        "EXPORT / IMPORT": "EKSPORT / IMPORT",
        "Export to JSON…": "Eksportuj do JSON…",
        "Import from JSON…": "Importuj z JSON…",
        "Language": "Język",
        "Language changes apply after restart.": "Zmiana języka zacznie obowiązywać po ponownym uruchomieniu.",
        # settings tab labels
        "General": "Ogólne",
        "Backup": "Kopia zapasowa",
        # snapping
        "Snapping && Tray": "Przyciąganie && zasobnik",
        "Tray": "Zasobnik",
        "Snap to grid": "Przyciągaj do siatki",
        "Snap to other notes": "Przyciągaj do innych notatek",
        "Snap size to grid": "Przyciągaj rozmiar do siatki",
        "Grid size": "Rozmiar siatki",
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.":
            "Notatki przyciągają się, gdy je upuścisz lub zakończysz zmianę rozmiaru. Przyciąganie do siatki i przyciąganie rozmiaru do siatki wyrównują pozycję i rozmiar notatki do niewidocznej siatki; przyciąganie do innych notatek wyrównuje krawędzie z sąsiednimi notatkami. Rozmiar siatki powyżej ustala odstęp.",

        # ---- about dialog ----
        "About Sticky Notes": "O programie Sticky Notes",
        "Version {}": "Wersja {}",
        "A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6":
            "Lekka aplikacja z karteczkami\ndla pulpitu Ubuntu.\n\nStworzone z Python i PyQt6",
        "View on GitHub": "Zobacz na GitHubie",
        "Made by Nikola Javorina": "Stworzone przez Nikola Javorina",
        "For the sharpest result, keep system scaling at 100% and use this.": "Aby uzyskać najostrzejszy obraz, ustaw skalowanie systemu na 100% i użyj tego.",
        "Buy me a coffee": "Postaw mi kawę",

        # ---- message boxes ----
        "Limit Reached": "Osiągnięto limit",
        "Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.":
            "Osiągnięto maksimum {} aktywnych notatek.\nZarchiwizuj lub przenieś niektóre do kosza przed utworzeniem nowych.",
        "Export Complete": "Eksport zakończony",
        "Export All": "Eksportuj wszystkie",
        "Export": "Eksportuj",
        "There are no archived notes to export.": "Brak zarchiwizowanych notatek do eksportu.",
        "Export all archived notes to a JSON file.": "Eksportuj wszystkie zarchiwizowane notatki do pliku JSON.",
        "Export writes a portable JSON file of your ACTIVE notes (to move to "
        "another computer or re-import). Import always brings notes in as active. "
        "To export archived notes, use \"Export All\" in the Manager's Archive tab.":
            "Eksport zapisuje przenośny plik JSON z AKTYWNYMI notatkami (do "
            "przeniesienia na inny komputer lub ponownego importu). Import zawsze dodaje "
            "notatki jako aktywne. Aby wyeksportować zarchiwizowane notatki, użyj „Eksportuj "
            "wszystkie” w karcie Archiwum w Menedżerze.",
        "Import Complete": "Import zakończony",
        "Import Failed": "Import nie powiódł się",
        "Import — Limit Reached": "Import — osiągnięto limit",
        "Could not read export file:\n{}": "Nie udało się odczytać pliku eksportu:\n{}",
        "You already have {} active notes — the maximum.\nMove some notes to Trash before importing.":
            "Masz już {} aktywnych notatek — to maksimum.\nPrzenieś niektóre do kosza przed importem.",

        # ---- notifications ----
        "Sticky Notes — Reminder": "Sticky Notes — Przypomnienie",
        "Snooze 10 min": "Drzemka 10 min",

        # ---- settings: Note tab (auto-contrast + clean mode) ----
        "Adjust text & icon colour to note background":
            "Dostosuj kolor tekstu i ikon do tła notatki",
        "Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.":
            "Ciemne notatki automatycznie otrzymują jasne ikony i tekst. Wyłącz, aby zachować klasyczny ciemny atrament.",
        "Auto-hide toolbar and header until you hover the note":
            "Automatycznie ukrywaj pasek narzędzi i nagłówek, dopóki nie najedziesz na notatkę",
        "Note border": "Obramowanie notatki",
        "Off": "Wyłączone",
        "Always": "Zawsze",
        "Auto (light notes only)": "Automatycznie (tylko jasne notatki)",
        "Auto shows a border only on light notes, where it helps them stand out from a light background.":
            "Tryb automatyczny pokazuje obramowanie tylko na jasnych notatkach, gdzie pomaga im wyróżnić się na jasnym tle.",
        "Notes show only their text at rest; hover the top of a note to bring the controls back. "
        "A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. "
        "Double-click a note's header to keep its controls open while you edit it; "
        "double-click again to hand that note back to auto-hide.":
            "W spoczynku notatki pokazują tylko tekst; najedź na górę notatki, aby przywrócić kontrolki. "
            "Pojedyncze kliknięcie w nagłówek utrzymuje kontrolki widoczne i pozwala przesuwać notatkę strzałkami; "
            "kliknięcie gdzie indziej ponownie je ukrywa. "
            "Dwuklik na nagłówku notatki utrzymuje jej kontrolki otwarte podczas edycji; "
            "kolejny dwuklik oddaje tę notatkę z powrotem automatycznemu ukrywaniu.",
        "Code block": "Blok kodu",
        "Inline code": "Kod w linii",
        "Enable code blocks": "Włącz bloki kodu",
        "Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.":
            "Dodaje przyciski bloku kodu { } i kodu w linii do paska narzędzi oraz włącza ich skróty (Ctrl+M dla kodu w linii, Ctrl+Shift+M dla bloku kodu). Funkcja niszowa — domyślnie wyłączona.",

        # ---- settings: appearance (theme) ----
        "Appearance": "Wygląd",
        "Window theme": "Motyw okna",
        "Theme": "Motyw",
        "Light": "Jasny",
        "Dark": "Ciemny",
        "Auto": "Automatyczny",
        "Dark from": "Ciemny od",
        "until": "do",
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.":
            "Tryb automatyczny przełącza na ciemny między tymi godzinami; motyw zmienia się w ciągu minuty od każdej granicy. Przełącznik motywu w zasobniku obowiązuje wtedy tylko do następnej granicy.",
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.":
            "Ustala wygląd okien, menu i notatek aplikacji. Przełączenie na ciemny nadaje każdej notatce bez własnego "
            "ciemnego koloru domyślny ciemny kolor; każda notatka zachowuje osobne kolory dla jasnego i ciemnego, więc "
            "powrót przywraca jasny. Notatki i główne okna zmieniają kolor natychmiast; kilka okien pomocniczych "
            "(O programie, lista skrótów) aktualizuje się przy następnym otwarciu — bez potrzeby "
            "ponownego uruchamiania.",

        # ---- settings: tray scroll ----
        "Scroll the tray icon to bring notes to front":
            "Przewiń ikonę w zasobniku, aby przenieść notatki na wierzch",
        "Scroll up on the tray icon to raise your visible notes above "
        "other windows. Pinned notes are unaffected.":
            "Przewiń w górę na ikonie w zasobniku, aby podnieść widoczne notatki nad "
            "inne okna. Przypięte notatki pozostają bez zmian.",

        # ---- settings: Backup tab + restore dialogs ----
        "Backups": "Kopie zapasowe",
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': 'Kopie zapasowe zapisują kopie WSZYSTKICH notatek (aktywnych, zarchiwizowanych i w koszu) w folderze backups na tym komputerze. „Utwórz kopię teraz”, interwał automatycznej kopii i codzienna automatyczna kopia dodają nowy punkt przywracania; automatyczna kopia jest pomijana, gdy nic się nie zmieniło. Przechowywanych jest 5 najnowszych, a oprócz nich ostatnia z każdego z 5 ostatnich dni. „Przywróć z kopii zapasowej…” pozwala wybrać, do której wrócić (to nadpisuje obecne notatki).',
        "Restore from Backup…": "Przywróć z kopii zapasowej…",
        "Restore your notes from an earlier backup": "Przywróć notatki z wcześniejszej kopii zapasowej",
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            '5 najnowszych kopii zapasowych, a oprócz nich ostatnia z każdego z 5 ostatnich dni. Przywracanie nadpisuje obecne notatki i nie można tego cofnąć — najpierw naciśnij „Utwórz kopię teraz”, jeśli chcesz je zachować.',
        "No backups yet.": "Jeszcze brak kopii zapasowych.",
        "(latest)": "(najnowsza)",
        "Restore selected": "Przywróć wybraną",
        "Replace your current notes with the backup from {}?\n\n"
        "This overwrites your current notes and cannot be undone. "
        "Use \"Backup Now\" first if you want to keep them.":
            "Zastąpić obecne notatki kopią z {}?\n\n"
            "To nadpisuje obecne notatki i nie można tego cofnąć. "
            "Najpierw użyj „Utwórz kopię teraz”, jeśli chcesz je zachować.",
        "Restore complete": "Przywracanie zakończone",
        "Restore failed": "Przywracanie nie powiodło się",
        "Your notes were restored from the selected backup.":
            "Notatki zostały przywrócone z wybranej kopii zapasowej.",
        "That backup could not be restored.": "Nie udało się przywrócić tej kopii zapasowej.",
        "\"{name}\" could not be read and was restored from the backup of {when}.":
            "„{name}” nie udało się odczytać i przywrócono go z kopii zapasowej z {when}.",

        # ---- keyboard shortcuts (tray + cheat-sheet) ----
        "Keyboard shortcuts…": "Skróty klawiszowe…",
        "Keyboard shortcuts": "Skróty klawiszowe",

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "Nowa notatka",
        "New note from clipboard": "Nowa notatka ze schowka",
        "Always on top": "Zawsze na wierzchu",
        "Lock / unlock": "Zablokuj / odblokuj",
        "Duplicate": "Duplikuj",
        "Export…": "Eksportuj…",
        "Move to trash": "Przenieś do kosza",
        "Move note": "Przesuń notatkę",
        "Bold / Italic / Underline / Strikethrough": "Pogrubienie / Kursywa / Podkreślenie / Przekreślenie",
        "Font size": "Rozmiar czcionki",
        "Move checklist item ↑ / ↓": "Przesuń element listy zadań ↑ / ↓",
        "Indent list / checklist item": "Zwiększ wcięcie elementu listy / listy zadań",
        "Outdent list / checklist item": "Zmniejsz wcięcie elementu listy / listy zadań",
        "Exit code block": "Wyjdź z bloku kodu",
        "Keyboard shortcuts (this window)": "Skróty klawiszowe (to okno)",
        "Close dialog / manager": "Zamknij okno dialogowe / menedżer",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Ctrl",
        "Shift": "Shift",
        "Enter": "Enter",
        "Click the note's header first": "Najpierw kliknij nagłówek notatki",
        "Makes it a sub-item of the one above": "Robi z niego podelement elementu powyżej",
        "Plain Ctrl+V keeps the source formatting": "Zwykłe Ctrl+V zachowuje formatowanie źródła",
        "Starts a plain line below; plain Enter stays in the block": "Zaczyna zwykły wiersz poniżej; zwykły Enter zostaje w bloku",
        "Turn these on or off in Settings.": "Włącz lub wyłącz w Ustawieniach.",
        # ---- cheat-sheet tabs + section notes (translated via tr(title), so the
        # AST scan in test_i18n_hr_complete can't see them — that test checks the
        # shortcuts catalog explicitly instead) ----
        "Global": "Globalne",
        "Text & lists": "Tekst i listy",
        "Code": "Kod",
        "Windows": "Okna",
        "These act on the note you are using right now.":
            "Dotyczą notatki, której obecnie używasz.",
        "These only do anything while \"Enable code blocks\" is on (Settings → Note).":
            "Działają tylko, gdy włączona jest opcja „Włącz bloki kodu” (Ustawienia → Notatka).",

        # ---- export: PNG ----
        "Image (.png)": "Obraz (.png)",
        "PNG image (*.png)": "Obraz PNG (*.png)",
    },

    "ja": {
        # ---- link to a missing file/folder ----
        "File not found": "ファイルが見つかりません",
        "This file or folder no longer exists:": "このファイルまたはフォルダーはもう存在しません：",

        # ---- generic actions / buttons ----
        "OK": "OK",
        "Cancel": "キャンセル",

        # ---- Yes/No on confirmation boxes — Qt's own labels aren't translated (review O-19) ----
        "Yes": "はい",
        "No": "いいえ",
        "Save": "保存",
        "Close": "閉じる",
        "Apply": "適用",
        "Select": "選択",
        "Set": "設定",
        "Refresh": "更新",
        "Copy": "コピー",

        # ---- tray menu ----
        "New Note": "新しいメモ",
        "Show All": "すべて表示",
        "Hide All": "すべて非表示",
        "Lock All": "すべてロック",
        "Unlock All": "すべてロック解除",
        "Notes Manager": "メモマネージャー",
        "Settings": "設定",
        "About": "このアプリについて",
        "Toggle theme": "テーマを切り替え",
        "Quit": "終了",

        # ---- note header / toolbar ----
        "Note Options": "メモのオプション",
        "Toggle Toolbar": "ツールバーの表示切替",
        "Lock / Unlock": "ロック / ロック解除",
        "Hide Note": "メモを非表示",

        # ---- texts that had no tr() (review O-8, O-17) ----
        "Show Note": "メモを表示",
        "Pick a Colour": "色を選択",
        "Export Notes": "メモを書き出す",
        "Import Notes": "メモを読み込む",
        "JSON Files (*.json)": "JSON ファイル (*.json)",
        "Always on Top": "常に最前面",
        "Favorite": "お気に入り",
        "Add to Favorites": "お気に入りに追加",
        "Remove from Favorites": "お気に入りから削除",
        "Bold (Ctrl+B)": "太字 (Ctrl+B)",
        "Italic (Ctrl+I)": "斜体 (Ctrl+I)",
        "Underline (Ctrl+U)": "下線 (Ctrl+U)",
        "Strikethrough (Ctrl+S)": "取り消し線 (Ctrl+S)",
        "Bullet list": "箇条書きリスト",
        "Checklist — Tab to indent, drag a box or Alt+↑/↓ to reorder":
            "チェックリスト — Tab でインデント、ボックスをドラッグまたは Alt+↑/↓ で並べ替え",
        "Checklist progress (done / total)": "チェックリストの進捗（完了 / 合計）",
        "Increase font size": "フォントサイズを大きくする",
        "Decrease font size": "フォントサイズを小さくする",
        "Text Colour": "文字の色",
        "Default colour": "既定の色",
        "Font family": "フォントの種類",
        "Click to set exact size": "クリックして正確なサイズを設定",
        "Click to open colour picker": "クリックしてカラーピッカーを開く",
        "Write your note here…": "ここにメモを書いてください…",
        "More fonts…": "フォントをもっと見る…",

        # ---- note context menu ----
        "Change Colour…": "色を変更…",
        "Copy Note": "メモをコピー",
        "Rename…": "名前を変更…",
        "Rename": "名前を変更",          # Manager row menu (sits next to "Export")
        "Paste as plain text": "プレーンテキストとして貼り付け",
        "Move to Trash": "ゴミ箱に移動",
        "Custom colour:": "カスタムカラー：",

        # ---- note colour names, the swatch tooltips (review K-278) ----
        "Yellow": "黄色",
        "Pink": "ピンク",
        "Blue": "青",
        "Green": "緑",
        "Orange": "オレンジ",
        "Purple": "紫",
        "Peach": "ピーチ",
        "Cyan": "シアン",
        "Charcoal": "チャコール",
        "Graphite": "グラファイト",
        "Slate": "スレート",
        "Teal": "ティール",
        "Forest": "フォレストグリーン",
        "Wine": "ワインレッド",
        "Plum": "プラム",
        "Umber": "焦げ茶",

        # ---- list styles (glyph kept) ----
        "●  Disc": "●  黒丸",
        "▪  Square": "▪  四角",
        "1.  Decimal": "1.  数字",
        "a.  Lower alpha": "a.  小文字アルファベット",
        "i.  Lower roman": "i.  小文字ローマ数字",
        "✕  Remove list": "✕  リストを削除",

        # ---- rename dialog ----
        "Rename note": "メモの名前を変更",
        "Note name:": "メモ名：",
        "Leave empty to use the automatic name (first line of the note).":
            "空欄のままにすると自動的に名前が付きます（メモの最初の行）。",
        "Untitled": "無題",

        # ---- reminder dialog ----
        "Reminder": "リマインダー",
        "Set reminder…": "リマインダーを設定…",
        "Reminder: ": "リマインダー：",
        "Reminder: {} — change…": "リマインダー：{} — 変更…",
        "Current: ": "現在：",
        "Quick options:": "クイックオプション：",
        "Or a specific date and time:": "または特定の日付と時刻：",
        "Date": "日付",
        "Time": "時刻",
        "In 10 min": "10分後",
        "In 30 min": "30分後",
        "In 1 hour": "1時間後",
        "In 3 hours": "3時間後",
        "In 8 hours": "8時間後",
        "In 24 hours": "24時間後",
        "Remove reminder": "リマインダーを削除",

        # ---- export ----
        "Export Note": "メモを書き出す",
        "Export Failed": "書き出しに失敗しました",
        "Plain text (.txt)": "プレーンテキスト (.txt)",
        "OpenDocument (.odt)": "OpenDocument (.odt)",
        "PDF (.pdf)": "PDF (.pdf)",
        "Text files (*.txt)": "テキストファイル (*.txt)",
        "OpenDocument (*.odt)": "OpenDocument (*.odt)",
        "PDF (*.pdf)": "PDF (*.pdf)",
        "(empty note)": "（空のメモ）",

        # ---- manager ----
        "Restore All": "すべて復元",
        "Delete All": "すべて削除",
        "Search notes…": "メモを検索…",
        "Search notes": "メモを検索",
        "Search Notes…": "メモを検索…",
        "No matching notes": "一致するメモがありません",
        "Global shortcut for searching notes": "メモ検索のグローバルショートカット",
        "Press {} anywhere to open the search palette. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "どこでも {} を押すと検索パレットが開きます。GNOME の設定 → キーボード → カスタムショートカットで変更できます。",
        "Registers a GNOME shortcut ({}) to open a search box for finding a note from anywhere.":
            "どこからでもメモを検索できるように、GNOME ショートカット（{}）を登録します。",
        "Restore": "復元",

        # ---- counts as 'label: number' — no plural agreement needed (review K-107) ----
        "Active: {} · Archived: {} · Trash: {}": "アクティブ：{}・アーカイブ：{}・ゴミ箱：{}",
        "Matches: {}": "一致：{}",
        "Notes exported: {}\nSaved to:\n{}": "書き出したメモ：{}\n保存先：\n{}",
        'A file named "{}" already exists. Replace it?': "「{}」という名前のファイルは既に存在します。置き換えますか？",
        "Notes imported: {}": "読み込んだメモ：{}",
        "Could not be imported: {}": "読み込めなかったメモ：{}",
        "Restored: {}. Not restored: {} — the active limit ({}) was reached.": "復元：{}。復元できなかったもの：{} — アクティブの上限（{}）に達しています。",
        "Permanently delete all notes in Trash ({})?\nThis cannot be undone.": "ゴミ箱のメモをすべて完全に削除しますか（{}）？\nこの操作は元に戻せません。",
        "Active notes: {}. Notes in the export file: {}.\n\nOnly {} more can be imported. Import those and skip the rest?": "アクティブなメモ：{}。書き出しファイル内のメモ：{}。\n\nあと {} 件まで読み込めます。それらを読み込み、残りをスキップしますか？",
        "Notes in \"{name}\" that could not be opened: {count}. They were kept in the file unchanged, so nothing was lost.": "「{name}」内の開けなかったメモ：{count}。ファイルにはそのまま保存されているため、何も失われていません。",
        "Delete permanently": "完全に削除",
        "Active": "アクティブ",
        "Archive": "アーカイブ",

        # ---- archive ACTION (verb) — 'Archive' above is the Manager tab noun (review K-104) ----
        "Archive Note": "メモをアーカイブ",
        "Trash": "ゴミ箱",
        "Active ({})": "アクティブ ({})",
        "Active ({}/{})": "アクティブ ({}/{})",
        "Archive ({})": "アーカイブ ({})",
        "Archive ({}/{})": "アーカイブ ({}/{})",
        "Trash ({})": "ゴミ箱 ({})",
        "Trash ({}/{})": "ゴミ箱 ({}/{})",
        "Archive Full": "アーカイブが満杯です",
        "Active Full": "アクティブが満杯です",
        "Partly Restored": "一部復元されました",
        "Archive is full ({} notes).\nRemove something from the Archive first.":
            "アーカイブが満杯です（{} 件）。\n先にアーカイブから何かを削除してください。",
        "You already have {} active notes — the maximum.\nArchive or delete one first.":
            "すでにアクティブなメモが {} 件あります — これが上限です。\n先にどれかをアーカイブまたは削除してください。",
        "You already have {} active notes — the maximum.":
            "すでにアクティブなメモが {} 件あります — これが上限です。",

        # ---- settings dialog ----
        "Start automatically on login": "ログイン時に自動的に起動",
        "Could not update the autostart entry in ~/.config/autostart/. Check that the folder can be written.":
            "~/.config/autostart/ の自動起動エントリを更新できませんでした。フォルダーに書き込めるか確認してください。",
        "Creates an autostart entry in ~/.config/autostart/":
            "~/.config/autostart/ に自動起動エントリを作成します",
        "Requires GNOME (gsettings). Bind a shortcut manually instead.":
            "GNOME（gsettings）が必要です。代わりに手動でショートカットを設定してください。",
        "Global shortcut for new note": "新規メモのグローバルショートカット",
        "Global shortcut for new note from clipboard":
            "クリップボードから新規メモを作成するグローバルショートカット",
        "This shortcut has no keys assigned. Set them in GNOME Settings → Keyboard → Custom Shortcuts.":
            "このショートカットにはキーが割り当てられていません。GNOME の設定 → キーボード → カスタムショートカットで設定してください。",
        "Press {} anywhere to create a new note. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "どこでも {} を押すと新しいメモを作成します。GNOME の設定 → キーボード → カスタムショートカットで変更できます。",
        "Press {} anywhere to create a note from the clipboard. Rebind it in GNOME Settings → Keyboard → Custom Shortcuts.":
            "どこでも {} を押すとクリップボードの内容からメモを作成します。GNOME の設定 → キーボード → カスタムショートカットで変更できます。",
        "Registers a GNOME shortcut ({}) to create a new note.":
            "新しいメモを作成する GNOME ショートカット（{}）を登録します。",
        "Registers a GNOME shortcut ({}) to create a note pre-filled with the clipboard contents.":
            "クリップボードの内容があらかじめ入力されたメモを作成する GNOME ショートカット（{}）を登録します。",
        "UI Scale": "UIの拡大率",
        "Scales the whole interface, text and icons (100%–200%).":
            "インターフェース全体、テキスト、アイコンを拡大縮小します（100%～200%）。",
        "Restart Sticky Notes to apply the new scale.":
            "新しい拡大率を適用するには Sticky Notes を再起動してください。",
        "Restart now": "今すぐ再起動",
        "Default font size": "デフォルトのフォントサイズ",
        "Choose Font": "フォントを選択",
        "Search fonts…": "フォントを検索…",
        "Apply to New Notes": "新しいメモに適用",
        "Note": "メモ",
        "Default size for new notes": "新しいメモのデフォルトサイズ",
        "Width": "幅",
        "Height": "高さ",
        "Background opacity": "背景の不透明度",
        "Makes the note paper see-through; text stays sharp. Applies to all current and future notes.":
            "メモの用紙を透明にします。文字はくっきりしたままです。現在と今後のすべてのメモに適用されます。",
        "Auto backup every": "自動バックアップの間隔",
        "15 minutes": "15分",
        "30 minutes": "30分",
        "1 hour": "1時間",
        "2 hours": "2時間",
        "4 hours": "4時間",
        "8 hours": "8時間",
        "12 hours": "12時間",
        "24 hours": "24時間",
        "Disabled": "無効",  # backup interval off (K-116)
        "Backup Now": "今すぐバックアップ",
        "Last backup: {}": "前回のバックアップ：{}",
        "No backup yet": "まだバックアップがありません",
        "Restore from Backup": "バックアップから復元",
        "Notes recovery": "メモの復旧",
        "Some data files could not be read.": "一部のデータファイルを読み込めませんでした。",
        'Saving failed': '保存に失敗しました',
        'Your latest changes could not be saved. Close Sticky Notes anyway?': '最新の変更を保存できませんでした。それでも Sticky Notes を閉じますか？',
        'If you continue, those changes are lost. Free up disk space or check that the folder can be written to, then try again.': '続行すると、これらの変更は失われます。ディスクの空き容量を確保するか、フォルダーに書き込めるか確認してから、もう一度お試しください。',
        'Your changes could not be saved to "{name}".': '変更を「{name}」に保存できませんでした。',
        'Check that the disk is not full and that the folder can be written to. Sticky Notes keeps trying; until it succeeds, your latest changes exist only in the open notes, so do not quit the app.': 'ディスクがいっぱいでないか、フォルダーに書き込めるかを確認してください。Sticky Notes は再試行を続けます。成功するまで、最新の変更は開いているメモの中にしかないため、アプリを終了しないでください。',
        'Backup failed': 'バックアップに失敗しました',
        'A backup could not be created in the "{name}" folder.': '「{name}」フォルダーにバックアップを作成できませんでした。',
        'Your notes themselves are saved, but this restore point is missing. Check that the disk is not full and that the folder can be written to.': 'メモ自体は保存されていますが、この復元ポイントがありません。ディスクがいっぱいでないか、フォルダーに書き込めるかを確認してください。',
        '"{name}" could not be read and no valid backup was found.':
            '「{name}」を読み込めず、有効なバックアップも見つかりませんでした。',
        'The damaged file was kept as "{kept}".':
            '破損したファイルは「{kept}」として保存されました。',
        'The damaged file was kept as "{kept}" so no data was overwritten.':
            '破損したファイルは「{kept}」として保存されたため、データは上書きされませんでした。',
        "EXPORT / IMPORT": "書き出し / 読み込み",
        "Export to JSON…": "JSONに書き出す…",
        "Import from JSON…": "JSONから読み込む…",
        "Language": "言語",
        "Language changes apply after restart.": "言語の変更は再起動後に適用されます。",
        # settings tab labels
        "General": "一般",
        "Backup": "バックアップ",
        # snapping
        "Snapping && Tray": "スナップ && トレイ",
        "Tray": "トレイ",
        "Snap to grid": "グリッドにスナップ",
        "Snap to other notes": "他のメモにスナップ",
        "Snap size to grid": "サイズをグリッドにスナップ",
        "Grid size": "グリッドサイズ",
        "Notes snap when you drop them or finish resizing. Snap to grid and snap size to grid align a note's position and size to an invisible grid; snap to other notes lines edges up with nearby notes. The grid size above sets the spacing.":
            "メモはドロップ時やサイズ変更完了時にスナップします。「グリッドにスナップ」と「サイズをグリッドにスナップ」はメモの位置とサイズを見えないグリッドに合わせます。「他のメモにスナップ」は近くのメモと端をそろえます。上のグリッドサイズが間隔を設定します。",

        # ---- about dialog ----
        "About Sticky Notes": "Sticky Notes について",
        "Version {}": "バージョン {}",
        "A lightweight sticky notes application\nfor Ubuntu desktop.\n\nBuilt with Python & PyQt6":
            "Ubuntuデスクトップ向けの\n軽量な付箋アプリです。\n\nPythonとPyQt6で作成",
        "View on GitHub": "GitHub で見る",
        "Made by Nikola Javorina": "制作：Nikola Javorina",
        "For the sharpest result, keep system scaling at 100% and use this.": "最も鮮明にするには、システムのスケーリングを 100% のままにして、これを使用してください。",
        "Buy me a coffee": "コーヒーをおごる",

        # ---- message boxes ----
        "Limit Reached": "上限に達しました",
        "Maximum of {} active notes reached.\nArchive or move some notes to Trash before creating new ones.":
            "アクティブなメモの上限（{} 件）に達しました。\n新しいメモを作成する前に、いくつかをアーカイブまたはゴミ箱に移動してください。",
        "Export Complete": "書き出し完了",
        "Export All": "すべて書き出す",
        "Export": "書き出す",
        "There are no archived notes to export.": "書き出せるアーカイブ済みのメモがありません。",
        "Export all archived notes to a JSON file.": "アーカイブ済みのメモをすべてJSONファイルに書き出します。",
        "Export writes a portable JSON file of your ACTIVE notes (to move to "
        "another computer or re-import). Import always brings notes in as active. "
        "To export archived notes, use \"Export All\" in the Manager's Archive tab.":
            "書き出しはアクティブなメモの持ち運び可能なJSONファイルを作成します"
            "（他のコンピューターへの移動や再読み込み用）。読み込みでは常に"
            "メモがアクティブとして追加されます。アーカイブ済みのメモを書き出す"
            "には、マネージャーのアーカイブタブにある「すべて書き出す」を"
            "使用してください。",
        "Import Complete": "読み込み完了",
        "Import Failed": "読み込みに失敗しました",
        "Import — Limit Reached": "読み込み — 上限に達しました",
        "Could not read export file:\n{}": "書き出しファイルを読み込めませんでした：\n{}",
        "You already have {} active notes — the maximum.\nMove some notes to Trash before importing.":
            "すでにアクティブなメモが {} 件あります — これが上限です。\n読み込む前にいくつかをゴミ箱に移動してください。",

        # ---- notifications ----
        "Sticky Notes — Reminder": "Sticky Notes — リマインダー",
        "Snooze 10 min": "10分スヌーズ",

        # ---- settings: Note tab (auto-contrast + clean mode) ----
        "Adjust text & icon colour to note background":
            "メモの背景に合わせて文字とアイコンの色を調整",
        "Dark notes get light icons and text automatically. Turn off to keep the classic dark ink.":
            "暗い色のメモには自動的に明るいアイコンと文字が使われます。オフにすると従来の暗いインクのままになります。",
        "Auto-hide toolbar and header until you hover the note":
            "メモにカーソルを合わせるまでツールバーとヘッダーを自動的に非表示",
        "Note border": "メモの枠線",
        "Off": "オフ",
        "Always": "常に",
        "Auto (light notes only)": "自動（明るいメモのみ）",
        "Auto shows a border only on light notes, where it helps them stand out from a light background.":
            "自動は明るいメモにのみ枠線を表示し、明るい背景から目立たせるのに役立ちます。",
        "Notes show only their text at rest; hover the top of a note to bring the controls back. "
        "A single click on the header keeps the controls up and lets you nudge the note with the arrow keys; click elsewhere to hide them again. "
        "Double-click a note's header to keep its controls open while you edit it; "
        "double-click again to hand that note back to auto-hide.":
            "メモは通常時には文字のみを表示します。メモの上部にカーソルを合わせるとコントロールが戻ります。"
            "ヘッダーを一度クリックするとコントロールが表示されたままになり、矢印キーでメモを動かせます。"
            "他の場所をクリックすると再び非表示になります。"
            "メモのヘッダーをダブルクリックすると編集中はコントロールが開いたままになり、"
            "もう一度ダブルクリックすると自動非表示に戻ります。",
        "Code block": "コードブロック",
        "Inline code": "インラインコード",
        "Enable code blocks": "コードブロックを有効化",
        "Adds code-block { } and inline-code buttons to the toolbar, and enables their shortcuts (Ctrl+M for inline code, Ctrl+Shift+M for a code block). Niche — off by default.":
            "ツールバーにコードブロック { } とインラインコードのボタンを追加し、そのショートカット"
            "（インラインコードは Ctrl+M、コードブロックは Ctrl+Shift+M）を有効にします。"
            "ニッチな機能のため、デフォルトではオフです。",

        # ---- settings: appearance (theme) ----
        "Appearance": "外観",
        "Window theme": "ウィンドウのテーマ",
        "Theme": "テーマ",
        "Light": "ライト",
        "Dark": "ダーク",
        "Auto": "自動",
        "Dark from": "ダーク開始",
        "until": "終了",
        "Auto switches to Dark between these times; the theme changes within a minute of each boundary. The tray's Toggle theme then lasts only until the next boundary.":
            "自動はこの時間帯にダークへ切り替わります。テーマは各境界から1分以内に変わります。"
            "トレイの「テーマを切り替え」はその場合、次の境界までのみ有効です。",
        "Sets the look of the app's windows, menus and notes. Switching to Dark gives every note without its own dark colour a dark default; each note keeps separate colours for Light and Dark, so switching back restores the light one. Notes and the main windows recolour instantly; a few helper windows (About, the shortcut list) update the next time you open them — no restart needed.":
            "アプリのウィンドウ、メニュー、メモの見た目を設定します。ダークに切り替えると、"
            "独自のダーク色を持たないメモにはデフォルトのダーク色が適用されます。"
            "各メモはライトとダークで別々の色を保持するため、戻すとライトの色に戻ります。"
            "メモと主要なウィンドウは即座に配色が変わり、一部の補助ウィンドウ"
            "（このアプリについて、ショートカット一覧）は次回開いたときに更新されます"
            " — 再起動は不要です。",

        # ---- settings: tray scroll ----
        "Scroll the tray icon to bring notes to front":
            "トレイアイコンをスクロールしてメモを前面に",
        "Scroll up on the tray icon to raise your visible notes above "
        "other windows. Pinned notes are unaffected.":
            "トレイアイコンを上にスクロールすると、表示中のメモが他のウィンドウより"
            "前面に上がります。ピン留めされたメモには影響しません。",

        # ---- settings: Backup tab + restore dialogs ----
        "Backups": "バックアップ",
        'Backups save copies of ALL your notes (active, archived and trash) in a backups folder on this computer. "Backup Now", the auto-backup interval and the daily auto-backup each add a new restore point; an automatic one is skipped when nothing has changed. The 5 most recent are kept, plus the last one from each of the 5 most recent days. "Restore from Backup…" lets you pick which one to go back to (this overwrites your current notes).': 'バックアップは、すべてのメモ（アクティブ、アーカイブ、ゴミ箱）のコピーを、このコンピューター上の backups フォルダーに保存します。「今すぐバックアップ」、自動バックアップの間隔、毎日の自動バックアップは、それぞれ新しい復元ポイントを追加します（何も変更がない場合、自動バックアップはスキップされます）。直近5件に加えて、直近5日間それぞれの最終バックアップが保持されます。「バックアップから復元…」では戻す先を選べます（現在のメモは上書きされます）。',
        "Restore from Backup…": "バックアップから復元…",
        "Restore your notes from an earlier backup": "以前のバックアップからメモを復元",
        'The 5 most recent backups, plus the last one from each of the 5 most recent days. Restoring overwrites your current notes and cannot be undone — press "Backup Now" first if you want to keep them.':
            '直近5件のバックアップと、直近5日間それぞれの最終バックアップです。復元すると現在のメモが上書きされ、元に戻せません — 保持したい場合は先に「今すぐバックアップ」を押してください。',
        "No backups yet.": "まだバックアップがありません。",
        "(latest)": "（最新）",
        "Restore selected": "選択項目を復元",
        "Replace your current notes with the backup from {}?\n\n"
        "This overwrites your current notes and cannot be undone. "
        "Use \"Backup Now\" first if you want to keep them.":
            "現在のメモを {} のバックアップに置き換えますか？\n\n"
            "この操作は現在のメモを上書きし、元に戻せません。"
            "保持したい場合は先に「今すぐバックアップ」を使用してください。",
        "Restore complete": "復元完了",
        "Restore failed": "復元に失敗しました",
        "Your notes were restored from the selected backup.":
            "選択したバックアップからメモが復元されました。",
        "That backup could not be restored.": "そのバックアップを復元できませんでした。",
        "\"{name}\" could not be read and was restored from the backup of {when}.":
            "「{name}」を読み込めなかったため、{when} のバックアップから復元しました。",

        # ---- keyboard shortcuts (tray + cheat-sheet) ----
        "Keyboard shortcuts…": "キーボードショートカット…",
        "Keyboard shortcuts": "キーボードショートカット",

        # ---- cheat-sheet rows and hints (review K-100) ----
        "New note": "新しいメモ",
        "New note from clipboard": "クリップボードから新しいメモ",
        "Always on top": "常に最前面",
        "Lock / unlock": "ロック / ロック解除",
        "Duplicate": "複製",
        "Export…": "書き出す…",
        "Move to trash": "ゴミ箱に移動",
        "Move note": "メモを移動",
        "Bold / Italic / Underline / Strikethrough": "太字 / 斜体 / 下線 / 取り消し線",
        "Font size": "フォントサイズ",
        "Move checklist item ↑ / ↓": "チェックリスト項目を移動 ↑ / ↓",
        "Indent list / checklist item": "リスト / チェックリスト項目をインデント",
        "Outdent list / checklist item": "リスト / チェックリスト項目のインデントを戻す",
        "Exit code block": "コードブロックを終了",
        "Keyboard shortcuts (this window)": "キーボードショートカット（このウィンドウ）",
        "Close dialog / manager": "ダイアログ / マネージャーを閉じる",

        # ---- F1 keycap names — as this language's texts name the keys (review K-111) ----
        "Ctrl": "Ctrl",
        "Shift": "Shift",
        "Enter": "Enter",
        "Click the note's header first": "先にメモのヘッダーをクリック",
        "Makes it a sub-item of the one above": "上の項目のサブ項目にします",
        "Plain Ctrl+V keeps the source formatting": "通常の Ctrl+V は元の書式を保持します",
        "Starts a plain line below; plain Enter stays in the block": "下に通常の行を開始します。通常の Enter はブロック内に留まります",
        "Turn these on or off in Settings.": "設定でオン・オフを切り替えられます。",
        # ---- cheat-sheet tabs + section notes (translated via tr(title), so the
        # AST scan in test_i18n_hr_complete can't see them — that test checks the
        # shortcuts catalog explicitly instead) ----
        "Global": "グローバル",
        "Text & lists": "テキストとリスト",
        "Code": "コード",
        "Windows": "ウィンドウ",
        "These act on the note you are using right now.":
            "現在使用しているメモに対して機能します。",
        "These only do anything while \"Enable code blocks\" is on (Settings → Note).":
            "これらは「コードブロックを有効化」がオンのときのみ機能します（設定 → メモ）。",

        # ---- export: PNG ----
        "Image (.png)": "画像 (.png)",
        "PNG image (*.png)": "PNG画像 (*.png)",
    },
}
