"""The first visitor to a slow game page gets live data at once, the full page follows (26 Dec)."""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/q.db"; os.environ["QUICK_WAIT"] = "0.2"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import web, scene
real = scene.data
def slow(*a):
    time.sleep(1.5); return real(*a)
scene.data = slow
c = web.app.test_client(); u = "/api/scene?region=global&cat=valorant&period=today"
t0 = time.time(); r = c.get(u); j = r.get_json()
assert time.time() - t0 < 1.2 and j["building"] and j["cat_name"] == "Valorant" and "watching" in j["kpis"] and "peak_today" not in j["kpis"]
assert r.headers["Cache-Control"] == "no-store" and "CDN-Cache-Control" not in r.headers
time.sleep(2.2)
r = c.get(u); full = r.get_json()
assert "building" not in full and "public" in r.headers["Cache-Control"] and set(full) <= set(j), set(full) - set(j)
k = next(k for k in web._MEMO if k.startswith("/api/scene:global::today:valorant"))
web._MEMO[k] = (time.time() - 7200, *web._MEMO[k][1:])                      # two hours old: shown with live numbers on top
j = c.get(u).get_json(); assert j["building"] and "hw_today" in j["kpis"]
print("QUICK PAGE OK")
