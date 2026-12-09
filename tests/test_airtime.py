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
scene._store([row("kick:a", 1000)], T + 900 + 2400, T + 900)                    # 40 minutes later: a gap, not counted as live
scene._flush_daily(c); c.commit()
m = dict(c.execute("SELECT sid, ROUND(mins, 1) FROM sc_daily"))
hw = dict(c.execute("SELECT sid, ROUND(hw, 1) FROM sc_daily"))
assert m["kick:a"] == 2 + 10 + 5 + 4, m          # 120 s + 600 s + 300 s + (gap: capped scan interval 240 s)
assert m["kick:b"] == 4 + 5, m                   # new at a long scan: the capped interval, then 5 minutes
assert hw["kick:a"] == round(1000 * (2 + 10 + 5 + 4) / 60, 1), hw
# a tournament day: scans 20 minutes apart are still counted whole
assert scene.LIVE_GAP >= scene.SCENE_BUSY_SEC + 300
c.execute("DELETE FROM sc_daily"); c.commit()
scene._store([row("kick:e", 100)], T + 10000, T + 9000)
scene._store([row("kick:e", 100)], T + 10000 + 1200, T + 10000)
scene._flush_daily(c); c.commit()
assert c.execute("SELECT ROUND(mins) FROM sc_daily WHERE sid='kick:e'").fetchone()[0] == 4 + 20   # first sighting: the capped 240 s
# last seen survives a restart
scene._prev_save()
seen = dict(scene._PREVGAME)
scene._PREVGAME.clear()
assert scene._prev_load() == len([k for k, v in seen.items() if __import__("time").time() - v[1] <= scene.LIVE_GAP])
print("AIRTIME OK")
