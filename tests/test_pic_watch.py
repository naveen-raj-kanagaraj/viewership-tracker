"""PIC 2026 (owner, 30 Nov: "you've missed a lot of streamers and watch party ... did you check kick"): the Grand Finals'
missed watch parties (RakaZone on YouTube, s8ul_sid and mrzgoku on Kick) are added to that day's 2-second totals from
the scan's readings: a plan first, applied only when the live list says "apply-<day>"; channels checked by hand (the
live list's "count") are taken even when the scan didn't file them under the tournament. 'EPIC FINAL' is not PIC.
Run: python3 tests/test_pic_watch.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/p.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import events, store, scanfix

events._db()
c = store.main()
c.executescript("""CREATE TABLE IF NOT EXISTS sc_channels (sid TEXT PRIMARY KEY, platform TEXT, name TEXT, url TEXT, logo TEXT,
    first_seen REAL, last_live REAL, title TEXT, game TEXT);
CREATE TABLE IF NOT EXISTS sc_samples (ts INTEGER, sid TEXT, viewers INTEGER, game TEXT);
CREATE TABLE IF NOT EXISTS sc_vstreams (vid TEXT PRIMARY KEY, sid TEXT, first_ts INTEGER, last_ts INTEGER,
    peak INTEGER, peak_at INTEGER, hw REAL, n INTEGER);
CREATE TABLE IF NOT EXISTS yt_videos (vid TEXT PRIMARY KEY, sid TEXT, ts INTEGER, title TEXT, views INTEGER, likes INTEGER,
    comments INTEGER, secs INTEGER, live INTEGER, approx INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS sc_tour_ch (tour TEXT, sid TEXT, day TEXT, peak INTEGER, peak_at INTEGER, mins REAL,
    hw REAL, india INTEGER, title TEXT, PRIMARY KEY (tour, sid, day));
CREATE TABLE IF NOT EXISTS sc_daily (day TEXT, sid TEXT, game TEXT, peak INTEGER, peak_at INTEGER, mins REAL, hw REAL,
    PRIMARY KEY (day, sid, game));
CREATE TABLE IF NOT EXISTS sc_reg (ts INTEGER, region TEXT, game TEXT, viewers INTEGER, streams INTEGER, PRIMARY KEY (region, game, ts));
CREATE TABLE IF NOT EXISTS sc_tour (tour TEXT, region TEXT, peak INTEGER, peak_at INTEGER, first_ts INTEGER, last_ts INTEGER,
    hw REAL, PRIMARY KEY (tour, region));""")
K, T, D = "pic", "PIC 2026", "2026-11-28"
store.kv_set("events", {K: events.create(K) and events.events()[K]})
t0 = int(datetime(2026, 11, 28, 19, 0, tzinfo=events.REPORT_TZ).timestamp())
for i in range(0, 3600, 2):                      # an hour of the tracker: KRAFTON 15,000, nothing else
    c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, t0 + i, 15000, 1, 15000, 0, 0))
for sid, name, title in (("yt:UCraka", "RakaZone Gaming", ""), ("kick:s8ul_sid", "s8ul_sid", "PIC GRAND FINALS WATCHPARTY"),
                         ("kick:mrzgoku", "mrzgoku", ""), ("kick:epic", "epicguy", "EPIC FINAL MATCH")):
    c.execute("INSERT INTO sc_channels (sid, platform, name, title, logo) VALUES (?,?,?,?,?)", (sid, sid.split(':')[0], name, title,
              {"yt:UCraka": "https://yt3.ggpht.com/raka", "kick:s8ul_sid": "https://files.kick.com/s8ul.webp",
               "kick:mrzgoku": "https://files.kick.com/goku.webp"}.get(sid, "")))
for sid, title in (("yt:UCraka", "TAG Comeback | PUBG PIC Finals Watchparty Live"), ("kick:s8ul_sid", "PIC GRAND FINALS WATCHPARTY"),
                   ("kick:epic", "EPIC FINAL MATCH")):
    c.execute("INSERT INTO sc_tour_ch VALUES (?,?,?,?,?,?,?,?,?)", (T, sid, D, 5000, t0, 60, 0, 1, title))
c.execute("INSERT INTO sc_vstreams VALUES ('rk','yt:UCraka',?,?,7944,?,0,1)", (t0, t0 + 3600, t0 + 1800))
c.execute("INSERT INTO yt_videos (vid, sid, title) VALUES ('rk','yt:UCraka','TAG Comeback | PUBG PIC Finals Watchparty Live')")
for sid, mins in (("kick:s8ul_sid", 60), ("kick:mrzgoku", 60), ("kick:epic", 60)):
    c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (D, sid, "PUBG: Battlegrounds", 3000, t0, mins, 0))
for m in range(0, 61, 5):                        # the scan every 5 minutes
    for sid, v in (("yt:UCraka", 7000), ("kick:s8ul_sid", 4000), ("kick:mrzgoku", 3000), ("kick:epic", 900)):
        c.execute("INSERT INTO sc_samples VALUES (?,?,?,?)", (t0 + m * 60, sid, v, "PUBG: Battlegrounds"))
    c.execute("INSERT INTO sc_reg VALUES (?,?,?,?,?)", (t0 + m * 60, "tour:global", T, 1, 1))
c.commit()

ev = events.get(K)
assert events.relevant(ev, {"vid": "x", "channel": "a", "title": "TAG Comeback | PUBG PIC Finals Watchparty Live"})
assert events.relevant(ev, {"vid": "y", "channel": "b", "title": "PIC GRAND FINALS WATCHPARTY"})
assert not events.relevant(ev, {"vid": "z", "channel": "c", "title": "EPIC FINAL MATCH"})
assert events.kind_of(ev, {"vid": "y", "channel": "b", "title": "PIC GRAND FINALS"}) == "watch party"

events._LL[K] = (time.time() + 1e9, 0, {"count": ["kick:mrzgoku"], "fix": []})
scanfix.run_once()                               # plan only
p = store.kv_get(scanfix._plan_flag(K, D))
added = {a["sid"]: a["max_added"] for a in p["added"]}
assert added == {"yt:UCraka": 7000, "kick:s8ul_sid": 4000, "kick:mrzgoku": 3000}, p
assert p["peak_before"] == 15000 and p["peak_after"] == 29000, p
assert c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 15000
assert not store.kv_get(scanfix._done_flag(K, D))

events._LL[K] = (time.time() + 1e9, 0, {"count": ["kick:mrzgoku"], "fix": [f"apply-{D}"]})
scanfix.run_once()
d = store.kv_get(scanfix._done_flag(K, D))
assert d and d["peak_after"] == 29000, d
assert c.execute("SELECT MAX(total), MAX(watch) FROM ev_ticks WHERE event=?", (K,)).fetchone()[:] == (29000, 14000)
kinds = dict(c.execute("SELECT vid, kind FROM ev_streams WHERE event=?", (K,)).fetchall())
assert kinds == {"rk": "watch party", "kick:s8ul_sid": "watch party", "kick:mrzgoku": "watch party"}, kinds
assert store.kv_get(f"event_peak_break:{K}")["total"] == 29000
scanfix.run_once()                               # once only
assert c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 29000
events._DAYS.clear()
day = events.day_streams(K, D)
assert {x["channel"] for x in day["watch"]} == {"RakaZone Gaming", "s8ul_sid", "mrzgoku"}, day
# logos (owner: 'some streamer logo not showing ... no sid'): Kick ones from the site scan's logo, by 'kick:slug'
assert c.execute("SELECT channel_id FROM ev_streams WHERE event=? AND vid='kick:s8ul_sid'", (K,)).fetchone()[0] == "kick:s8ul_sid"
logos = {x["channel"]: x["logo"] for x in day["watch"]}
assert logos["s8ul_sid"] == "https://files.kick.com/s8ul.webp" and logos["mrzgoku"] == "https://files.kick.com/goku.webp", logos
assert logos["RakaZone Gaming"] == "https://yt3.ggpht.com/raka", logos
# a correction made before the fix (no channel id) gets its id once
c.execute("UPDATE ev_streams SET channel_id='' WHERE event=? AND vid='kick:mrzgoku'", (K,))
c.commit()
store.kv_set("fix_fill_ids_v1", None)
scanfix.run_once()
assert c.execute("SELECT channel_id FROM ev_streams WHERE event=? AND vid='kick:mrzgoku'", (K,)).fetchone()[0] == "kick:mrzgoku"
# a player's own POV ('community') is not listed with the official broadcast
c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", (K, "pov1", "P.K. GAMER", "UCpk", "TTH_PREM | PIC 2026", "community", t0, t0, 97, t0))
c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, t0 + 60, "pov1", 97))
c.commit()
events._DAYS.clear()
day = events.day_streams(K, D)
assert "P.K. GAMER" in {x["channel"] for x in day["watch"]} and "P.K. GAMER" not in {x["channel"] for x in day["official"]}
assert any(j["event"] == K and j["day"] == D and j["done"] for j in scanfix.jobs_status())
# the whole event's watch parties on the main page (owner: 'i still couldnt see them': Day 1's s8ul_sid was only under
# 'By day'), with their logos and titles
t1 = int(datetime(2026, 11, 29, 19, 0, tzinfo=events.REPORT_TZ).timestamp())
for i in range(0, 600, 2):
    c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, t1 + i, 12000, 1, 12000, 0, 0))
c.commit()
store.kv_set("fix_titles_v1", None)
scanfix.run_once()
assert c.execute("SELECT title FROM ev_streams WHERE event=? AND vid='kick:mrzgoku'", (K,)).fetchone()[0].startswith("PIC 2026 - GRAND FINALS")
from tracker import eventpage
pg = eventpage._build(events.get(K))
wa = {w["channel"]: w for w in pg["wp_all"]}
assert {"RakaZone Gaming", "s8ul_sid", "mrzgoku"} <= set(wa), list(wa)
assert wa["s8ul_sid"]["day"] == "Sat 28 Nov" and wa["s8ul_sid"]["logo"] == "https://files.kick.com/s8ul.webp", wa["s8ul_sid"]
assert wa["s8ul_sid"]["peak"] == 4000 and wa["RakaZone Gaming"]["logo"] == "https://yt3.ggpht.com/raka"
assert all(w["channel"] != "KRAFTON" for w in pg["wp_all"])
sa = {x["channel"]: x for x in pg["streams_all"]}
assert sa["s8ul_sid"]["viewers"] == 4000 and sa["s8ul_sid"]["at"].startswith("Sat 28 Nov") and sa["s8ul_sid"]["logo"], sa["s8ul_sid"]
sm = pg["summary"]                                   # the whole tournament at a glance (owner, 1 Dec)
assert sm["status"] == "final" and sm["peak"] == 29000 and sm["days"] == 2, sm
assert [w["channel"] for w in sm["top_peak"]][:3] == ["RakaZone Gaming", "s8ul_sid", "mrzgoku"] and "P.K. GAMER" not in [w["channel"] for w in sm["top_peak"]]
assert abs(sm["official"]["pct"] + sm["watch"]["pct"] + sm["community"]["pct"] - 100) < 0.5 and sm["watch"]["peak"] == 14000
print("PIC WATCH OK")
