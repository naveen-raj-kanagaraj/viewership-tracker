"""Kick rankings data checks (owner, 1 Dec): ismail_w had an average of 636 with no peak (one 6-minute reading);
Neyoo, Jonathan, Skyesports and FocusedIndian had no followers gained for November (steady growth over 25% was taken
for a misread); most of India's Kick streamers had no follower count or past-stream views (the readers' queues);
Kick past streams came without titles or lengths.
Run: python3 tests/test_kick_data.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/d.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta
from tracker import store, scene, ranks, events, ytextra, profiles
scene._db(); ytextra._db(); profiles._db()
c = store.main()
T = datetime.now(events.REPORT_TZ).date()
day = lambda n: (T - timedelta(days=n)).strftime("%Y-%m-%d")

# gains: within 25%, or steady growth a reading in between confirms
assert ranks._gain_ok(100, None, 120)                       # +20%: fine as it is
assert not ranks._gain_ok(100000, None, 150000)             # +50%, nothing between: could be a misread
assert ranks._gain_ok(158444, 192687, 220746)               # Neyoo's November: 1 Nov, 15 Nov, 1 Dec readings
assert not ranks._gain_ok(100000, 100000, 150000)           # flat, then a jump at the end: a misread
assert not ranks._gain_ok(10, 149000, 150000)               # a misread start
assert ranks._gain_ok(150000, None, 140000)                 # small losses are fine
print("GAIN CHECK OK")

c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES (?,?,?,?,?)",
              [("kick:real", "kick", "Real", 1, "IN"), ("kick:short", "kick", "Short", 1, "IN"),
               ("kick:fast", "kick", "Fast", 1, "IN"), ("kick:jump", "kick", "Jump", 1, "IN")])
# sc_daily: day, sid, game, peak, peak_at, mins, hw
rows = [(day(2), "kick:real", "BGMI", 5000, 0, 120, 6000), (day(2), "kick:short", "GTA V", 800, 0, 6, 68),
        (day(45), "kick:short", "GTA V", 300, 0, 90, 300)]           # a real stream before the 30 days
for n in range(0, 70, 3):
    rows += [(day(n), "kick:fast", "BGMI", 900, 0, 120, 1500), (day(n), "kick:jump", "BGMI", 700, 0, 120, 1200)]
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", rows)
pme = T.replace(day=1) - timedelta(days=1)
first_of_month = T.replace(day=1).strftime("%Y-%m-%d")
st = []
for n in range(70, -1, -1):
    st.append((day(n), "kick:fast", 50000 + 2000 * (70 - n), None, None, 0))          # +2,000 a day, every day
    jump = 150000 if n == 0 or day(n) == first_of_month else 100000                    # flat, then one jump
    st.append((day(n), "kick:jump", jump, None, None, 0))
c.executemany("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", st)
c.commit()
ranks.compute()
R = ranks._R["rows"]

# a 6-minute reading: no peak, so no average and no hours either; the same channels in all three lists
s = R["kick:short"]
assert s["peak_30d"] is None and s["avg_30d"] is None and s["live_30d"] is None, s
assert R["kick:real"]["avg_30d"] == 3000 and R["kick:real"]["live_30d"] == 6000
for m in ("peak_30d", "avg_30d", "live_30d"):
    assert "kick:short" not in {r["sid"] for r in ranks.top("kick", m, "IN")["rows"]}, m
for b in ("peak", "avg", "live"):
    got = {r["sid"] for r in ranks.top_range("kick", b, "IN", "", day(5), day(0))["rows"]}
    assert "kick:short" not in got and "kick:real" in got, (b, got)
print("NO AVERAGE WITHOUT A PEAK OK")

# followers gained: steady growth over 25% counts; a flat line with one jump does not
f = R["kick:fast"]
assert f["subs_30d"] == 60000, f["subs_30d"]
assert R["kick:jump"]["subs_30d"] is None, R["kick:jump"]["subs_30d"]
mx = ranks._R["month_x"][1]
assert mx.get("kick:fast", {}).get("subs") == 2000 * (T.replace(day=1) - pme.replace(day=1)).days, mx.get("kick:fast")
assert "subs" not in mx.get("kick:jump", {}), mx.get("kick:jump")
print("STEADY FOLLOWER GAINS OK")

# the follower reader: rankings' streamers, India first; a channel whose count didn't come back waits
ranks._R["rows"] = {"kick:us": {"sid": "kick:us", "platform": "kick", "country": "US", "live_30d": 90000},
                    "kick:in1": {"sid": "kick:in1", "platform": "kick", "country": "IN", "live_30d": 500},
                    "kick:in2": {"sid": "kick:in2", "platform": "kick", "country": "IN", "live_30d": 4000},
                    "yt:x": {"sid": "yt:x", "platform": "youtube", "country": "IN", "live_30d": 9e9}}
assert ytextra._streamers_first() == ["kick:in2", "kick:in1", "kick:us"]
asked = []
_snap = ytextra._follower_snapshot
ytextra._follower_snapshot = lambda sids: asked.append(list(sids)) or len(sids)
ytextra._FFAIL.clear(); ytextra._FFAIL["kick:in2"] = time.time()
ytextra.followers_once(2)
assert asked[-1] == ["kick:in1", "kick:us"], asked
ytextra._follower_snapshot = _snap
info = {"in1": {"followers_count": 1234}, "us": {}}
_ki, _tf = ytextra.kick_info, ytextra.twitch_followers
ytextra.kick_info = lambda slug: info.get(slug, {})
ytextra.twitch_followers = lambda logins: {}
ytextra._FFAIL.clear()
assert ytextra._follower_snapshot(["kick:in1", "kick:us"]) == 1
assert "kick:us" in ytextra._FFAIL and "kick:in1" not in ytextra._FFAIL
ytextra.kick_info, ytextra.twitch_followers = _ki, _tf
print("FOLLOWER QUEUE OK")


# Kick's past-stream list: each item is the past livestream itself (session_title, duration in ms, views, video uuid)
class _R:
    status_code = 200

    def json(self):
        return [{"id": 991, "session_title": "CEGC 2026 - Day 20", "created_at": "2026-11-29 11:09:00", "duration": 14400000,
                 "views": 17048, "video": {"uuid": "abc-123", "views": 17048}}]
_get = events._http.get
events._http.get = lambda *a, **k: _R()
v = ytextra._kick_videos("rakazone", 0)
events._http.get = _get
assert v[0]["title"] == "CEGC 2026 - Day 20" and v[0]["secs"] == 14400 and v[0]["views"] == 17048, v
assert v[0]["id"] == "kk:991" and v[0]["url"].endswith("/videos/abc-123"), v
print("KICK PAST STREAMS OK")
