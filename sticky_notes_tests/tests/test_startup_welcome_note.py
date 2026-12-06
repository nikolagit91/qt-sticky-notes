"""T2 (review 2026-12, prolaz 4): prazna bilješka pri pokretanju — kada da, kada ne.

Pravilo (app.__init__): bez bilježaka se otvori jedna prazna — OSIM kad se
bilješke nisu mogle učitati (oštećen notes.json bez valjanog backupa): tada
nova bilješka ne smije izgledati kao da je to sve što imaš.
Preživjeli mutanti (P056, P090, P091) mijenjaju `_notes_load_failed` / „ok” iz
_read_json_list — nijedan test nije pokretao aplikaciju na prvom pokretanju ni
s praznim / oštećenim notes.json i provjeravao ovo.

Svaki slučaj u svom podprocesu (svaki je zasebno pokretanje aplikacije).
"""
import sys, os, json, tempfile, shutil, subprocess

HERE = os.path.abspath(__file__)
if len(sys.argv) > 1:
    home = sys.argv[1]
    os.environ["HOME"] = home
    os.environ["XDG_CONFIG_HOME"] = os.path.join(home, ".config")
    os.environ["XDG_DATA_HOME"] = os.path.join(home, ".local", "share")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
    from PyQt6.QtWidgets import QMessageBox
    QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
    from sticky_notes.app import StickyNotesApp
    app = StickyNotesApp(sys.argv[:1])
    print("STANJE", json.dumps({"n": len(app.notes), "failed": app._notes_load_failed,
                                "texts": sorted(n.text_edit.toPlainText() for n in app.notes.values())}))
    sys.exit(0)

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def start(notes_json=None, backup=None):
    home = tempfile.mkdtemp(prefix="sn_test_")
    d = os.path.join(home, ".local", "share", "sticky_notes"); os.makedirs(d)
    if notes_json is not None:
        open(os.path.join(d, "notes.json"), "w", encoding="utf-8").write(notes_json)
    if backup is not None:
        b = os.path.join(d, "backups"); os.makedirs(b)
        for pre, data in (("notes", backup), ("archived", []), ("closed", [])):
            json.dump(data, open(os.path.join(b, f"{pre}-2026-12-01_10-00-00.bak"), "w"))
    env = dict(os.environ); env.pop("DISPLAY", None); env.pop("WAYLAND_DISPLAY", None)
    r = subprocess.run(["dbus-run-session", "--", sys.executable, "-u", HERE, home],
                       env=env, capture_output=True, text=True, timeout=120)
    shutil.rmtree(home, ignore_errors=True)
    line = next((l for l in r.stdout.split("\n") if l.startswith("STANJE ")), None)
    return json.loads(line[7:]) if line else None

s = start()
check("prvo pokretanje (nema notes.json): jedna prazna bilješka",
      s is not None and s["n"] == 1 and s["texts"] == [""] and s["failed"] is False)
s = start("[]")
check("prazan popis bilješki: jedna prazna bilješka", s is not None and s["n"] == 1 and not s["failed"])
NOTE = '[{"id": "x", "content": "MOJA", "geometry": [100, 100, 300, 200]}]'
s = start(NOTE)
check("ima bilješki: učitane, bez dodatne prazne", s is not None and s["texts"] == ["MOJA"] and not s["failed"])
s = start("{oštećeno")
check("oštećen notes.json, nema backupa: NIJEDNA bilješka (ne prazna kao da je to sve)",
      s is not None and s["n"] == 0 and s["failed"] is True)
s = start("{oštećeno", backup=[{"id": "b", "content": "IZ BACKUPA", "geometry": [100, 100, 300, 200]}])
check("oštećen notes.json, backup postoji: vraćeno iz backupa, bez prazne",
      s is not None and s["texts"] == ["IZ BACKUPA"] and s["failed"] is True)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
