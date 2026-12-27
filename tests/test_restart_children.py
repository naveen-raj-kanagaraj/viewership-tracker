"""A restart in place stops the rankings job it started and nothing else (27 Dec: three left-over jobs held 12 GB and the
server ran out of memory). Run: python tests/test_restart_children.py"""
import json, os, subprocess, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import autoupdate, events
if not os.path.isdir("/proc"):
    print("SKIPPED: no /proc here")
    sys.exit(0)
job = [sys.executable, "-c", "import time; time.sleep(60)  # from tracker import ranks; ranks._child()"]
mine, mine2 = subprocess.Popen(job), subprocess.Popen(job)
other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
# another tracker's job (not this process's child) is left alone
shell = subprocess.Popen([sys.executable, "-c", "import json, os, subprocess; p = subprocess.Popen(json.loads(os.environ['JOB'])); print(p.pid, flush=True); p.wait()"],
                         stdout=subprocess.PIPE, text=True, env={**os.environ, "JOB": json.dumps(job)})
theirs = int(shell.stdout.readline())
time.sleep(.5)
alive = lambda pid: os.path.exists(f"/proc/{pid}") and open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0] != "Z"
calls = []
os.execv = lambda *a: calls.append((alive(mine.pid), alive(mine2.pid)))
autoupdate._on_air = lambda: False
events.save_for_restart = lambda *a, **k: None
try:
    autoupdate._restart("test")
    assert mine.wait(5) == -9 and mine2.wait(5) == -9
    assert len(calls) == 1
    assert alive(other.pid) and alive(theirs) and alive(shell.pid)
finally:
    for p in (mine, mine2, other):
        p.kill()
    os.kill(theirs, 9)
    shell.wait(5)
print("RESTART CHILDREN OK")
