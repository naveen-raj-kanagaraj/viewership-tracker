"""Owner-approved corrections (28 Nov): streams the FFWS tracker missed on the final day added from the scan's
readings (plan first, applied only on the live list's word); CEGC's worldwide 3 Nov readings capped at its tracker.
Run: python3 tests/test_scanfix.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/f.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import events, store, scene, scanfix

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
K, T, D = "ffws-t", "FFWS Global Finals 2026", "2026-11-28"
scanfix.FFWS, scanfix.FFWS_TOUR = K, T
events.PRESETS[K] = {"name": T, "tour": T, "lp": True, "scene_world": True, "official_strict": True,
                     "official_rx": r"^(free fire esports|garena free fire)", "match": ["ffws global finals 2026"]}
store.kv_set("events", {K: {"key": K, "name": T, "match": ["ffws global finals 2026"], "videos": [], "excluded": [], "active": True}})
scene.tournament = lambda t, g="": T if "ffws" in (t or "").lower() else None
t0 = int(datetime(2026, 11, 28, 20, 0, tzinfo=events.REPORT_TZ).timestamp())
for i in range(0, 3600, 2):                      # one hour of 2-second totals: official 500,000, watch 300,000
    c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, t0 + i, 800000 + i, 2, 500000, 300000 + i, 0))
c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", (K, "tiktok:ffesportsvn", "Free Fire Esports VN", "", "FFWS", "official", t0, t0, 3464, t0))
c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, t0 + 5000, "tiktok:ffesportsvn", 3464))   # VN once, after the broadcast
c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", (K, "kick:nonstop", "nonstop", "", "FFWS WP", "watch party", t0, t0, 2000, t0))
for i in range(0, 1800, 30):                     # nonstop: counted by the tracker for half the hour
    c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, t0 + i, "kick:nonstop", 2000))
chans = [("tiktok:ffesportsbr", "Free Fire Esports BR", "FFWS | GLOBAL FINALS | FINAL", 60),
         ("tiktok:ffesportsvn", "Free Fire Esports VN", "CHUNG KET FFWS GF 2026", 60),
         ("tiktok:jotinhaa", "Jotinha", "ranked free fire ffws", 60),              # playing: the tracker's rules say no
         ("kick:othman", "othman", "FFWS watch", 20),                              # live all day, 20 min of it on FFWS
         ("yt:UCrit", "Ritik", "", 60), ("kick:nonstop", "nonstop", "FFWS WP", 60)]
for sid, name, title, mins in chans:
    c.execute("INSERT INTO sc_channels (sid, platform, name, title) VALUES (?,?,?,?)", (sid, sid.split(':')[0], name, title))
    c.execute("INSERT INTO sc_tour_ch VALUES (?,?,?,?,?,?,?,?,?)", (T, sid, D, 20000, t0, mins, 0, 0, title))
for m in range(0, 61, 20):                       # scan readings every 20 minutes (as during the final)
    for sid, v in (("tiktok:ffesportsbr", 20000), ("tiktok:ffesportsvn", 25000), ("tiktok:jotinhaa", 3000), ("yt:UCrit", 7000),
                   ("kick:nonstop", 2500)):
        c.execute("INSERT INTO sc_samples VALUES (?,?,?,?)", (t0 + m * 60, sid, v + (m * 10 if sid == "tiktok:ffesportsbr" else 0), "Free Fire"))
for m in range(-360, 60, 3):                     # othman: live all evening, 20 minutes of it on FFWS
    c.execute("INSERT INTO sc_samples VALUES (?,?,?,?)", (t0 + m * 60, "kick:othman", 8000, "Free Fire"))
for sid, mins in (("kick:othman", 420), ("tiktok:ffesportsbr", 70), ("tiktok:ffesportsvn", 64)):   # the scan's minutes that day
    c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (D, sid, "Free Fire", 1, t0, mins, 0))
c.execute("INSERT INTO sc_vstreams VALUES ('vr','yt:UCrit',?,?,7000,?,0,1)", (t0 + 1800, t0 + 3600, t0 + 1800))
c.execute("INSERT INTO yt_videos (vid, sid, title) VALUES ('vr','yt:UCrit','FFWS GLOBAL FINALS 2026 WATCH PARTY')")
for m in range(0, 81, 20):                       # the scan ran every 20 minutes (and once more after the hour)
    c.execute("INSERT INTO sc_reg VALUES (?,?,?,?,?)", (t0 + m * 60, "tour:global", T, 1, 1))
c.commit()
# a scan that didn't see a stream reads 0: VN not seen at 80 min, so 10 min after its last reading it is at half
assert scanfix._value([(0, 26000), (1200, 0)], [0, 1200], 600) == 13000

p = scanfix.plan()
s = p["summary"]
added = {a["sid"]: a for a in s["added"]}
assert set(added) == {"tiktok:ffesportsbr", "tiktok:ffesportsvn", "yt:UCrit"}, s
assert added["tiktok:ffesportsbr"]["kind"] == "official" and added["yt:UCrit"]["kind"] == "watch party"
why = {x["sid"]: x["why"] for x in s["left_out"]}
assert "rules" in why["tiktok:jotinhaa"] and "other streams" in why["kick:othman"] and "counted by the tracker" in why["kick:nonstop"], why
# joined across the 20-minute gaps: BR 20,200 at 20 min, 20,400 at 40 min, so 20,300 at 30 min
assert scanfix._value([(0, 20200), (1200, 20400)], [0, 1200], 600) == 20300
assert s["peak_before"] == 800000 + 3598
# at the last tick: BR 20,000 + VN 25,000 (the tracker's one VN reading is 598 s earlier) + Ritik 7,000
assert s["peak_after"] == 800000 + 3598 + 20599 + 25000 + 7000, s["peak_after"]
# nothing changed until the live list says apply
assert c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 803598
scanfix.run_once()
assert store.kv_get(scanfix.PLAN)["peak_after"] == 856197 and not store.kv_get(scanfix.DONE)
assert c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 803598
events._LL[K] = (time.time() + 1e9, 0, {"fix": ["apply-1"]})
scanfix.run_once()
r = store.kv_get(scanfix.DONE)
assert r and r["peak_after"] == 856197, r
row = c.execute("SELECT total, live, official, watch FROM ev_ticks WHERE event=? AND ts=?", (K, t0 + 3598)).fetchone()
assert tuple(row) == (856197, 5, 545599, 310598), tuple(row)
row = c.execute("SELECT total FROM ev_ticks WHERE event=? AND ts=?", (K, t0 + 600)).fetchone()   # 10 min in, before Ritik's video
assert row[0] == 800600 + 20100 + 25000, row[0]
assert c.execute("SELECT kind, peak FROM ev_streams WHERE event=? AND vid='tiktok:ffesportsbr'", (K,)).fetchone()[:] == ("official", 20600)
assert c.execute("SELECT channel_id FROM ev_streams WHERE event=? AND vid='vr'", (K,)).fetchone()[0] == "UCrit"
pb = store.kv_get(f"event_peak_break:{K}")
assert pb["total"] == 856197 and {x["vid"] for x in pb["streams"]} >= {"tiktok:ffesportsbr", "vr"}, pb
scanfix.run_once()                               # once only
assert c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 856197

# CEGC 3 Nov: worldwide readings above the tracker's total at the same moment come down to it
g0 = int(datetime(2026, 11, 3, 15, 0, tzinfo=events.REPORT_TZ).timestamp())
for i, v in enumerate((90000, 125648, 100000)):
    c.execute("INSERT INTO sc_reg VALUES (?,?,?,?,?)", (g0 + i * 300, "tour:global", "CEGC 2026", v, 10))
    c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", ("cegc", g0 + i * 300 + 20, (85000, 117225, 101000)[i], 1, 1, 1, 0))
c.execute("INSERT INTO sc_reg VALUES (?,?,?,?,?)", (g0 + 86400, "tour:global", "CEGC 2026", 93441, 10))   # 4 Nov: untouched
c.execute("INSERT INTO sc_tour VALUES ('CEGC 2026','global',125648,?,0,0,0)", (g0 + 300,))
c.commit()
store.kv_set(scanfix.CEGC_FLAG, None)
r = scanfix.cegc_cap()
assert r["capped"] == 2 and r["peak_before"] == 125648 and r["peak_after"] == 117225, r
assert [x[0] for x in c.execute("SELECT viewers FROM sc_reg WHERE game='CEGC 2026' ORDER BY ts")] == [85000, 117225, 100000, 93441]
assert c.execute("SELECT peak FROM sc_tour WHERE tour='CEGC 2026'").fetchone()[0] == 117225
print("SCANFIX OK")
