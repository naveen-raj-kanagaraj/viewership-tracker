"""The daily review's decisions (overrides.json) apply without a deploy. Run: python3 tests/test_overrides.py"""
import os, sys, tempfile, json
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import store, scene, ranks, events, ytextra, overrides
from tracker import scene as _sc
_sc.TWITCH_ONLY = False      # these test the signs; Twitch India is the owner's two channels (20 Dec)
scene._db(); ytextra._db()
# the repo copy is valid and has today's decisions
repo = overrides._read(os.path.join(overrides.ROOT, "overrides.json"))
assert "twitch:sazof36" in repo["block"] and "twitch:invadingdarkness" in repo["india"]
# a fetched copy (from GitHub) wins over the repo copy
class R:
    status_code = 200
    text = json.dumps({"india": ["kick:newin"], "not_india": ["Twitch:NotIn"], "block": ["kick:Botter", "yt:UCbad"],
                       "category": {"yt:UCcarry": "Gaming", "Kick:Mix": "Sports"}})
events._http.get = lambda url, **k: R()
assert overrides.fetch()
assert overrides.blocked("kick:botter") and overrides.blocked("yt:UCbad") and not overrides.blocked("yt:ucbad")
assert scene.name_blocked("Botter") and not scene.name_blocked("sazof36_fan")
assert scene.india_why({"sid": "kick:newin", "platform": "kick", "title": "x", "name": "newin"}) == (True, "owner: Indian")
assert scene.india_why({"sid": "twitch:notin", "platform": "twitch", "title": "Hindi stream", "name": "notin"}) == (False, "owner: not Indian")
# rankings: blocked channels out, category overrides in
c = store.main()
d = datetime.now(events.REPORT_TZ).date().strftime("%Y-%m-%d")
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country, ytcat) VALUES (?,?,?,1,'IN',?)",
              [("yt:UCcarry", "youtube", "CarryisLive", "Entertainment"), ("yt:UCbad", "youtube", "Bad", "Gaming"),
               ("kick:mix", "kick", "mix", None), ("kick:botter", "kick", "Botter", None)])
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [(d, s, "Other", 1000, 0, 120, 1500) for s in ("yt:UCcarry", "yt:UCbad", "kick:mix", "kick:botter")])
c.commit()
ranks.compute()
R_ = ranks._R["rows"]
assert set(R_) == {"yt:UCcarry", "kick:mix"}, sorted(R_)
assert R_["yt:UCcarry"]["category"] == "Gaming" and R_["kick:mix"]["category"] == "Sports"
# not Indian beats YouTube's self-set country (29 Nov: UH Sports, Nepal's HORAA channels ranked in India); the
# stored India flag follows the verdicts too, so India's boards and leaderboards drop them
R.text = json.dumps({"india": ["kick:newin"], "not_india": ["yt:UCnep", "kick:nepk"], "block": [], "category": {}})
assert overrides.fetch()
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country, title) VALUES (?,?,?,?,?,?)",
              [("yt:UCnep", "youtube", "Cr7 HORAA", 1, "IN", ""), ("kick:nepk", "kick", "nepk", 1, "", "BGMI live"),
               ("kick:newin", "kick", "newin", 0, "", "GTA")])
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [(d, s, "BGMI", 5000, 0, 120, 6000) for s in ("yt:UCnep", "kick:nepk", "kick:newin")])
c.commit()
scene.INDIA_SIDS.add("kick:someone")                     # india_known() is never empty on the server
scene.mark_known_india()
fl = dict(c.execute("SELECT sid, india FROM sc_channels WHERE sid IN ('yt:UCnep','kick:nepk','kick:newin')").fetchall())
assert fl == {"yt:UCnep": 0, "kick:nepk": 0, "kick:newin": 1}, fl
ranks.compute()
R_ = ranks._R["rows"]
assert R_["yt:UCnep"]["country"] == "" and R_["kick:newin"]["country"] == "IN", (R_["yt:UCnep"]["country"], R_["kick:newin"]["country"])
assert "yt:UCnep" not in {r["sid"] for r in ranks.top("all", "peak_7d", "IN")["rows"]}
# India's boards drop them before the stored flag catches up, and blocked YouTube ids leave every board
R.text = json.dumps({"india": ["kick:newin"], "not_india": ["yt:UCnep", "kick:nepk", "yt:UCnep2"], "block": ["yt:UCfake"], "category": {}})
assert overrides.fetch()
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country, title) VALUES (?,?,?,?,?,?)",
              [("yt:UCnep2", "youtube", "SkyHORAA", 1, "IN", ""), ("yt:UCfake", "youtube", "Fake NFL LIVE", 1, "IN", "")])
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [(d, s, "BGMI", 5000, 0, 120, 6000) for s in ("yt:UCnep2", "yt:UCfake")])
c.commit()
assert "yt:UCfake" in scene.blocked()
rows = {r["sid"]: r for r in scene._day_rows_read(c, d, "in", None)}
assert rows["yt:UCnep2"]["_bad"] and not rows["kick:newin"]["_bad"]
lb = {r["sid"] for r in scene.rankings("in", "peak", "week")["rows"]}
assert "kick:newin" in lb and not lb & {"yt:UCnep2", "yt:UCfake", "yt:UCnep"}, lb
# a broken download never replaces the last good copy
R.text = "not json"
assert not overrides.fetch() and "yt:UCnep" in overrides.not_india()
print("OVERRIDES OK")
# Twitch India: only Maxtern and InvadingDarkness (owner, 20 Dec)
_sc.TWITCH_ONLY = True
assert scene.india_why({"sid": "twitch:beaststatsofficial", "platform": "twitch", "title": "Indian Streamer React", "name": "x"})[0] is False
assert scene.india_why({"sid": "twitch:officialmaxtern", "platform": "twitch", "title": "", "name": "Maxtern"})[0] is True
assert scene.india_why({"sid": "twitch:InvadingDarkness", "platform": "twitch", "title": "", "name": "x"})[0] is True
print("TWITCH INDIA OK")
