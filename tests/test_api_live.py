"""YouTube live counts through the Data API (11 Dec, 600,000 units/day): 50 streams a call, ended / gone / hidden
counts handled, the scan's page reads only for what the API can't answer, and nothing when the quota runs low.
Run: python3 tests/test_api_live.py"""
import os, sys, tempfile, time
os.environ.update(TRACKER_DB=tempfile.mkdtemp() + "/a.db", YOUTUBE_API_KEY="k")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events, scene
calls = []
class R:
    def __init__(s, j): s.j, s.status_code, s.text = j, 200, ""
    def json(s): return s.j
def fake_get(url, params=None, **k):
    ids = params["id"].split(",")
    calls.append(len(ids))
    items = []
    for v in ids:
        if v.startswith("end"):
            items.append({"id": v, "liveStreamingDetails": {"actualEndTime": "x"}})
        elif v.startswith("hid"):
            items.append({"id": v, "liveStreamingDetails": {}})
        elif not v.startswith("gon"):
            items.append({"id": v, "liveStreamingDetails": {"concurrentViewers": str(len(v) * 10 + int(v[-1]))}})
    return R({"items": items})
events._http.get = fake_get
vids = [f"live{i:07d}" for i in range(120)] + ["endaaaaaaaa", "hidaaaaaaaa", "gonaaaaaaaa"]
assert events.api_prefetch(vids) == 121 and calls == [50, 50, 23]
assert events.api_cached("live0000003") == 113 and events.api_cached("endaaaaaaaa") is None
assert events.api_cached("gonaaaaaaaa") is None and events.api_cached("hidaaaaaaaa") is events._MISS
assert events.api_prefetch(vids) == 0 and len(calls) == 3                # fresh: not asked again
assert scene._safe_count("live0000007") == 117                           # the scan uses it, no page read
events._APIL.clear(); calls.clear()
events.store.kv_set("ytq", {__import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d"): int(events.YT_QUOTA * .9)})
events._YTQ.update(day="", n=0)
assert events.api_prefetch(vids) == 0 and not calls                      # quota above 80%: pages only
print("API LIVE OK")
