"""The 2-second poll as numbers only for streams the page already has (24 Dec, speed)."""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/l.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import web
row = lambda sid, v, title="BGMI live": {"sid": sid, "platform": "youtube", "name": sid, "url": "u", "logo": "l" * 200, "game": "BGMI",
                                         "title": title, "section": "gaming", "viewers": v, "peak": v}
key = ("in", "", "")
web._LSTAT.clear()
a = web._live_lite(key, {"live": [row("a", 10), row("b", 20)]})
assert all("title" in r for r in a["live"]) and a["lite"] == 1                       # new: whole
t0 = time.time
time.time = lambda: t0() + 100                                                       # 100 s later, nothing changed
b = web._live_lite(key, {"live": [row("a", 11), row("b", 21, "NEW TITLE"), row("c", 5)]})
time.time = t0
got = {r["sid"]: r for r in b["live"]}
assert "title" not in got["a"] and got["a"]["viewers"] == 11 and got["a"]["peak"] == 11   # numbers only
assert got["b"]["title"] == "NEW TITLE" and got["c"]["name"] == "c"                  # changed / new: whole
import json
full = len(json.dumps({"live": [row(str(i), i) for i in range(300)]}))
web._LSTAT.clear(); web._live_lite(key, {"live": [row(str(i), i) for i in range(300)]})
time.time = lambda: t0() + 100
lite = len(json.dumps(web._live_lite(key, {"live": [row(str(i), i) for i in range(300)]})))
time.time = t0
assert lite < full / 4, (lite, full)
c = web.app.test_client()
j = c.get("/api/scene/live?region=in&lite=1").get_json()
assert j.get("lite") == 1 and "live" in j
print("LIVE LITE OK", full, "->", lite)
