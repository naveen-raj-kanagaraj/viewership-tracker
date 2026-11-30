"""Auto-update holds code while a broadcast is on: an official stream live AND the 2-second counter recording (or a
fresh start). 30 Nov: PMGC's PT-BR stream stayed up for hours after the main broadcast ended and the counter had
stopped, and every update waited all evening. Run: python3 tests/test_on_air.py"""
import os, sys, time, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from collections import deque
from tracker import events, autoupdate

events._LIVE.clear(); events._MEMT.clear()
autoupdate._BOOT = time.time() - 3600
events._LIVE["pmgc"] = {"x": {"kind": "official"}}
assert not autoupdate._on_air()                                    # PT-BR still up, the counter stopped long ago
events._MEMT["pmgc"] = deque([(time.time() - 30, 1, 1, 1, 0, 0)])
assert autoupdate._on_air()                                        # the counter is recording: on air
events._MEMT["pmgc"] = deque([(time.time() - 4000, 1, 1, 1, 0, 0)])
assert not autoupdate._on_air()
autoupdate._BOOT = time.time() - 60
assert autoupdate._on_air()                                        # just started: the counter may not have begun
events._LIVE["pmgc"] = {"x": {"kind": "watch party"}}
assert not autoupdate._on_air()                                    # watch parties alone are not the broadcast
print("ON AIR OK")
