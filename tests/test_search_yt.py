"""YouTube-like search (owner, 23 Dec): ranked by match x size, no throwaway accounts, chips and filters."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("TRACKER_DB", os.path.join(tempfile.mkdtemp(), "t.db"))
from tracker import scene, ranks, ytextra, vsearch

nm = scene.name_match
assert nm("scout", "Scout") == 1 and nm("battle in", "Battle.In") == 1 and nm("invading darkness", "InvadingDarkness") == 1
assert nm("scout", "ScoutOP") == .8 and nm("scout", "Team Scout") == .7 and nm("scout", "Boy Scouts") == .55
assert nm("scout", "Rescouts") == .35 and nm("scout", "Mortal") == 0

def row(sid, name, peak=0, india=1, title=""):
    return (sid, name, name.lower(), title.lower(), sid.split(":")[0].replace("yt", "youtube"), "", "", time.time(), "BGMI", title, india, peak)
rows = [row("yt:SCOUT", "Scout", 90000), row("yt:junk1", "scout", 0), row("yt:junk2", "Scout Gaming 123", 0),
        row("yt:mid", "Scout Fan Club", 300), row("yt:boy", "Boy Scouts", 0), row("kick:live1", "randomguy", 0, title="scout watch party live")]
R = {"yt:SCOUT": {"size": 5_200_000, "peak_all": 90000, "live_all": 2_000_000}, "yt:junk1": {"size": 2},
     "yt:junk2": {"size": 40}, "yt:mid": {"size": 12000, "peak_all": 300}, "yt:boy": {"size": 900_000},
     "kick:live1": {"size": 3000, "peak_all": 800}}
ranks._R["rows"] = R
scene._publish({r[0]: r for r in rows}, {})
scene._SIDX["ts"] = time.time()
scene._LIVE.clear(); scene._LIVE["kick:live1"] = {"name": "randomguy", "title": "scout watch party live", "viewers": 650, "platform": "kick", "india": True}
vsearch.search = lambda *a, **k: []
res = scene.search("scout", "in", kind="all")
names = [c["name"] for c in res["channels"]]
assert names[0] == "Scout", names
assert "scout" not in names[1:] and "Scout Gaming 123" not in names, names        # 2 and 40 subscribers: hidden
assert names.index("Boy Scouts") > 0 and "Scout Fan Club" in names, names
assert res["live"] and res["live"][0]["sid"] == "kick:live1", res["live"]
assert res["strong"] >= 2
pop = scene.search("scout", "in", kind="channels", prio="popularity")
assert [c["name"] for c in pop["channels"]][:2] == ["Scout", "Boy Scouts"], pop["channels"]
assert scene.search("scout", "in", kind="videos")["channels"] == []
# exact name, small but real: shown
R["yt:junk2b"] = {"size": 150}
scene._publish({**{r[0]: r for r in rows}, "yt:junk2b": row("yt:junk2b", "Battle.In", 0)}, {})
assert [c["name"] for c in scene.search("battle in", "in", kind="channels")["channels"]] == ["Battle.In"]
assert scene.search("battl", "in", kind="channels")["channels"] == []          # 150 subscribers, not the exact name

assert ytextra.subs_num("2 subscribers") == 2 and ytextra.subs_num("1.2K subscribers") == 1200 and ytextra.subs_num("5.3M subscribers") == 5_300_000
got = ytextra.keep_real("battlein", {"youtube": [
    {"sid": "yt:a", "name": "Battle.In", "handle": "@BattleIn", "subs_text": "2 subscribers"},
    {"sid": "yt:b", "name": "Battleon", "handle": "@BattleonIn", "subs_text": "716 subscribers"},
    {"sid": "yt:c", "name": "Battle In Gaming", "handle": "@big", "subs_text": "48.1K subscribers"},
    {"sid": "yt:d", "name": "BATTLE. IN", "handle": "@battleIn387", "subs_text": "150 subscribers"}],
    "twitch": [{"sid": "twitch:x", "handle": "battleinx", "live": False}, {"sid": "twitch:battlein", "handle": "battlein", "live": False}], "kick": []})
assert [x["sid"] for x in got["youtube"]] == ["yt:c", "yt:d"], got["youtube"]
assert [x["sid"] for x in got["twitch"]] == ["twitch:battlein"]
# the exact name vs a much bigger channel that starts with it (23 Dec: Snax on Twitch above Snax Gaming)
rows2 = [row("twitch:snax", "Snax", 2150, title=""), row("yt:snaxg", "Snax Gaming", 417921)]
R.update({"twitch:snax": {"size": 340039, "peak_all": 2150}, "yt:snaxg": {"size": 2_780_000, "peak_all": 417921, "live_all": 900000}})
scene._publish({r[0]: r for r in rows2}, {})
assert [c["name"] for c in scene.search("snax", "global", kind="channels")["channels"]] == ["Snax Gaming", "Snax"]
assert [c["name"] for c in scene.search("snax", "in", kind="channels")["channels"]] == ["Snax Gaming"]     # Twitch India: 2 channels only
rows3 = [row("kick:krsnaxp", "krsnaxp", 121), row("kick:lammysnax", "lammysnax", 2264)]
R.update({"kick:krsnaxp": {"size": 20, "peak_all": 121}, "kick:lammysnax": {"size": 6969, "peak_all": 2264}})
scene._publish({r[0]: r for r in rows2 + rows3}, {})
assert [c["name"] for c in scene.search("snax", "in", kind="channels")["channels"]] == ["Snax Gaming", "lammysnax"]
rows4 = rows2 + rows3[1:] + [row("kick:tt", "krsnaxp2", 121, title="watching snax live")]
R["kick:tt"] = {"size": 20, "peak_all": 121}
scene._publish({r[0]: r for r in rows4}, {})
assert "krsnaxp2" not in [c["name"] for c in scene.search("snax", "in", kind="all")["channels"]]
print("SEARCH YT OK")
