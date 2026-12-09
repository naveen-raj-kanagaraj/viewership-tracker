"""The per-day chart (peak, hours watched) read row by row and split into past days + today gives the same numbers
as reading everything at once. Run: python3 tests/test_daily_stream.py"""
import os, sys, tempfile, sqlite3, random
from datetime import datetime, timedelta
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/d.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import scene, events

c = sqlite3.connect(":memory:")
c.execute("CREATE TABLE t (ts INTEGER, game TEXT, viewers INTEGER, region TEXT)")
today = datetime.now(events.REPORT_TZ).date()
t0 = datetime.combine(today - timedelta(days=4), datetime.min.time(), events.REPORT_TZ).timestamp()
now = datetime.now(events.REPORT_TZ).timestamp()
random.seed(1)
ts = t0 - 3600
while ts < now:
    c.execute("INSERT INTO t VALUES (?,?,?,?)", (int(ts), "*", random.randint(1000, 90000), "in"))
    c.execute("INSERT INTO t VALUES (?,?,?,?)", (int(ts), "*", 5, "us"))
    ts += random.choice([120, 120, 130, 600])

def old(days):
    s0 = datetime.combine(today - timedelta(days=days - 1), datetime.min.time(), events.REPORT_TZ).timestamp()
    rows = c.execute("SELECT ts, viewers FROM t WHERE game=? AND ts>=? AND region=? ORDER BY ts", ("*", s0, "in")).fetchall()
    out = {}
    for i, (t, v) in enumerate(rows):
        d = datetime.fromtimestamp(t, events.REPORT_TZ).strftime("%Y-%m-%d")
        z = out.setdefault(d, {"day": d, "peak": 0, "at": t, "hw": 0.0})
        if v > z["peak"]:
            z["peak"], z["at"] = v, t
        z["hw"] += v * min(rows[i + 1][0] - t if i + 1 < len(rows) else scene.SCENE_SEC, scene.SCENE_SEC * 2) / 3600
    return [{**z, "hw": round(z["hw"])} for _, z in sorted(out.items())]

new = scene._daily(c, "t", " AND region=?", ("in",), "*", days=5)
ref = old(5)
assert [x["day"] for x in new] == [x["day"] for x in ref], (new, ref)
for a, b in zip(new, ref):
    assert a["peak"] == b["peak"] and a["at"] == b["at"], (a, b)
    assert abs(a["hw"] - b["hw"]) <= b["hw"] * 0.002 + 1, (a, b)   # the last reading before midnight: one interval
assert scene._daily(c, "t", " AND region=?", ("in",), "*", days=5) == new          # cached
print("DAILY STREAM OK")
