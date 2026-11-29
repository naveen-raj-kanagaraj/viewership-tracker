"""Rankings tabs are built ahead (owner, 29 Nov: "the rankings or change of tabs takes a lot of time to load"): after
new rankings, every India tab (and the world's defaults, and views opened lately) is built in the background, so a
tab change is served from memory; the old rankings' copies are dropped and never served again.
Run: python3 tests/test_rank_warm.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/w.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import store, scene, ranks, events, ytextra, web
scene._db(); ytextra._db()
c = store.main()
d = datetime.now(events.REPORT_TZ).date().strftime("%Y-%m-%d")
c.execute("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES ('kick:c','kick','C',1,'IN')")
c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (d, "kick:c", "BGMI", 2000, 1, 60, 1000)); c.commit()
ranks.compute()
at = int(ranks._R["at"])
views = web._topch_views()
assert ("kick", "avg_30d", "IN", "", "", 100) in views and ("youtube", "views_7d", "IN", "Gaming", "", 100) in views
assert len(views) == len(set(views))
cl = web.app.test_client()
cl.get("/api/topch?platform=kick&metric=peak_7d&country=IN&game=BGMI")        # a view someone opened
assert ("kick", "peak_7d", "IN", "", "BGMI", 100) in web._topch_views()
n = web._warm_rankings_once(at, wait=0)
assert n >= len(views), n
k = web._topch_key("kick", "avg_30d", "IN", "", "", 100)
assert k in web._MEMO and b'"kick:c"' in web._MEMO[k][1]
assert web._warm_rankings_once(at, wait=0) == 0                                # nothing left to build
# new rankings: the new copy is built, the old one dropped
c.execute("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES ('kick:e','kick','E',1,'IN')")
c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (d, "kick:e", "BGMI", 9000, 1, 60, 6000)); c.commit()
time.sleep(1.1); ranks.compute()
at2 = int(ranks._R["at"])
assert at2 != at and web._warm_rankings_once(at, wait=0) == -1              # stale run stops
assert web._warm_rankings_once(at2, wait=0) > 0
assert k not in web._MEMO and web._topch_key("kick", "avg_30d", "IN", "", "", 100) in web._MEMO
j = cl.get("/api/topch?platform=kick&metric=peak_7d&country=IN").json
assert int(j["updated"]) == at2 and j["rows"][0]["name"] == "E", j["rows"][0]["name"]
print("RANK WARM OK")
