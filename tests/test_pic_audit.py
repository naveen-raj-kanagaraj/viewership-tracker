"""Every broadcast day against the site's scan (owner, 1 Dec: "did you check all the streams views and hours watched?
did you add all the air days?"): a day the tracker recorded only part of is filled from the scan's tournament total,
readings under the scan's total are raised, nothing happens until the live list says "fill-<day>".
Run: python3 tests/test_pic_audit.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import events, store, scanfix, scene

events._db(); scene._db()
from tracker import ytextra; ytextra._db()
c = store.main()
K, T, D = "pic", "PIC 2026", "2026-11-19"
store.kv_set("events", {K: events.create(K) and events.events()[K]})
t0 = int(datetime(2026, 11, 19, 18, 30, tzinfo=events.REPORT_TZ).timestamp())
t1 = t0 + 3 * 3600
for vid, title in (("h19", "[HINDI] PIC 2026 | League Stage | DAY 5"), ("e19", "[ENGLISH] PIC 2026 | League Stage | DAY 5")):
    c.execute("INSERT INTO sc_vstreams VALUES (?,?,?,?,?,?,?,?)", (vid, "yt:UCugG6-k5QGbq_iDEPAnG4NQ", t0, t1, 9000, t0 + 3600, 0, 1))
    c.execute("INSERT INTO yt_videos (vid, sid, title) VALUES (?,?,?)", (vid, "yt:UCugG6-k5QGbq_iDEPAnG4NQ", title))
for m in range(0, 181, 5):                                   # the scan: 4,000 every 5 minutes, 9,000 at 20:30
    c.execute("INSERT INTO sc_reg VALUES (?,?,?,?,?)", (t0 + m * 60, "tour:global", T, 9000 if m == 120 else 4000, 3))
ta = t0 + 150 * 60                                           # the tracker only from 21:00 to 21:30, at 3,000 (official 2,700)
for i in range(0, 1800, 2):
    c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, ta + i, 3000, 1, 2700, 300, 0))
c.execute("INSERT INTO sc_tour_ch VALUES (?,?,?,?,?,?,?,?,?)", (T, "kick:s8ul_sid", D, 5000, t0 + 7200, 60, 4000, 1, ""))
c.execute("INSERT INTO sc_channels (sid, platform, name) VALUES ('kick:s8ul_sid', 'kick', 's8ul_sid')")
c.commit()
a = scanfix.audit_day(K, D, T)
assert a["window_min"] == 180 and a["fill"] > 250, a
assert a["peak_after"] == 9000 and a["hours_before"] < 1600 and a["hours_after"] > 10000, {k: a[k] for k in ("hours_before", "hours_after", "peak_after")}
assert a["raise"] > 0 and abs(a["off_share"] - .9) < .01
events._LL[K] = (time.time() + 1e9, 0, {"fix": []})
scanfix.run_audit()
assert c.execute("SELECT COUNT(*) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 900        # planned only
events._LL[K] = (time.time() + 1e9, 0, {"fix": [f"fill-{D}"]})
scanfix.run_audit()
done = store.kv_get(f"fill_done:{K}:{D}")
assert done and done["applied"], done
n, mx = c.execute("SELECT COUNT(*), MAX(total) FROM ev_ticks WHERE event=?", (K,)).fetchone()
assert n > 1100 and mx == 9000, (n, mx)
o, w = c.execute("SELECT official, watch FROM ev_ticks WHERE event=? AND ts=?", (K, t0 + 1800)).fetchone()
assert (o, w) == (3600, 400), (o, w)                         # split as in the tracked part (90% official)
sid = c.execute("SELECT kind, peak FROM ev_streams WHERE event=? AND vid='kick:s8ul_sid'", (K,)).fetchone()
assert tuple(sid) == ("watch party", 1000), tuple(sid)        # the stream the tracker missed is on the lists now (its share of the raise)
scanfix.run_audit()                                          # once
assert c.execute("SELECT COUNT(*) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == n
# a stream added from the scan (a reading every 5 minutes) gets one at every 30-second step, so its hours add up
D2 = "2026-11-28"
b0 = int(datetime(2026, 11, 28, 19, 0, tzinfo=events.REPORT_TZ).timestamp())
for i in range(0, 3600, 30):
    c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, b0 + i, "off28", 15000))
for m in range(0, 61, 5):
    c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, b0 + m * 60, "kick:s8ul_sid", 4000))
c.execute("INSERT OR IGNORE INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", (K, "kick:s8ul_sid", "s8ul_sid", "kick:s8ul_sid", "PIC WP", "watch party", b0, b0 + 3600, 4000, b0))
c.commit()
store.kv_set(scanfix._done_flag(K, D2), {"window": [b0, b0 + 3600], "added": [{"sid": "kick:s8ul_sid"}]})
n2 = scanfix.spread_added(K, D2); assert n2 == 108, n2
assert c.execute("SELECT COUNT(*) FROM ev_samples WHERE vid='kick:s8ul_sid' AND ts>=?", (b0 - 600,)).fetchone()[0] == 121
assert scanfix.spread_added(K, D2) == 0                      # once
hw = [ch for ch in events.stats(K)["channels"] if ch["channel"] == "s8ul_sid"][0]["hw"]
assert 4300 < hw < 4700, hw                                   # 28 Nov ~4,000 h + 19 Nov's 30 min at 1,000
print("PIC AUDIT OK")

# a stream the owner confirmed, from the scan's day total (Sid, PIC Day 1): peak on its moment, hours spread, no new peak
D3 = "2026-11-12"
c.execute("DELETE FROM ev_ticks WHERE event=?", (K,)); c.execute("DELETE FROM ev_samples WHERE event=?", (K,))
c.execute("DELETE FROM ev_streams WHERE event=?", (K,))
p0 = int(datetime(2026, 11, 12, 18, 30, tzinfo=events.REPORT_TZ).timestamp())
for i in range(0, 3 * 3600 + 1, 120):                           # KRAFTON every 2 minutes, 10,000, 17,000 at 21:00
    c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, p0 + i, 17000 if i == 9000 else 10000, 3, 17000 if i == 9000 else 10000, 0, 0))
c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (D3, "kick:s8ul_sid", "PUBG: Battlegrounds", 5340, p0 + 5400 + 30, 130, 7591))
c.commit()
o = scanfix.add_day_stream(K, D3, "kick:s8ul_sid", "PUBG: Battlegrounds")
assert o["day_peak_after"] == 17000, o                          # 10,000 + 5,340 at his peak is below the day's 17,000
st = events.stats(K)
ch = [x for x in st["channels"] if x["channel"] == "s8ul_sid"][0]
assert ch["peak"] == 5340 and 7300 < ch["hw"] < 7700, (ch["peak"], ch["hw"])
assert c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 17000
assert c.execute("SELECT total FROM ev_ticks WHERE event=? AND ts=?", (K, p0 + 5400)).fetchone()[0] == 15340
assert scanfix.add_day_stream(K, D3, "kick:s8ul_sid", "PUBG: Battlegrounds") == {}     # once
print("DAY STREAM OK")
