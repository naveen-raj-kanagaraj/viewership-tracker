"""Twitch channels judged Indian but not yet approved in overrides.json 'india' are listed for the daily review
(owner, 20 Dec: "i want all indian twitch channels"); approved, blocked and not_india ones are left out.
Run: python3 tests/test_twitch_candidates.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/c.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import ranks, overrides, scene

overrides.india = lambda: ["twitch:approved"]
overrides.blocked = lambda sid: sid.lower() == "twitch:botted"
scene.blocked = lambda: set()
scene.not_india_ids = lambda: {"twitch:foreign"}
scene.name_blocked = lambda n: False


def row(sid, country="IN", peak=100, platform="twitch"):
    return {"sid": sid, "platform": platform, "country": country, "name": sid.split(":")[1], "category": "Gaming",
            "game": "GTA V", "peak_30d": peak, "avg_30d": peak // 4, "live_30d": 10, "peak_7d": peak}


ranks._R["at"] = 1
ranks._R["rows"] = {r["sid"]: r for r in [row("twitch:approved"), row("twitch:botted"), row("twitch:foreign"),
                                            row("twitch:us", country="US"), row("kick:k", platform="kick"), row("twitch:small", peak=50),
                                            row("twitch:big", peak=900)]}
got = [x["sid"] for x in ranks.twitch_in_candidates()]
assert got == ["twitch:big", "twitch:small"], got
assert [x["sid"] for x in ranks.twitch_in_candidates(1)] == ["twitch:big"]
print("TWITCH CANDIDATES OK")
