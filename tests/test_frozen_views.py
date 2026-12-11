"""YouTube froze Techno Gamerz's view counter 7-11 Dec 2026 and added +62.5M on the 12th: the day's gain is the jump
spread over the frozen days, not 62.5M in one day."""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tracker.ytextra import frozen_start

V = [10, 17139569484, 17139569484, 17139569484, 17139569484, 17139569484, 17202027185]
L = [("yt:x", f"2026-12-{6 + i:02d}", 54200000, v) for i, v in enumerate(V)]
a = frozen_start(L, 1, 3)
assert a[1] == "2026-12-07", a
gain = (L[-1][3] - a[3]) / 5
assert 12_400_000 < gain < 12_600_000, gain
# normal channel: the last two snapshots
N = [("yt:y", "2026-12-10", 1, 100), ("yt:y", "2026-12-11", 1, 150), ("yt:y", "2026-12-12", 1, 210)]
assert frozen_start(N, 1, 3)[1] == "2026-12-11"
# no change at all: stays the last pair (gain 0)
Z = [("yt:z", "2026-12-10", 1, 5), ("yt:z", "2026-12-11", 1, 5), ("yt:z", "2026-12-12", 1, 5)]
assert frozen_start(Z, 1, 3)[1] == "2026-12-11"
print("ok frozen views")

# the SQL version (gain_rows / gain_of) used by the hub lists and the daily charts
from datetime import datetime, timedelta
from tracker import ytextra, store, events
c = ytextra._db()
today = datetime.now(events.REPORT_TZ).date()
D = lambda k: (today - timedelta(days=k)).strftime("%Y-%m-%d")
with store._lock:
    for k, v in enumerate([17139569484] * 5 + [17202027185]):                  # frozen 5 days, then the catch-up
        c.execute("INSERT INTO sc_chstats VALUES (?,?,?,?,?,?)", (D(5 - k), "yt:TG", 54200000, v, 1, 0))
    for k, (s_, v) in enumerate([(2740000, 1000000), (2740000, 1000060), (2750000, 1000130)]):   # normal channel
        c.execute("INSERT INTO sc_chstats VALUES (?,?,?,?,?,?)", (D(2 - k), "yt:SN", s_, v, 1, 0))
    for k, s_ in enumerate([900, 10464616]):                                     # subscriber misread (hidden -> number)
        c.execute("INSERT INTO sc_chstats VALUES (?,?,?,?,?,?)", (D(1 - k), "yt:BAD", s_, 10 + k, 1, 0))
    c.commit()
g = ytextra._latest_gains()
assert 12_400_000 < g["yt:TG"][0] < 12_600_000, g["yt:TG"]
assert g["yt:SN"] == (70, 10000), g["yt:SN"]
assert g["yt:BAD"][1] is None, g["yt:BAD"]
assert ytextra._prev_gains()["yt:SN"] == (60, 0)
print("ok gains sql")
