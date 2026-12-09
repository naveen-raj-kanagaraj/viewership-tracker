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
print("MEM GUARD OK")
