"""Channel rankings for any dates, and Twitch / Kick checks (owner, 29 Nov: "give an option to choose the dates",
"twitch is still kinda sus? some channels have no live streams, and some looks like bot or fake").
Run: python3 tests/test_rank_dates.py"""
import os, sys, tempfile, json
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/d.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta
from tracker import store, scene, ranks, events, ytextra, web, profiles
scene._db(); ytextra._db(); profiles._db()
c = store.main()
T = datetime.now(events.REPORT_TZ).date()
day = lambda n: (T - timedelta(days=n)).strftime("%Y-%m-%d")
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES (?,?,?,?,?)",
              [("kick:a", "kick", "A", 1, "IN"), ("kick:b", "kick", "B", 1, "IN"), ("kick:w", "kick", "W", 0, "US"),
               ("twitch:plain", "twitch", "Plain", 1, "IN"), ("twitch:aff", "twitch", "Aff", 1, "IN"),
               ("kick:old", "kick", "Old", 1, "IN")])
# sc_daily: day, sid, game, peak, peak_at, mins, hw
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [
    (day(2), "kick:a", "BGMI", 5000, 0, 120, 6000), (day(9), "kick:a", "BGMI", 1000, 0, 60, 500),
    (day(9), "kick:b", "BGMI", 9000, 0, 120, 12000), (day(1), "kick:b", "BGMI", 800, 0, 60, 500),
    (day(1), "kick:w", "BGMI", 20000, 0, 60, 15000), (day(8), "kick:w", "BGMI", 30000, 0, 60, 20000),
    (day(1), "twitch:plain", "Just Chatting", 700, 0, 600, 4000), (day(1), "twitch:aff", "Just Chatting", 700, 0, 600, 4000),
    (day(20), "kick:old", "BGMI", 3000, 0, 120, 3000)])
# Twitch: not even an affiliate with a 400 average -> not ranked; an affiliate is
c.executemany("INSERT INTO ch_profile (sid, bio, links, checked, followers, gone, btype, created) VALUES (?,?,?,?,?,?,?,?)",
              [("twitch:plain", "", "{}", 0, None, 0, "", "2026-11-20"), ("twitch:aff", "", "{}", 0, None, 0, "affiliate", "2020-01-01")])
c.commit()
ranks.compute()
assert "twitch:plain" not in ranks._R["rows"] and "twitch:aff" in ranks._R["rows"], sorted(ranks._R["rows"])
assert ranks._not_affiliate_bot(50) and not ranks._not_affiliate_bot(49)
# Kick / Twitch rows of a period list must have streamed in it: kick:old streamed 20 days ago, not this week
assert ranks._streamed({"platform": "kick", "live_7d": None, "peak_7d": None}, "subs_7d") is False
assert ranks._streamed({"platform": "youtube"}, "subs_7d") and ranks._streamed({"platform": "kick"}, "subs_all")
assert "kick:old" not in {r["sid"] for r in ranks.top("kick", "peak_7d", "IN")["rows"]}
# any dates: the last 3 days -> A (5000) above B (800); 10 to 8 days ago -> B (9000) above A (1000)
r = ranks.top_range("kick", "peak", "IN", "", day(3), day(0))
assert [x["sid"] for x in r["rows"]] == ["kick:a", "kick:b"] and r["rows"][0]["peak_range"] == 5000, r["rows"]
assert r["rows"][0]["avg_range"] == 3000 and r["rows"][0]["live_range"] == 6000          # 6000 h over 2 h live
r = ranks.top_range("kick", "live", "IN", "", day(10), day(8))
assert [x["sid"] for x in r["rows"]] == ["kick:b", "kick:a"] and r["metric"] == "live_range"
# world rank: the US channel is #1 worldwide, so India's #1 is #2 worldwide
r = ranks.top_range("kick", "peak", "IN", "", day(10), day(0))
assert r["rows"][0]["sid"] == "kick:b" and r["rows"][0]["world_rank"] == 2, r["rows"][0]
assert "kick:w" not in {x["sid"] for x in r["rows"]}
assert "twitch:plain" not in {x["sid"] for x in ranks.top_range("twitch", "peak", "IN", "", day(3), day(0))["rows"]}
# the API: dates in the query, bad dates refused
cl = web.app.test_client()
j = cl.get(f"/api/topch?platform=kick&metric=peak_range&country=IN&from={day(3)}&to={day(0)}").json
assert [x["name"] for x in j["rows"]] == ["A", "B"] and j["from"] == day(3), j
assert cl.get(f"/api/topch?platform=kick&metric=peak_7d&country=IN&from={day(0)}&to={day(3)}").status_code == 400
assert cl.get("/api/topch?platform=kick&metric=peak_7d&country=IN&from=2026-1-1&to=x").status_code == 400
# the page offers the dates and passes world ranks to the share cards
from tracker import rankpage
h = rankpage.build_html("in")
assert "Pick dates" in h and 'id="crbtn"' in h and 'id="cal"' in h and "p.set('from',C.from)" in h and "wr:CH&&C.country?s.world_rank" in h
print("RANK DATES OK")
# every Kick / Twitch channel in India's rankings gets its profile read (followers: the viewbot test)
c.execute("UPDATE ch_profile SET checked=0 WHERE sid='twitch:aff'"); c.commit()
c.execute("UPDATE sc_channels SET india=0 WHERE sid='twitch:aff'"); c.commit()
ranks.compute()
assert ranks._R["rows"]["twitch:aff"]["country"] == "IN"
assert "twitch:aff" in profiles.due(), profiles.due()        # no follower count yet: due again, flag or not
print("PROFILES DUE OK")

# 1 Dec: one build per range, however many ask at once; one pass serves every game filter (older than the 62 days
# the rankings job keeps)
import threading as _th
ranks._RNG.clear()
calls = []
_orig = scene._db
def _counting():
    calls.append(1)
    return _orig()
scene._db = _counting
res = []
ths = [_th.Thread(target=lambda: res.append(ranks._range_vals(day(80), day(75)))) for _ in range(5)]
[t.start() for t in ths]; [t.join() for t in ths]
scene._db = _orig
assert len(calls) == 1 and len(res) == 5 and all(r == res[0] for r in res), (len(calls), len(res))
print("RANGE SINGLE BUILD OK")

# the rankings job sums last calendar month in its own pass: the date view reads it without another scan, same numbers
pe = T.replace(day=1) - timedelta(days=1)
pm = (pe.replace(day=1).strftime("%Y-%m-%d"), pe.strftime("%Y-%m-%d"))
c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (pm[0], "kick:a", "GTA V", 7000, 0, 90, 4000))
c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (pm[1], "kick:a", "GTA V", 90000, 0, 40, 900))   # 8x+: not a peak
c.commit()
ranks._RNG.clear()
ranks.compute()
assert ranks._R["month"][0] == pm, ranks._R.get("month")
ranks._R.clear(); assert ranks.load_cache() and ranks._R["month"][0] == pm      # it travels in the cache file
from_job = ranks._range_base(*pm)
assert ranks._RNG[pm][1] is ranks._R["month"][2]                                 # served from it, no scan
ranks._RNG.clear(); ranks._R["month"] = None
assert ranks._range_base(*pm) == from_job, (ranks._range_base(*pm), from_job)
assert from_job["kick:a"]["GTA V"] == (4900, 7000, 130), from_job["kick:a"]
print("RANGE FROM RANKINGS OK")

# Twitch India: only channels checked by hand (overrides 'india'); the chat-language guess is not enough
import time
from tracker import overrides as _ov
_ov._O.update(d=_ov._norm({"india": ["twitch:goodone"]}), at=time.time() + 1e6)
ranks._R["rows"].update({"twitch:goodone": dict(ranks._R["rows"].get("kick:a") or {}, sid="twitch:goodone", platform="twitch", country="IN"),
                         "twitch:guessed": dict(ranks._R["rows"].get("kick:a") or {}, sid="twitch:guessed", platform="twitch", country="IN")})
ranks._SUB.update(at=None, v={})
tw = {r["sid"] for r in ranks._subset("twitch", "IN", ranks._R.get("at"))}
assert tw == {"twitch:goodone"}, tw
assert "twitch:guessed" in {r["sid"] for r in ranks._subset("twitch", "", ranks._R.get("at"))}     # worldwide: still there
print("TWITCH INDIA CHECKED OK")

# a whole month also has views / subscribers gained and its posts' medians (owner, 1 Dec: "in the month view why is
# there no views, avg views ...")
ranks._R["month_x"] = (pm, {"yt:a": {"views": 5000000, "subs": 20000, "eng": .05, "likes": .04, "medv": 90000},
                            "yt:b": {"views": 9000000, "subs": 1000}})
ranks._SUB.update(at=None, v={})
r1 = ranks.top_range("youtube", "views", "", "", pm[0], pm[1])
assert r1["month_x"] and r1["metric"] == "views_range", r1["metric"]
got = [(x["sid"], x["views_range"]) for x in r1["rows"] if x["sid"] in ("yt:a", "yt:b")]
assert all(v for _, v in got), got
r2 = ranks.top_range("youtube", "views", "", "", day(40), day(35))          # not the month: live numbers only
assert r2["metric"] == "peak_range" and not r2["month_x"]
print("MONTH VIEWS OK")

# search a channel by name: its real place in the ranking (owner, 1 Dec)
from tracker import web as _web, auth as _auth
_auth.ENABLED = False
with _web.app.test_client() as cl:
    full_ = cl.get(f"/api/topch?platform=all&metric=peak_range&from={pm[0]}&to={pm[1]}&limit=1000").get_json()
    if full_["rows"]:
        nm = full_["rows"][-1]["name"]
        hit = cl.get(f"/api/topch?platform=all&metric=peak_range&from={pm[0]}&to={pm[1]}&q={nm[:4].lower()}").get_json()
        assert hit["matches"] >= 1 and any(r["name"] == nm and r["rank"] == full_["rows"][-1]["rank"] for r in hit["rows"]), hit
    ranks._R["month_x"] = (pm, {r["sid"]: {"views": 1000 + i} for i, r in enumerate(ranks._R["rows"].values())})
    vv = cl.get(f"/api/topch?platform=all&metric=views_range&from={pm[0]}&to={pm[1]}&limit=1000").get_json()
    if vv["rows"]:
        x = vv["rows"][-1]
        hv = cl.get(f"/api/topch?platform=all&metric=views_range&from={pm[0]}&to={pm[1]}&q={x['name'][:4].lower()}").get_json()
        assert hv["metric"] == "views_range" and any(r["sid"] == x["sid"] and r["rank"] == x["rank"] for r in hv["rows"]), hv
print("RANK SEARCH OK")

# any dates in the last 62 days come from the rankings job's own per-day sums, the same as reading the database
# (4 Dec: a week from 23 Nov read off the database took 15+ minutes on the server)
ranks.compute()
pd = ranks._days()
assert pd and pd["to"] == day(0) and day(9) in pd["days"] and day(20) in pd["days"], pd and sorted(pd["days"])
ranks._RNG.clear()
fast = ranks._range_base(day(9), day(1))
os.remove(ranks._days_path())
ranks._RNG.clear()
assert ranks._days() is None
slow = ranks._range_base(day(9), day(1))
assert fast == slow and fast, (fast, slow)
print("DAY SUMS OK")
