"""Event day boards: past days kept once worked out (owner, 11 Dec: a day took 20-90 s to open), today from the
30-second samples; the owner's PMGC peak correction (752K on 27 Nov). Run: python3 tests/test_day_keep.py"""
import os, sys, tempfile, time
from datetime import datetime
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/d.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events, eventpage, store
c = events._db()
d0 = datetime(2026, 11, 27, tzinfo=events.REPORT_TZ).timestamp()
with store._lock:
    c.execute("INSERT INTO ev_streams (event, vid, channel, channel_id, title, kind) VALUES ('pmgc','v1','A','UC1','PMGC','watch party')")
    for i in range(10):
        c.execute("INSERT INTO ev_samples (event, ts, vid, viewers) VALUES ('pmgc', ?, 'v1', ?)", (d0 + 3600 + i * 30, 1000 + i))
        c.execute("INSERT INTO ev_fine (event, ts, vid, viewers) VALUES ('pmgc', ?, 'v1', ?)", (d0 + 3600 + i * 2, 2000 + i))
    c.commit()
a = events.day_streams("pmgc", "2026-11-27")
assert a["watch"][0]["peak"] == 1009                       # not kept yet: the 30 s samples, at once
assert events.day_keep("pmgc", "2026-11-27") and not events.day_keep("pmgc", "2026-11-27")
events._DAYS.clear()
b = events.day_streams("pmgc", "2026-11-27")
assert b["watch"][0]["peak"] == 2009 and store.kv_get("evday:pmgc:2026-11-27")   # kept, full resolution
# peak correction
out = {"peak": 594305, "peak_when": "Fri 27 Nov, 09:42 PM IST", "days": [{"date": "2026-11-27", "peak": 594305, "at": "09:42 PM"}],
       "summary": {"peak": 594305, "peak_when": "x", "best_day": {"day": "Fri 27 Nov", "peak": 594305},
                   "day_rows": [{"day": "Fri 27 Nov", "peak": 594305}, {"day": "Sun 06 Dec", "peak": 474683}]}}
eventpage.peak_fix("pmgc", out)
assert out["peak"] == 752000 and out["peak_when"] == "Fri 27 Nov" and out["days"][0]["peak"] == 752000
assert out["summary"]["peak"] == 752000 and out["summary"]["day_rows"][0]["peak"] == 752000 and out["summary"]["day_rows"][1]["peak"] == 474683
assert events.peak_floor("pmgc", 500000) == 752000 and events.peak_floor("pmgc", 900000) == 900000 and events.peak_floor("cegc", 5) == 5
print("DAY KEEP OK")
