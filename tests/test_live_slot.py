"""An event with new readings is rebuilt even while finished events' slow rebuilds run (27 Dec: Skyesports Championship's
page stood at 17,219 for hours, the counter had 51,798). Run: python tests/test_live_slot.py"""
import os, sys, tempfile, threading, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/l.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import eventpage as ep, events
ep.DISK = tempfile.mkdtemp()
now = time.time()
gate, built = threading.Event(), []
events.get = lambda k=None: {"key": k, "name": k}


def build(ev):
    k = ev["key"]
    if k.startswith("old"):
        gate.wait(10)
    built.append(k)
    ep._cache[k] = (time.time(), {"key": k, "ticks": 9, "updated": time.time()})


def wait(f):
    t = time.time()
    while not f() and time.time() - t < 5:
        time.sleep(.01)
    return f()


ep._build = build
for k in ("old1", "old2", "old3"):                   # finished 10 days ago, copy 4 hours old
    ep._cache[k] = (now - 4 * 3600, {"key": k, "ticks": 5, "_still": True, "updated": now - 10 * 86400})
    ep.data(k)
ep._cache["new"] = (now - 60, {"key": "new", "ticks": 5, "_still": True, "updated": now - 3600, "peak": 17219})
events._MEMT["new"] = [(now - 300, 51798, 9, 1500, 50298, 0)]    # counted after the copy was made
assert ep._has_new("new", ep._cache["new"]) and not ep._has_new("old1", ep._cache["old1"])
ep._BUILD_S["new"] = 4000                            # one slow build must not stop the next for hours
ep._cache["new"] = (now - 200, ep._cache["new"][1])
ep.data("new")
assert wait(lambda: "new" in built), built
assert not any(k.startswith("old") for k in built)
gate.set()
assert wait(lambda: len(ep._REFRESHING) == 0) and sum(k.startswith("old") for k in built) == 1, built   # one at a time
# a finished event's copy: every 3 hours, not every 30 minutes; one that ended today: every 30 minutes
built.clear()
ep._cache["old2"] = (now - 3600, {"key": "old2", "ticks": 5, "_still": True, "updated": now - 10 * 86400})
ep._cache["old4"] = (now - 3600, {"key": "old4", "ticks": 5, "_still": True, "updated": now - 8 * 3600})
ep.data("old2"); ep.data("old4")
assert wait(lambda: built == ["old4"]), built
# after a restart: the saved copy of a recent event is brought up to date first
assert ep._has_new("x", (0, {"updated": now - 6 * 3600})) and not ep._has_new("x", (0, {"updated": now - 9 * 86400}))
print("LIVE SLOT OK")
