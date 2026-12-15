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
# peak corrections (Esports Charts): 27 Nov 752K and 11 Dec 1,021,380; totals = theirs + what the tracker added since
out = {"peak": 836457, "peak_when": "Fri 11 Dec, 06:14 PM IST",
       "days": [{"date": "2026-11-27", "peak": 594305, "at": "09:42 PM"}, {"date": "2026-12-11", "peak": 836457, "at": "06:14 PM"}],
       "last_broadcast": {"start": 1796983459, "peak": 836457, "peak_when": "06:14 PM IST", "streams": []},
       "summary": {"peak": 836457, "peak_when": "x", "best_day": {"day": "Fri 11 Dec", "peak": 836457}, "hours": 13595428,
                   "airtime_h": 58.2, "avg": 1,
                   "day_rows": [{"day": "Fri 27 Nov", "peak": 594305}, {"day": "Sun 06 Dec", "peak": 474683}]}}
eventpage.peak_fix("pmgc", out)
assert out["peak"] == 1644359 and out["peak_when"] == "Sun 13 Dec", (out["peak"], out["peak_when"])   # final day
assert [d["peak"] for d in out["days"]] == [752000, 1021653] and out["last_broadcast"]["peak"] == 1021653
assert out["summary"]["peak"] == 1644359 and out["summary"]["day_rows"][0]["peak"] == 752000 and out["summary"]["day_rows"][1]["peak"] == 474683
assert out["summary"]["hours"] == 24531083 and out["summary"]["airtime_h"] == 56.5, out["summary"]   # tracker below its base: theirs
eventpage.peak_fix("pmgc", out)
assert out["summary"]["hours"] == 24531083                                      # applied once
# the split at a corrected peak adds up to it (12 Dec: 1,021,380 shown, split 270,285 + 566,172)
o = {"peak": 836457, "peak_official": 304978, "peak_watch": 573993,
     "days": [{"date": "2026-12-11", "peak": 836457, "split": {"official": 270285, "watch": 566172}}],
     "last_broadcast": {"start": 1796983459, "peak": 836457, "split": {"official": 270285, "watch": 566172, "community": 0},
                        "peak_official": 304978, "peak_watch": 573993, "streams": []}}
eventpage.peak_fix("pmgc", o); eventpage.peak_fix("pmgc", o)
sp = o["days"][0]["split"]
assert sum(sp.values()) == 1021653 and sp["official"] == 330128, sp
assert sum(o["last_broadcast"]["split"].values()) == 1021653 and o["last_broadcast"]["peak_watch"] == 691525
assert o["peak_official"] == 330128 and o["peak_watch"] == 691525
assert events.peak_floor("pmgc", 500000) == 1644359 and events.peak_floor("pmgc", 1700000) == 1700000 and events.peak_floor("cegc", 5) == 5
# events with no corrections must pass through untouched (12 Dec: an unset variable broke every other event page)
for k in ("cegc", "bmic", "pmgc"):
    for o in ({}, {"summary": None}, {"summary": {"peak": 5}}, {"last_broadcast": None, "wp": []}):
        eventpage.peak_fix(k, o)
print("DAY KEEP OK")

# a stray late session on the fixed day keeps its own numbers (14 Dec: 891 shown as 16,44,359)
from tracker import eventpage as _ep, events as _ev
_ev.PRESETS.setdefault("zz", {})["peak_fix"] = [{"peak": 1644359, "date": "2026-12-13"}]
_o = {"peak": 900000, "days": [], "last_broadcast": {"start": 1797184860, "peak": 891, "split": {"official": 4, "watch": 887}}}
_ep.peak_fix("zz", _o)
assert _o["last_broadcast"]["peak"] == 891 and _o["peak"] == 1644359, _o
_o = {"peak": 900000, "days": [], "last_broadcast": {"start": 1797150000, "peak": 774130, "split": {"official": 300000, "watch": 474130}}}
_ep.peak_fix("zz", _o)
assert _o["last_broadcast"]["peak"] == 1644359
print("STRAY SESSION OK")

