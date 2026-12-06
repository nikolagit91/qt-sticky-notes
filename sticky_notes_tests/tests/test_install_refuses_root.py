"""install.sh odbija rad kao root (sudo ./install.sh) — 2026-12-04.

Korisnik je na laptopu tri puta pokrenuo `sudo ./install.sh` (auth.log). Pod
sudo je HOME=/root, pa su kod, podaci, start.sh, ikona i autostart završili u
rootovom homeu, a aplikacija je radila kao root; u korisnikov home nije stiglo
ništa → nakon brisanja ~/.local/share/sticky_notes nije bilo ni ikone ni
pokretanja pri prijavi. Skripta sama zove sudo za apt, pa je root nikad ne treba.

Test: lažni `id` (glumi uid), lažni `sudo`/`apt-get` (samo bilježe poziv), HOME
u sandboxu, bez DISPLAY-a (skripta tada ništa ne pokreće). Ništa ne dira pravi
sustav.
"""
import os, subprocess, sys, tempfile, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INSTALL = os.path.join(ROOT, "install.sh")

fails = []
def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}")
    if not cond: fails.append(name)

def run(fake_uid):
    sb = tempfile.mkdtemp(prefix="sn_install_")
    home = os.path.join(sb, "home"); os.makedirs(home)
    fake = os.path.join(sb, "bin"); os.makedirs(fake)
    calls = os.path.join(sb, "calls.log")
    def tool(name, body):
        p = os.path.join(fake, name)
        with open(p, "w") as f: f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(p, 0o755)
    tool("id", f'[ "$1" = "-u" ] && {{ echo {fake_uid}; exit 0; }}; exec /usr/bin/id "$@"')
    tool("sudo", f'echo "sudo $*" >> {calls}; exit 0')
    tool("apt-get", f'echo "apt-get $*" >> {calls}; exit 0')
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env.update(HOME=home, PATH=fake + ":" + env.get("PATH", "/usr/bin:/bin"))
    env.pop("INSTALL_DIR", None)
    r = subprocess.run(["bash", INSTALL], env=env, capture_output=True, text=True, timeout=60)
    log = open(calls).read() if os.path.exists(calls) else ""
    installed = os.path.isdir(os.path.join(home, ".local", "share", "sticky-notes-app", "sticky_notes"))
    shutil.rmtree(sb, ignore_errors=True)
    return r, log, installed

# ── kao root (sudo ./install.sh) → odbija, ništa ne radi ─────────────────────
r, log, installed = run(0)
out = r.stdout + r.stderr
check("root: izlaz različit od 0", r.returncode != 0)
# radni install.sh je na hrvatskom, javni (qt-sticky-notes) na engleskom — isti test za oba
check("root: poruka kaže da se pokrene BEZ sudo",
      "bez sudo" in out.lower() or "without sudo" in out.lower())
check("root: nije zvao apt / sudo", log == "")
check("root: ništa nije kopirano", not installed)

# ── običan korisnik → radi kao dosad (kontrola da zaštita ne blokira sve) ────
r, log, installed = run(1000)
check("korisnik: izlaz 0", r.returncode == 0)
check("korisnik: pakete instalira preko sudo", "sudo apt-get install" in log)
check("korisnik: kod kopiran u njegov home", installed)
if r.returncode != 0:
    print(r.stdout[-1500:], r.stderr[-1500:])

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
