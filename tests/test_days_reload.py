"""A new day-sums file loads in the background while answers use the one already loaded (8 Dec, 05:00 IST: 'top
streamer yesterday' gave up waiting on the reload). Run: python3 tests/test_days_reload.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/d.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, scene, ranks
scene._db()
ranks._save_days("2026-12-01", "2026-12-07", {"2026-12-07": {"yt:a": {"GTA V": (100.0, 50, 60)}}})
d1 = ranks._days()
assert d1["days"]["2026-12-07"]["yt:a"]["GTA V"][0] == 100.0             # first load: right away
time.sleep(1.1)
import pickle                                     # written by the rankings job's own process
p_ = ranks._days_path()
with open(p_ + ".tmp", "wb") as f:
    pickle.dump({"from": "2026-12-01", "to": "2026-12-08", "at": time.time(), "days": {"2026-12-08": {"yt:a": {"GTA V": (200.0, 50, 60)}}}}, f)
os.replace(p_ + ".tmp", p_)
d2 = ranks._days()
assert d2 is d1                                                           # the old one while the new one loads
for _ in range(50):
    if not ranks._PD.get("loading") and ranks._days()["to"] == "2026-12-08":
        break
    time.sleep(.1)
assert ranks._days()["to"] == "2026-12-08", ranks._days()["to"]
print("DAYS RELOAD OK")
