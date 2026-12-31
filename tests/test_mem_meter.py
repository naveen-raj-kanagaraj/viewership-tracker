"""31 Dec: Kick's channel answers are kept small, and the memory meter names the big containers.
Run: python3 tests/test_mem_meter.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/k.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events, ytextra, memdiag, scene, web
full = {"id": 1, "followers_count": 5, "chatroom": {"id": 77, "x": 1}, "previous_livestreams": [{"t": "x" * 100}] * 50,
        "user": {"profile_pic": "p.png", "bio": "hi", "instagram": "ig", "agreed": True}}
class R:
    status_code = 200
    def json(self): return full
class H:
    def get(self, *a, **k): return R()
_h, events._http = events._http, H()
k = ytextra.kick_info("abc")
assert k["followers_count"] == 5 and k["chatroom"]["id"] == 77 and k["user"]["bio"] == "hi" and k["user"]["instagram"] == "ig"
assert "previous_livestreams" not in k and k["user"]["profile_pic"] == "p.png"
assert ytextra._kick_slim({}) == {"followers_count": None, "chatroom": {"id": None}, "user": {}}
for i in range(3001):
    ytextra._KINFO[f"s{i}"] = (time.time() - 4000, {})
ytextra.kick_info("new")
assert set(ytextra._KINFO) == {"abc", "new"}
events._http = _h
scene._YTITLE.update({f"v{i}": "t" * 200 for i in range(20000)})
scene._SIDX["rows"] = [(f"yt:UC{i}", "name" * 5, "z" * 50) for i in range(50000)]
t = time.time(); e = memdiag.estimate()
d = {x[0]: x for x in e}
assert 4 < d["scene._SIDX[rows]"][2] < 25, d
assert "scene._YTITLE" in d and time.time() - t < 5, e
m = memdiag.meter()
assert m["blocks_m"] > 0, m
print("MEM METER OK", m, e[:3])
