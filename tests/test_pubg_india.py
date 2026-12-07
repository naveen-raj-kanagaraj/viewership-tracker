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

# every move is logged, can be reviewed and undone
log = scene.refile_log("pubg_india")
assert log["total_hours_watched"] == 12000 and log["channels"][0]["sid"] == "kick:mrspikeyt" and log["channels"][0]["days"] == 2, log
assert scene.undo_refile("pubg_india", sid="kick:mrspikeyt") == 2
g = dict(((s, gm), (pk, mn, hw)) for s, gm, pk, mn, hw in c.execute("SELECT sid, game, peak, mins, hw FROM sc_daily WHERE day=?", (day(1),)))
assert g[("kick:mrspikeyt", "PUBG Mobile")] == (4000, 120, 6000) and g[("kick:mrspikeyt", "BGMI")][1:] == (60, 2000), g
assert scene.refile_log("pubg_india")["total_hours_watched"] == 0
assert scene.undo_refile("pubg_india") == 0                     # nothing left to undo

# a day the channel co-streamed a PUBG Mobile event stays PUBG Mobile
c.execute("INSERT INTO sc_tour_ch (tour, sid, day, peak, peak_at, mins, hw, india) VALUES ('PMGC 2026', 'kick:mrspikeyt', ?, 4000, 0, 120, 6000, 1)", (day(1),))
c.commit()
assert scene.refile_pubg_india() == 1                            # day(2) only
g1 = {gm for (gm,) in c.execute("SELECT game FROM sc_daily WHERE day=? AND sid='kick:mrspikeyt'", (day(1),))}
assert "PUBG Mobile" in g1, g1

# the live rule (owner, 8 Dec): only Kick / Twitch channels confirmed Indian, or YouTube titles that say BGMI;
# never a PUBG Mobile event's watch party or an official PUBG Mobile channel
L = lambda pf, title, india=True, name="someone", tour=None, hint=False: scene.pubg_is_bgmi(
    {"platform": pf, "title": title, "name": name, "india": india, "india_hint": hint, "game": "PUBG Mobile", "tour": tour})
assert not L("youtube", "PMGC 2026 GRAND FINALS WATCH PARTY | HINDI | DAY 3")
assert not L("youtube", "PUBG MOBILE GLOBAL CHAMPIONSHIP 2026 LIVE WATCH ALONG")
assert not L("youtube", "PUBG MOBILE WORLD CUP watch party #pubgmobile")
assert not L("youtube", "RUSH GAMEPLAY LIVE")                     # Indian YouTube, nothing says BGMI
assert L("youtube", "RUSH GAMEPLAY | BGMI LIVE")
assert L("youtube", "Solo rank push #bgmilive")
assert not L("youtube", "BGMI LIVE", tour="PMGC 2026")
assert not L("youtube", "BGMI LIVE", name="PUBG MOBILE Esports")
assert L("kick", "rank push")
assert not L("kick", "PMGC watch party", )
assert not L("kick", "rank push", india=False, hint=True)          # only suspected Indian: not BGMI
assert not L("twitch", "PMWC 2026 co-stream")
print("PUBG INDIA OK")
