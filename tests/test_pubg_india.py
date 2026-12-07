"""Indian Kick / Twitch days filed under Kick's 'PUBG Mobile' category are BGMI; YouTube PMGC watch parties stay PUBG
Mobile (owner, 8 Dec). Run: python3 tests/test_pubg_india.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/p.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta
from tracker import store, scene, ranks, ytextra, profiles, events
scene._db(); ytextra._db(); profiles._db()
c = store.main()
T = datetime.now(events.REPORT_TZ).date()
day = lambda n: (T - timedelta(days=n)).strftime("%Y-%m-%d")
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES (?,?,?,?,?)",
              [("kick:mrspikeyt", "kick", "mrspikeyt", 1, "IN"), ("yt:UCsnax", "youtube", "Snax Gaming", 1, "IN"),
               ("kick:pubgfan", "kick", "pubgfan", 0, "US")])
for n in (1, 2):
    c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [(day(n), "kick:mrspikeyt", "PUBG Mobile", 4000, 0, 120, 6000),
                  (day(n), "kick:mrspikeyt", "BGMI", 3000, 0, 60, 2000), (day(n), "yt:UCsnax", "PUBG Mobile", 150000, 0, 300, 500000),
                  (day(n), "kick:pubgfan", "PUBG Mobile", 500, 0, 60, 400)])
c.commit()
ranks.compute()
assert ranks._R["rows"]["kick:mrspikeyt"]["country"] == "IN"
moved = scene.refile_pubg_india()
assert moved == 2, moved
g = dict(((s, gm), (pk, mn, hw)) for s, gm, pk, mn, hw in c.execute("SELECT sid, game, peak, mins, hw FROM sc_daily WHERE day=?", (day(1),)))
assert ("kick:mrspikeyt", "PUBG Mobile") not in g and g[("kick:mrspikeyt", "BGMI")] == (4000, 180, 8000), g
assert ("yt:UCsnax", "PUBG Mobile") in g and ("kick:pubgfan", "PUBG Mobile") in g
print("PUBG INDIA OK")
