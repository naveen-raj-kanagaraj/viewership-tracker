"""The tournament tracker's 2-second readings feed the site's daily peaks and rankings (owner, 29 Nov: "snax was
287k? right" - the tracker saw 287,238 for his Gauntlet Day 2 watch party, the rankings 241,055).
Run: python3 tests/test_event_peaks.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/e.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import store, scene, events, ranks, ytextra
scene._db(); ytextra._db(); events._db()
c = store.main()
assert events._who({"vid": "kick:snaxgaming"}) == "kick:snaxgaming" and events._who({"vid": "HRab8doJNDQ", "channel_id": "UCQf"}) == "yt:UCQf"
assert events._who({"vid": "x", "channel_id": ""}) == ""
# live: a channel's biggest stream at that moment becomes the scan's peak (1 Dec: adding them up gave Snax 943,115 on
# 27 Nov, his one stream peaked at 287,238; the scan's own reading still covers two real streams at once)
scene._FPEAK.clear()
events._feed_scene([{"vid": "a1", "channel_id": "UCsnax", "viewers": 240000}, {"vid": "a2", "channel_id": "UCsnax", "viewers": 47000},
                    {"vid": "kick:k", "viewers": 10}, {"vid": "b", "channel_id": "", "viewers": 5}])
assert scene._FPEAK == {"yt:UCsnax": 240000, "kick:k": 10}, scene._FPEAK
# past days: the tracker's peak raises the day's biggest row, once
now = time.time()
day = datetime.fromtimestamp(now, events.REPORT_TZ).strftime("%Y-%m-%d")
c.execute("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES ('yt:UCsnax','youtube','Snax Gaming',1,'IN')")
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [(day, "yt:UCsnax", "PUBG Mobile", 241055, 0, 300, 600000),
                                                               (day, "yt:UCsnax", "GTA 6", 20000, 0, 60, 10000)])
c.execute("INSERT INTO ev_streams (event, vid, channel, channel_id, title, kind, peak, peak_at) VALUES ('pmgc','HRab','Snax Gaming','UCsnax','WP','watch party',287238,?)", (now - 60,))
c.commit()
assert events.backfill_scene_peaks(days=1) == 1
pk = dict(c.execute("SELECT game, peak FROM sc_daily WHERE sid='yt:UCsnax' AND day=?", (day,)).fetchall())
assert pk == {"PUBG Mobile": 287238, "GTA 6": 20000}, pk
assert events.backfill_scene_peaks(days=1) == 0            # once
ranks.compute()
assert ranks._R["rows"]["yt:UCsnax"]["peak_7d"] == 287238
print("EVENT PEAKS OK")
