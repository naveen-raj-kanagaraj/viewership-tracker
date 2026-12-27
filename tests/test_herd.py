"""Many requests for the same slow data build it once (9 Dec: 11 event pages and 4 copies of yesterday's ranks were
built at the same time and held gigabytes). Run: python3 tests/test_herd.py"""
import os, sys, tempfile, threading, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/h.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import eventpage, events, ytextra

n = {"b": 0}
def fake_build(ev):
    n["b"] += 1
    time.sleep(0.5)
    out = {"key": ev["key"], "ticks": 5}
    with eventpage._cache_lock:
        prev = eventpage._cache.get(ev["key"])
        out["_still"] = bool(prev and prev[1].get("ticks") == 5)
        eventpage._cache[ev["key"]] = (time.time(), out)
    return out
eventpage._build = fake_build
eventpage._disk_load = lambda k: None
events.get = lambda k: {"key": k, "name": k}

# a cold page: five requests, one build
ts = [threading.Thread(target=eventpage.data, args=("x",)) for _ in range(5)]
[t.start() for t in ts]; [t.join() for t in ts]
assert n["b"] == 1, n

# background rebuilds of finished events: one at a time (27 Dec; events with new readings have their own two)
n["b"] = 0
for k in ("a", "b", "c", "d"):
    eventpage._cache[k] = (0, {"key": k, "ticks": 5})
    eventpage.data(k)
time.sleep(1.2)
assert n["b"] == 1, n

# an event with no new readings is kept 30 minutes
eventpage._cache["s"] = (time.time() - 60, {"key": "s", "ticks": 5, "_still": True})
n["b"] = 0
eventpage.data("s"); time.sleep(0.1)
assert n["b"] == 0, n

# the channel name map: never two builds at once
ytextra._NN_LOCK.acquire()
ytextra._nn_build()                           # returns at once, doesn't wait or build
ytextra._NN_LOCK.release()
print("HERD OK")
