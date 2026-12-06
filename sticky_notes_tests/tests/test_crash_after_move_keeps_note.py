"""K-121 (review 2026-12, prolaz 4): prekid odmah nakon premještanja bilješke.

Smeće/arhiva su se pisali ODMAH, a aktivne bilješke tek kroz save_notes (1 s).
Pad / nestanak struje / kill -9 u toj sekundi (izmjereno, p4/probe_kill.log):
- vrati iz smeća / iz arhive → bilješke nema NIGDJE (izgubljena);
- u smeće / u arhivu → ista bilješka i aktivna i u smeću/arhivi; vrati li je
  korisnik, dva prozora iste bilješke, a spremi se samo jedan (dup_id).
Sad se obje datoteke pišu odmah, redom koji pri prekidu između njih ostavlja
DUPLIKAT, nikad gubitak; učitavanje duplikat razriješi (aktivna > arhiva > smeće).

Pravi prekid: podproces radi pravu radnju (app.restore_from_trash … kao gumbi
Managera) i 0,3 s kasnije sam sebi pošalje SIGKILL. Zatim novi podproces učita
podatke kao pri pokretanju.
"""
import sys, os, json, time, tempfile, shutil, subprocess, signal

MODE = sys.argv[1] if len(sys.argv) > 1 else "test"
HERE = os.path.abspath(__file__)

def files(home):
    d = os.path.join(home, ".local", "share", "sticky_notes")
    return d, {k: os.path.join(d, v) for k, v in
               (("aktivne", "notes.json"), ("smeće", "closed.json"), ("arhiva", "archived.json"))}

def rec(i, t):
    return {"id": i, "content": t, "content_type": "", "geometry": [100, 100, 300, 200]}

if MODE != "test":
    # ── podproces: prava aplikacija u sandboxu ─────────────────────────────────
    home = sys.argv[2]
    os.environ["HOME"] = home
    os.environ["XDG_CONFIG_HOME"] = os.path.join(home, ".config")
    os.environ["XDG_DATA_HOME"] = os.path.join(home, ".local", "share")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
    from PyQt6.QtWidgets import QMessageBox
    QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
    from PyQt6.QtCore import QTimer
    from sticky_notes.app import StickyNotesApp
    app = StickyNotesApp(sys.argv[:1])
    if MODE == "load":
        print("LOAD", json.dumps({"aktivne": sorted(app.notes),
                                  "smeće": sorted(d.get("id") for d in app.trash_notes),
                                  "arhiva": sorted(d.get("id") for d in app.archived_notes)}), flush=True)
        sys.exit(0)
    act = sys.argv[3]
    # run_mid: prekid TOČNO između dva zapisa — prvi zapis datoteke (bilo koje)
    # prođe, DRUGI ubije proces. Tako test čuva i redoslijed, ne samo kraj.
    writes = []
    def arm():
        for name in ("_do_save", "_save_trash_notes", "_save_archived_notes"):
            real = getattr(app, name)
            def w(*a, _real=real, **k):
                writes.append(1)
                if len(writes) == 2:
                    os.kill(os.getpid(), signal.SIGKILL)
                return _real(*a, **k)
            setattr(app, name, w)
    def do():
        if MODE == "run_mid":
            arm()
        if act == "vrati_iz_smeća":   app.restore_from_trash(app.trash_notes[0])
        elif act == "vrati_iz_arhive": app.unarchive_note(app.archived_notes[0])
        elif act == "u_smeće":         app.move_note_to_trash("A")
        elif act == "u_arhivu":        app.archive_note("A")
        elif act == "arhiva_u_smeće":  app.archive_to_trash(app.archived_notes[0])
        print("RADNJA", flush=True)
        QTimer.singleShot(300, lambda: os.kill(os.getpid(), signal.SIGKILL))
    QTimer.singleShot(300, do)
    app.exec()
    sys.exit(3)                                   # ne smije stići ovamo

# ── test ───────────────────────────────────────────────────────────────────────
fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def sandbox(aktivne, smece, arhiva):
    home = tempfile.mkdtemp(prefix="sn_test_")
    d, f = files(home); os.makedirs(d)
    for k, v in (("aktivne", aktivne), ("smeće", smece), ("arhiva", arhiva)):
        json.dump(v, open(f[k], "w", encoding="utf-8"))
    open(os.path.join(d, "settings.json"), "w").write("{}")
    return home

def child(*args):
    env = dict(os.environ); env.pop("DISPLAY", None); env.pop("WAYLAND_DISPLAY", None)
    # vlastita D-Bus sesija: inače bi drugi podproces bio „drugi primjerak” i izašao
    return subprocess.run(["dbus-run-session", "--", sys.executable, "-u", HERE, *args],
                          env=env, capture_output=True, text=True, timeout=120)

def on_disk(home):
    _, f = files(home)
    return {k: sorted(d.get("id") for d in json.load(open(p, encoding="utf-8"))) for k, p in f.items()}

def loaded(home):
    out = child("load", home).stdout
    line = next((l for l in out.split("\n") if l.startswith("LOAD ")), None)
    return json.loads(line[5:]) if line else None

def where(state, nid):
    return [k for k in ("aktivne", "smeće", "arhiva") if nid in state[k]]

START = ([rec("A", "AAA")], [rec("B", "BBB")], [rec("C", "CCC")])
CASES = [("vrati_iz_smeća", "B", "aktivne"), ("vrati_iz_arhive", "C", "aktivne"),
         ("u_smeće", "A", "smeće"), ("u_arhivu", "A", "arhiva"), ("arhiva_u_smeće", "C", "smeće")]
for act, nid, goal in CASES:
    print(f"{act} ({nid}) pa SIGKILL 0,3 s kasnije")
    home = sandbox(*START)
    r = child("run", home, act)
    check(f"{act}: radnja izvršena, proces ubijen", "RADNJA" in r.stdout and r.returncode != 3)
    disk = on_disk(home)
    check(f"{act}: bilješka {nid} na disku nije izgubljena", where(disk, nid) != [])
    st = loaded(home)
    check(f"{act}: nakon ponovnog pokretanja {nid} točno na jednom mjestu: {goal}",
          st is not None and where(st, nid) == [goal])
    shutil.rmtree(home, ignore_errors=True)

    print(f"{act} ({nid}) — prekid TOČNO između dva zapisa")
    home = sandbox(*START)
    r = child("run_mid", home, act)
    check(f"{act}: proces ubijen usred radnje", "RADNJA" not in r.stdout and r.returncode != 3)
    check(f"{act}: bilješka {nid} na disku nije izgubljena", where(on_disk(home), nid) != [])
    st = loaded(home)
    check(f"{act}: nakon ponovnog pokretanja {nid} točno na jednom mjestu",
          st is not None and len(where(st, nid)) == 1)
    shutil.rmtree(home, ignore_errors=True)

print("Duplikat ostao od prekida između dva zapisa → razriješi se pri učitavanju")
home = sandbox([rec("A", "AAA")], [rec("A", "AAA"), rec("C", "CCC"), rec("T", "TTT")],
               [rec("C", "CCC"), rec("A", "AAA")])
st = loaded(home)
check("aktivna ima prednost pred smećem i arhivom", st is not None and where(st, "A") == ["aktivne"])
check("arhiva ima prednost pred smećem", st is not None and where(st, "C") == ["arhiva"])
check("ostalo netaknuto", st is not None and st["smeće"] == ["T"])
shutil.rmtree(home, ignore_errors=True)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
