"""A tracker past its tournament's last day (Liquipedia) stops and loses later readings (owner, 1 Dec: PIC showed
KRAFTON INDIA ESPORTS' PGC 2026 stream on 1 Dec). Run: python3 tests/test_last_day.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/l.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import events, store, scanfix

events._db()
c = store.main()
K = "pic"
store.kv_set("events", {K: events.create(K) and events.events()[K]})
pr = events.PRESETS[K]
assert pr["last_day"] == "2026-11-29" and pr["official_title"]
d29 = int(datetime(2026, 11, 29, 21, 0, tzinfo=events.REPORT_TZ).timestamp())
d01 = int(datetime(2026, 12, 1, 16, 0, tzinfo=events.REPORT_TZ).timestamp())
for ts, vid in ((d29, "gf"), (d01, "pgc")):
    c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, ts, 1000, 1, 1000, 0, 0))
    c.execute("INSERT INTO ev_samples VALUES (?,?,?,?)", (K, ts, vid, 1000))
    c.execute("INSERT INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)", (K, vid, "KRAFTON INDIA ESPORTS", "UCugG6-k5QGbq_iDEPAnG4NQ",
              "PIC 2026 | Grand Finals" if vid == "gf" else "PGC 2026 - Qualifying Stage - Day 1", "official", ts, ts, 1000, ts))
c.commit()
was = pr.get("ended")
pr["ended"] = False
assert events.apply_last_day(d29) == [] and not pr["ended"]                       # on the last day: still on
assert events.apply_last_day(events.last_cut(K) - 60) == []                        # 05:59 next day: still on
assert events.apply_last_day(events.last_cut(K)) == [K] and pr["ended"] and events.paused(K)
scanfix._cut_after_last_day()
assert [r[0] for r in c.execute("SELECT vid FROM ev_streams WHERE event=?", (K,))] == ["gf"]
assert c.execute("SELECT COUNT(*) FROM ev_ticks WHERE event=? AND ts>=?", (K, d01)).fetchone()[0] == 0
assert c.execute("SELECT COUNT(*) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 1
c.execute("INSERT INTO ev_ticks VALUES (?,?,?,?,?,?,?)", (K, d01 + 60, 5, 1, 5, 0, 0)); c.commit()
scanfix._cut_after_last_day()                                                      # once per last day
assert c.execute("SELECT COUNT(*) FROM ev_ticks WHERE event=?", (K,)).fetchone()[0] == 2
# the official channel's other shows don't count for PIC
ev = events.get(K)
assert not events.relevant(ev, {"vid": "x", "channel": "KRAFTON INDIA ESPORTS", "title": "PGC 2026 - Qualifying Stage - Day 1"})
print("LAST DAY OK")
