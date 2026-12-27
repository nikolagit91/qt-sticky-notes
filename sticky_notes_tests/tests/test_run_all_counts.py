"""run_all.sh only says "all green" when EVERY test ran and passed (review
2026-11 K-115).

The parallel runner hands tests to xargs. When one of xargs' worker shells
dies by a signal (OOM killer, a stray kill, a failed fork under load), xargs
stops starting the rest — and the runner, counting only the results it got,
printed "1 PASS, 0 FAIL" and exited 0 with most of the suite never run.

It also stops a test that hangs (O-38): the app traps SIGTERM/SIGINT and quits
through the Qt event loop, so a test stuck in a Python loop ignores both — with
no per-test limit it held the whole run (and Ctrl+C) until a manual kill -9.

Runs the REAL run_all.sh on a throw-away repo of tiny tests.
"""
import os, sys, shutil, signal, subprocess, tempfile, atexit, time

_HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(os.path.dirname(_HERE), "run_all.sh")
_SB = tempfile.mkdtemp(prefix="sn_runall_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}")
    if not cond: fails.append(name)

OK = 'print("ok")\n'
BAD = 'import sys; print("no"); sys.exit(1)\n'
# Kills the shell xargs started for it (`bash -c 'run_one …'`), found by name up
# the parent chain — not by a fixed depth, which a wrapper (timeout, O-38) shifts.
KILLER = '''import os, signal
pid = os.getppid()
while pid > 1 and b"run_one" not in open(f"/proc/{pid}/cmdline", "rb").read():
    pid = int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1])
assert pid > 1, "worker shell not found"
os.kill(pid, signal.SIGKILL)
'''

# Hangs like a test stuck in a loop under the app: TERM and INT are ignored.
HANG = '''import signal, time
signal.signal(signal.SIGTERM, signal.SIG_IGN); signal.signal(signal.SIGINT, signal.SIG_IGN)
print("hanging", flush=True)
while True: time.sleep(0.2)
'''


def fake_repo(name, tests):
    root = os.path.join(_SB, name)
    tdir = os.path.join(root, "sticky_notes_tests", "tests")
    os.makedirs(tdir)
    shutil.copy(RUNNER, os.path.join(root, "sticky_notes_tests", "run_all.sh"))
    for fn, body in tests.items():
        open(os.path.join(tdir, fn), "w").write(body)
    os.makedirs(os.path.join(root, "logs"))
    return root


def log_of(root, test):
    return os.path.join(root, "logs", "sn_test_" + test[:-3] + ".log")


def run(root, jobs, limit=120, **extra):
    """Run the runner; if it is still going after `limit` s, kill its whole
    session and return rc None (so a hanging runner fails this test, not hangs it)."""
    logs = os.path.join(root, "logs")
    # not the real suite's /tmp logs; TMPDIR: a killed worker can't remove its test's HOME
    env = dict(os.environ, JOBS=str(jobs), SN_TEST_LOGS=logs, TMPDIR=root, **extra)
    p = subprocess.Popen([os.path.join(root, "sticky_notes_tests", "run_all.sh")], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         start_new_session=True)
    try:
        out, _ = p.communicate(timeout=limit)
        return p.returncode, out
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
        return None, out + f"\n[runner still running after {limit} s — killed by the test]"


def procs_from(root):
    """PIDs running inside the fake repo (leftover test processes). By working
    directory: the runner starts tests by a RELATIVE path, so their command
    line never names the repo."""
    found = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.readlink(f"/proc/{pid}/cwd").startswith(root):
                found.append(int(pid))
        except OSError:
            pass
    return found


names = [f"test_k115_{c}.py" for c in "abcdefg"]

root = fake_repo("green", {**{n: OK for n in names[:3]}, "golden_suite.py": OK})
rc, out = run(root, 2)
check("all pass → exit 0", rc == 0, out[-300:])
check("all pass → 4 PASS counted", "UKUPNO: 4 PASS, 0 FAIL" in out, out[-300:])
# O-34: logs go where SN_TEST_LOGS says — else this test's fake golden_suite
# overwrote the REAL golden log in /tmp while the suite ran in parallel
gl = log_of(root, "golden_suite.py")
check("logs land in SN_TEST_LOGS (the fake golden's log is there)",
      os.path.exists(gl) and open(gl).read().strip() == "ok", gl)

# T51: the environment is separated BEFORE dbus-run-session. A test setting HOME
# itself is too late: dconf reads through the test's HOME but writes through
# dconf-service, which the private bus starts with the HOME it was given.
SHOW_ENV = """import os
print("HOME", os.environ["HOME"]); print("BACKEND", os.environ.get("GSETTINGS_BACKEND"))
print("XDG", [k for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME") if k in os.environ])
"""
root = fake_repo("env", {names[0]: SHOW_ENV, names[1]: SHOW_ENV, "golden_suite.py": OK})
user_home = os.path.join(root, "user_home"); os.makedirs(user_home)
rc, out = run(root, 2, HOME=user_home, XDG_CONFIG_HOME=user_home + "/.config")
seen = [dict(l.split(" ", 1) for l in open(log_of(root, n)).read().splitlines() if " " in l) for n in names[:2]]
homes = [d.get("HOME") for d in seen]
check("tests don't get the user's HOME", user_home not in homes, homes)
check("…each gets its own", homes[0] != homes[1], homes)
check("…removed afterwards", not any(os.path.exists(h) for h in homes if h != user_home), homes)
check("…and no XDG_* pointing back at the user's", [d.get("XDG") for d in seen] == ["[]", "[]"], seen)
check("GSettings writes go to memory, not dconf", [d.get("BACKEND") for d in seen] == ["memory"] * 2, seen)

root = fake_repo("red", {names[0]: OK, names[1]: BAD, names[2]: OK, "golden_suite.py": OK})
rc, out = run(root, 2)
check("a failing test → exit 1", rc == 1, out[-300:])
check("…and it is named", names[1] in out.split("PALI:")[-1], out[-300:])

for jobs in (1, 3):
    tests = {n: OK for n in names}; tests[names[1]] = KILLER; tests["golden_suite.py"] = OK
    root = fake_repo(f"killed{jobs}", tests)
    # a log left over from an earlier run, for a test that will never start
    open(log_of(root, names[-1]), "w").write("STALE from an earlier run\n")
    rc, out = run(root, jobs)
    check(f"JOBS={jobs}: a worker killed mid-run → not green (exit ≠ 0)", rc != 0, out[-400:])
    check(f"JOBS={jobs}: …the killed test is reported", names[1] in out.split("PALI:")[-1], out[-400:])
    check(f"JOBS={jobs}: …no 'N PASS, 0 FAIL' line", ", 0 FAIL" not in out, out[-400:])
    if jobs == 1:   # with one worker nothing after the killed test starts
        # O-34: a test that never started must not show an earlier run's log
        check(f"JOBS=1: …a never-started test's old log is emptied", open(log_of(root, names[-1])).read() == "",
              open(log_of(root, names[-1])).read())

# O-38: a hanging test is stopped after SN_TEST_TIMEOUT, reported, and leaves nothing behind
root = fake_repo("hang", {names[0]: OK, names[1]: HANG, names[2]: OK, "golden_suite.py": OK})
t0 = time.monotonic()
rc, out = run(root, 2, limit=40, SN_TEST_TIMEOUT="3")
took = time.monotonic() - t0
check("a hanging test → the run still ends, not green (exit 1)", rc == 1, out[-400:])
check("…soon after the limit (3 s), not at the test's own 40 s guard", took < 20, round(took, 1))
check("…the hanging test is named as timed out",
      any(names[1] in l and "vrijeme" in l for l in out.splitlines()), out[-400:])
check("…the other tests still ran and passed", "UKUPNO: 3 PASS, 1 FAIL" in out, out[-400:])
check("…its log says why it stopped", "prekinut" in open(log_of(root, names[1])).read(),
      open(log_of(root, names[1])).read())
time.sleep(0.5)
left = procs_from(root)
check("…and no process of it is left running", not left, left)
for pid in left:            # never leave a hung process behind, even on failure
    try: os.kill(pid, signal.SIGKILL)
    except OSError: pass

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
