"""The 2-second counter survives a failed round and is started again when it hangs (28 Dec: it was gone after a restart
and Skyesports Championship's page said DELAYED all broadcast). Run: python tests/test_live_counter.py"""
import os, sys, tempfile, threading, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/c.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events
n = {"ev": 0, "tick": 0}
hang = threading.Event()


def evs():
    n["ev"] += 1
    if n["ev"] == 1:
        raise RuntimeError("interrupted")                # one failed database read
    return {"x": {"key": "x", "active": True}}


def tick(ev):
    n["tick"] += 1
    if n["tick"] == 2:
        hang.wait(30)                                    # a round that never ends


def wait(f, s=6):
    t = time.time()
    while not f() and time.time() - t < s:
        time.sleep(.02)
    return f()


events.events, events.fast_tick, events.FAST_SEC, events.FAST_STUCK = evs, tick, .05, 1
events._LIVE["x"] = {"v": {}}
threading.Thread(target=events.watch_fast, args=(.1,), daemon=True).start()
assert wait(lambda: n["tick"] >= 1), n                   # the failed first round didn't end it
assert "interrupted" in events.FASTLOOP["error"]
assert wait(lambda: n["tick"] >= 5) and events.FASTLOOP["restarts"] == 1, (n, events.FASTLOOP)
hang.set()
time.sleep(.5)
assert sum(t.name == "live-counter" for t in threading.enumerate()) == 1    # the hung one stopped, one is left
print("LIVE COUNTER OK")
