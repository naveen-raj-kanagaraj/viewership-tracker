"""Tracker to rankings (owner, 1 Dec: "why is peak live for snax still showing 247.6k? its more than that"): on days the
tournament tracker followed a channel, the rankings' daily rows take the tracker's numbers where they're bigger, and a
peak the scan wrote while the tracker was watching that is far above what the tracker saw is set back to it.
Run: python3 tests/test_scene_sync.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/s.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import events, store

events._db()
c = store.main()
c.executescript("""CREATE TABLE IF NOT EXISTS sc_channels (sid TEXT PRIMARY KEY, platform TEXT, name TEXT, url TEXT, logo TEXT,
    first_seen REAL, last_live REAL, title TEXT, game TEXT);
CREATE TABLE IF NOT EXISTS sc_daily (day TEXT, sid TEXT, game TEXT, peak INTEGER, peak_at INTEGER, mins REAL, hw REAL,
    PRIMARY KEY (day, sid, game));""")
K, D = "pmgc", "2026-11-27"
store.kv_set("events", {K: events.create(K) and events.events()[K]})
t0 = int(datetime(2026, 11, 27, 15, 0, tzinfo=events.REPORT_TZ).timestamp())
G = events.preset(K)["game"]
for sid in ("yt:UCsnax", "kick:goku", "twitch:x", "yt:UCnew"):
    c.execute("INSERT INTO sc_channels (sid, platform, name) VALUES (?,?,?)", (sid, sid.split(":")[0], sid))
# Snax: 4 hours at 120,000-280,000, plus an ended stream still listed at 150,000 for the first hour (must not add up)
for i in range(0, 4 * 3600, 30):
    v = 120000 + (160000 if i == 7200 else 0)
    c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, t0 + i, "snaxA", v))
    if i < 3600:
        c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, t0 + i, "snaxOld", 150000))
    c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, t0 + i, "kick:goku", 5000))
for vid, ch, pk, at in (("snaxA", "UCsnax", 287238, t0 + 7202), ("snaxOld", "UCsnax", 150000, t0), ("kick:goku", "", 5000, t0),
                        ("nw", "UCnew", 900, t0)):
    c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", (K, vid, ch, ch, "PMGC watch party", "watch party", t0, t0 + 14400, pk, at))
c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, t0 + 60, "nw", 900))
# the scan: Snax seen 44 minutes, a summed peak of 943,115 an hour before the tracker first read him (the rankings
# dropped it as a spike; the hours added here would otherwise make it count); goku right; a twitch channel the tracker
# didn't follow is left alone, even with a high peak
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [
    (D, "yt:UCsnax", G, 943115, t0 - 3600, 44, 83329), (D, "yt:UCsnax", "Just Chatting", 20000, t0 - 7200, 30, 9000),
    (D, "kick:goku", G, 5100, t0, 240, 20000), (D, "twitch:x", G, 900000, t0, 10, 1000)])
c.commit()

# another event's copy of Snax's stream with a bad 2-second peak (943,115 at the very start) the readings never saw
c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", ("other", "snaxA", "UCsnax", "UCsnax", "x", "watch party", t0, t0 + 60, 943115, t0 - 3600 + 30))
c.commit()
r = events.sync_scene_day(D)
rows = {(s, g): (pk, pat, mn, hw) for s, g, pk, pat, mn, hw in c.execute("SELECT sid, game, peak, peak_at, mins, hw FROM sc_daily WHERE day=?", (D,))}
pk, pat, mn, hw = rows[("yt:UCsnax", G)]
assert pk == 287238 and pat == t0 + 7202, rows
tot_hw = hw + rows[("yt:UCsnax", "Just Chatting")][3]
assert abs(tot_hw - (120000 * 4 + 160000 * 30 / 3600)) < 100, tot_hw   # the ended stream still listed: not added
assert 235 <= mn + 30 <= 245 + 30, mn
assert rows[("kick:goku", G)] == (5100, t0, 240, 20000), rows[("kick:goku", G)]       # the scan already had more
assert rows[("twitch:x", G)][0] == 900000                                              # not followed: untouched
assert rows[("yt:UCnew", G)][0] == 900, rows                                          # followed, no row: added
# a channel the tracker read once (a 1-minute side stream) keeps the scan's bigger peak from its main stream
c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", ("2026-11-26", "yt:UCnew", G, 50000, t0 - 86400 + 60, 120, 60000))
c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, t0 - 86400 + 60, "nw", 900))
c.commit()
events.sync_scene_day("2026-11-26")
assert c.execute("SELECT peak FROM sc_daily WHERE day='2026-11-26' AND sid='yt:UCnew'").fetchone()[0] == 50000
# a scan peak inside the tracker's span, 1.3x what it saw: set back; one the rankings counted, outside it and under 3x: kept
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [("2026-11-25", "kick:goku", G, 6600, t0 - 86400 * 2 + 600, 240, 20000),
                                                               ("2026-11-24", "kick:goku", G, 9000, t0 - 86400 * 3 - 7200, 240, 20000)])
for dd, base in (("2026-11-25", t0 - 86400 * 2), ("2026-11-24", t0 - 86400 * 3)):
    for i in range(0, 3600, 30):
        c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, base + i, "kick:goku", 5000))
c.commit()
events.sync_scene_day("2026-11-25")
assert events.sync_scene_day("2026-11-24")["kept"] == [["kick:goku", G, 9000, t0 - 86400 * 3 - 7200, 5000, t0 - 86400 * 3, t0 - 86400 * 3 + 3570, 60]]
assert c.execute("SELECT peak FROM sc_daily WHERE day='2026-11-25' AND sid='kick:goku'").fetchone()[0] == 5000
assert c.execute("SELECT peak FROM sc_daily WHERE day='2026-11-24' AND sid='kick:goku'").fetchone()[0] == 9000
assert r["capped_peak"] == 1 and r["raised_hw"] == 1 and r["added"] == 1, r
r2 = events.sync_scene_day(D)                                                          # again: nothing changes
assert {k: v for k, v in r2.items() if k != "kept"} == {"raised_hw": 0, "raised_peak": 0, "capped_peak": 0, "added": 0}, r2
# the per-channel feed into the scan takes the biggest stream, not the sum
from tracker import scene
scene._FPEAK.clear()
events._feed_scene([{"vid": "a", "channel_id": "UCsnax", "viewers": 280000}, {"vid": "b", "channel_id": "UCsnax", "viewers": 150000}])
assert scene._FPEAK["yt:UCsnax"] == 280000, scene._FPEAK
print("SCENE SYNC OK")
