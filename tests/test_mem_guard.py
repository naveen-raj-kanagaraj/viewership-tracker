"""Low memory: speed caches emptied under 3 GB free; under MEM_RESTART_MB a clean restart in place (never in the
first 15 minutes), instead of the OOM killer after the site has thrashed (9 Dec). Run: python3 tests/test_mem_guard.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/m.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import scene, autoupdate, ranks
scene._db()
called = []
autoupdate._restart = lambda why: called.append(why)
m = scene.mem_guard()
assert m.get("rss_mb") and m.get("available_mb") and not called           # plenty free: nothing happens
scene.MEM_RESTART_MB = 10 ** 9
autoupdate._BOOT = time.time()
scene.mem_guard()
assert not called                                                           # just started: no restart loop
autoupdate._BOOT = time.time() - 1000
ranks._TOPM["x"] = 1
real = open
scene.mem_guard()
assert called and called[0].startswith("memory low"), called
# date-range sums: at most RNG_KEEP ranges, the newest kept (9 Dec: every range ever asked stayed in memory)
for i in range(30):
    ranks._rng_put((f"2026-11-{i % 28 + 1:02d}", f"x{i}"), {"a": i})
    time.sleep(0.001)
assert len(ranks._RNG) == ranks.RNG_KEEP and ("2026-11-02", "x29") in ranks._RNG
print("MEM GUARD OK")
# who holds the memory: this process is listed, by name only
b = scene.big_processes(min_mb=1)
assert any(n.endswith("(tracker)") and mb > 0 for n, mb in b), b
assert all("/" not in n for n, _ in b), b
print("BIG PROCESSES OK")
