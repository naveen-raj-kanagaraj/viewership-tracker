"""Nothing missed (24 Dec): title history, known streamers checked directly, the audit, and the GPA corrections."""
import os, sys, tempfile, time, json
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/c.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, scene, events, coverage, evfix
c = events._db(); scene._db(); coverage.schema(c)
c.execute("CREATE TABLE IF NOT EXISTS yt_vcurve (vid TEXT PRIMARY KEY, sid TEXT, pts TEXT)")
now = time.time(); day = "2026-12-16"
# 1. titles: every title a stream had, Indian only, flushed in the scan's write
rows = [{"sid": "yt:UCrobin", "platform": "youtube", "title": "WATCHPARTY - GPA GRAND FINAL DAY 2 WITH ROBINSAA", "game": "BGMI", "viewers": 900,
         "streams": {"DMO841So5OE": 900}, "india": True},
        {"sid": "kick:s8ul_sid", "platform": "kick", "title": "WatchParty WITH SID #Ad #GooglePlayArena", "game": "Free Fire", "viewers": 11000,
         "streams": {"kick:s8ul_sid": 11000}, "india": True},
        {"sid": "yt:UCus", "platform": "youtube", "title": "US stream", "game": "Valorant", "viewers": 5000, "streams": {"x": 5000}, "india": False}]
coverage.add(rows, now, day)
rows[0]["viewers"] = 9749; coverage.add(rows[:1], now + 120, day)
with store._lock:
    assert coverage.flush(c, now + 130, day, force=True) == 2
    c.commit()
got = {r[0]: r for r in c.execute("SELECT sid, title, peak, first_ts, last_ts, vid FROM sc_titles")}
assert set(got) == {"yt:UCrobin", "kick:s8ul_sid"} and got["yt:UCrobin"][2] == 9749 and got["yt:UCrobin"][5] == "DMO841So5OE", got
# 2. audit: a title naming the event that the tracker doesn't have
events.PRESETS["audt"] = {"name": "Audit test", "title_rx": events.PRESETS["gpa"]["title_rx"], "game": "BGMI"}
c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", ("audt", 1797413400, 100000, 2, 30000, 70000, 0))
c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", ("audt", "OTHER", "Snax", "UCsnax", "t", "watch party", 1, 2, 3, 4))
c.commit()
a = coverage.audit("audt")
assert [m["vid"] for m in a["missing"]] == ["DMO841So5OE"] and a["missing_peak"] == 1, a
assert [m["vid"] for m in a["other_game"]] == ["kick:s8ul_sid"], a          # Free Fire: gpaff's, not a BGMI miss
# 3. known YouTube channels: a live video found through a feed joins the scan's next round
c.execute("INSERT INTO sc_channels (sid, platform, name, india, last_live) VALUES ('yt:UCmid','youtube','Mid Streamer',1,?)", (now - 86400,))
c.commit()
coverage._POOL.update(yt=(0, []), top=(0, set()))
scene.watch_list = lambda: []
coverage._rss = lambda cid: [("LIVEVID0001", now - 600, "Mid Streamer")] if cid == "UCmid" else []
os.environ["YOUTUBE_API_KEY"] = "test"; events.yt_quota_left = lambda *a: True
class _R:
    def __init__(s, j): s._j = j
    def json(s): return s._j
events._http.get = lambda url, **k: _R({"items": [{"id": "LIVEVID0001", "snippet": {"channelTitle": "Mid Streamer", "title": "BGMI scrims"},
                                                   "liveStreamingDetails": {"actualStartTime": "x", "concurrentViewers": "2100"}}]})
assert coverage.yt_round(now) == 1 and coverage.yt_found()[0]["viewers"] == 2100
assert coverage.yt_found() == []                              # handed over once: an ended stream can't come back
assert coverage.yt_round(now + 5) == 0                         # not due again for 15 minutes
# 4. Kick known channels
from tracker import platforms
platforms._keys = lambda p: True
c.execute("INSERT INTO sc_channels (sid, platform, name, india, last_live) VALUES ('kick:midkick','kick','midkick',1,?)", (now - 3600,))
c.commit(); coverage._POOL["kick"] = (0, [])
platforms._kick_api_slugs = lambda slugs: [{"vid": "kick:midkick", "channel": "midkick", "title": "live", "viewers": 800, "category": "BGMI"}] if "midkick" in slugs else []
assert coverage.kick_round(now) == 1 and coverage.kick_rows()[0]["viewers"] == 800
platforms._kick_api_slugs = lambda slugs: []                   # ended: gone after the next answer
coverage.kick_round(now + 300); assert coverage.kick_rows() == []
# a YouTube stream just started (3 watching) is asked again, and taken once people are there
coverage._rss = lambda cid: [("LIVEVID0002", now, "Mid Streamer")] if cid == "UCmid" else []
W = ["3"]
events._http.get = lambda url, **k: _R({"items": [{"id": "LIVEVID0002", "snippet": {"channelTitle": "Mid Streamer", "title": "BGMI"},
                                                   "liveStreamingDetails": {"actualStartTime": "x", "concurrentViewers": W[0]}}]})
assert coverage.yt_round(now + 1000) == 0 and not coverage.yt_found()
W[0] = "2500"; assert coverage.yt_round(now + 2000) == 1 and coverage.yt_found()[0]["viewers"] == 2500
# 5. evfix: resample, add, remove on a scratch tracker
events.get = lambda k: {"key": k}
for i in range(200): c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", ("fx", 10000 + 2 * i, 1000, 1, 1000, 0, 0))
c.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", [("fx", 10000, "sparse", 100), ("fx", 10240, "sparse", 300)])
c.execute("INSERT INTO yt_vcurve VALUES (?,?,?)", ("addme", "yt:UCadd", json.dumps([[10000, 50], [10120, 50], [10240, 50], [10360, 50]])))
c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", ("fx", "rmme", "MOBA guy", "UCm", "MLMS", "watch party", 10000, 10398, 400, 10100))
c.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", [("fx", 10000, "rmme", 400), ("fx", 10398, "rmme", 400)])
c.commit()
evfix.JOBS[:] = [{"done": "t_rs", "key": "fx", "op": "resample", "vids": ["sparse"]},
                 {"done": "t_add", "key": "fx", "op": "add", "streams": [("addme", "yt:UCadd", "Added", "GPA GRAND FINAL")]},
                 {"done": "t_rm", "key": "fx", "op": "remove", "vids": ["rmme"]}]
r1 = evfix.run_job(evfix.JOBS[0]); assert r1["resampled"]["sparse"]["written"] == 9, r1      # 0..240 every 30 s
r2 = evfix.run_job(evfix.JOBS[1])
r3 = evfix.run_job(evfix.JOBS[2]); assert r3["removed"] == 1
tot = c.execute("SELECT total FROM ev_ticks WHERE event='fx' AND ts=10100").fetchone()[0]
exp = 1000 + (50 if r2.get("added") else 0) - 400
assert r2["added"] == 1 and tot == exp, (tot, exp, r2)
assert not c.execute("SELECT 1 FROM ev_streams WHERE event='fx' AND vid='rmme'").fetchone()
assert evfix.run_job(evfix.JOBS[2]) == r3                       # once
# a job that fails half way leaves nothing behind
c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", ("fx", "half", "H", "UCh", "t", "watch party", 10000, 10398, 100, 10100))
c.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", [("fx", 10000, "half", 100), ("fx", 10398, "half", 100)]); c.commit()
q = "SELECT SUM(total) FROM ev_ticks WHERE event='fx'"; was = c.execute(q).fetchone()[0]; real = evfix.remove
def broken(*a): real(*a); raise RuntimeError("stopped")
evfix.remove = broken
try: evfix.run_job({"done": "t_half", "key": "fx", "op": "remove", "vids": ["half"]}); assert 0
except RuntimeError: pass
assert c.execute(q).fetchone()[0] == was and not store.kv_get("t_half") and c.execute("SELECT 1 FROM ev_streams WHERE vid='half'").fetchone()
print("COVERAGE OK")
