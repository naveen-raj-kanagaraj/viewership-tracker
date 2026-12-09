"""A channel live at two scans is counted live all the time in between, even when a scan took longer than 4 minutes
(9 Dec: hours watched 10-50% under Streams Charts for the same average viewers). Run: python3 tests/test_airtime.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import store, scene, events
scene._db(); c = store.main()
T = int(datetime(2026, 12, 3, 12, 0, tzinfo=events.REPORT_TZ).timestamp())
row = lambda sid, v: {"sid": sid, "platform": "kick", "name": sid[5:], "url": "", "game": "GTA 6", "viewers": v}
scene._store([row("kick:a", 1000)], T, None)                                  # first sighting: one scan interval (120 s)
scene._store([row("kick:a", 1000), row("kick:b", 500)], T + 600, T)            # a 10-minute scan: a counted 10 min, b new
scene._store([row("kick:a", 1000), row("kick:b", 500)], T + 900, T + 600)      # 5 minutes
scene._store([row("kick:a", 1000)], T + 900 + 1800, T + 900)                    # 30 minutes later: a gap, not counted as live
scene._flush_daily(c); c.commit()
m = dict(c.execute("SELECT sid, ROUND(mins, 1) FROM sc_daily"))
hw = dict(c.execute("SELECT sid, ROUND(hw, 1) FROM sc_daily"))
assert m["kick:a"] == 2 + 10 + 5 + 4, m          # 120 s + 600 s + 300 s + (gap: capped scan interval 240 s)
assert m["kick:b"] == 4 + 5, m                   # new at a long scan: the capped interval, then 5 minutes
assert hw["kick:a"] == round(1000 * (2 + 10 + 5 + 4) / 60, 1), hw
print("AIRTIME OK")
