"""The owner's network gets the full data with auth=1, signed in or not (owner, 29 Nov: the nightly review's browser
isn't signed in: "let it work here locally? my ip should work"). Run: python3 tests/test_trust_net.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/t.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import store, scene, ranks, events, ytextra, web, auth
scene._db(); ytextra._db()
c = store.main()
d = datetime.now(events.REPORT_TZ).date().strftime("%Y-%m-%d")
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES (?,?,?,1,'IN')", [(f"twitch:t{i}", "twitch", f"T{i}") for i in range(30)])
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [(d, f"twitch:t{i}", "GTA V", 100 + i, 0, 60, 50 + i) for i in range(30)])
c.commit()
from tracker import overrides as _ov     # Twitch India lists only hand-checked channels
_ov._O.update(d=_ov._norm({"india": [f"twitch:t{i}" for i in range(30)]}), at=time.time() + 1e6)
ranks.compute()
auth.ENABLED = True
cl = web.app.test_client()
U = "/api/topch?platform=twitch&metric=peak_7d&country=IN&limit=100&auth=1"
HOME, CAFE = {"CF-Connecting-IP": "81.2.69.160"}, {"CF-Connecting-IP": "93.184.216.34"}
assert cl.get(U, headers=HOME).json.get("locked")                         # nobody trusted yet: the visitor answer
# the owner uses the site signed in from home: home is trusted for a week
auth.user = lambda: {"email": "owner@x.com", "name": "O", "picture": "", "weekly": 0}
auth.admins = lambda: {"owner@x.com"}
assert cl.get("/auth/me", headers=HOME).json["admin"] is True
cl.delete_cookie("lge_own")        # (that browser is now remembered as the owner's; these checks are another device)
auth.user = lambda: None
j = cl.get(U, headers=HOME).json
assert not j.get("locked") and len(j["rows"]) == 30, j.get("locked")     # the review's browser at home: everything
r = cl.get(U, headers=HOME)
assert "no-store" in r.headers["Cache-Control"]                            # never kept by Cloudflare
assert cl.get(U, headers=CAFE).json.get("locked")                          # another network: still locked
assert cl.get(U.replace("&auth=1", ""), headers=HOME).json.get("locked")   # without auth=1: the cached visitor view
# IPv6: the /64 counts, the device part changes
auth.user = lambda: {"email": "owner@x.com", "name": "O", "picture": "", "weekly": 0}
cl.get("/auth/me", headers={"CF-Connecting-IP": "2a01:4f8:1:2:aaaa::1"}); cl.delete_cookie("lge_own")
auth.user = lambda: None
assert not cl.get(U, headers={"CF-Connecting-IP": "2a01:4f8:1:2:bbbb::9"}).json.get("locked")
assert cl.get(U, headers={"CF-Connecting-IP": "2a01:4f8:1:3::9"}).json.get("locked")
# a visitor who isn't the owner never adds a network; trust ends after TRUST_DAYS
auth.user = lambda: {"email": "fan@x.com", "name": "F", "picture": "", "weekly": 0}
cl.get("/auth/me", headers=CAFE)
auth.user = lambda: None
assert cl.get(U, headers=CAFE).json.get("locked")
v = store.kv_get("trusted_nets"); v["81.2.69.160"] = time.time() - 1; store.kv_set("trusted_nets", v); auth._TR["at"] = 0
assert cl.get(U, headers=HOME).json.get("locked")
print("TRUST NET OK")
# the server itself and local networks are never trusted (internal requests have no Cloudflare header)
auth.user = lambda: {"email": "owner@x.com", "name": "O", "picture": "", "weekly": 0}
cl.get("/auth/me"); cl.get("/auth/me", headers={"CF-Connecting-IP": "192.168.1.5"}); cl.delete_cookie("lge_own")
auth.user = lambda: None
assert cl.get(U).json.get("locked") and cl.get(U, headers={"CF-Connecting-IP": "192.168.1.5"}).json.get("locked")
print("TRUST NET LOCAL OK")
