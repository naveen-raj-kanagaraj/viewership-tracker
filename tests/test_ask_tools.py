"""The Ask box's lookups (tracker/ask_tools.py): names, nicknames and typos; rankings and a channel's real place;
one channel; compare; number formats; how the site works; errors never raise.
Run: python3 tests/test_ask_tools.py"""
import os, sys, tempfile, json
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import timedelta
from tracker import store, scene, ranks, events, ytextra, profiles, ask_tools as A

scene._db(); ytextra._db(); profiles._db()
c = store.main()
T = A.ist_now().date()
day = lambda n: (T - timedelta(days=n)).strftime("%Y-%m-%d")

# number formats like the site
assert A.fmt(272629, india=True) == "2,72,629" and A.fmt(272629) == "272,629"
assert A.fmt(12345678, india=True) == "1,23,45,678" and A.fmt(999, india=True) == "999" and A.fmt(None) == "-"
assert A.norm_name("MortaL") == A.norm_name("mortal_yt") == A.norm_name("Mortal Gaming") == "mortal"
print("FORMATS OK")

ch = [("yt:UCmortal", "youtube", "MortaL", 1, "IN"), ("yt:UCjonathan", "youtube", "Jonathan Gaming", 1, "IN"),
      ("kick:rachitroo_1", "kick", "rachitroo_1", 1, "IN"), ("kick:neyoo_gaming", "kick", "neyoo_gaming", 1, "IN"),
      ("twitch:shroud", "twitch", "shroud", 0, "US"), ("yt:UCmortalfan", "youtube", "Mortal Fan Club", 1, "IN")]
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES (?,?,?,?,?)", ch)
rows = []
for n in range(0, 40):
    rows += [(day(n), "yt:UCmortal", "BGMI", 9000 + n, 0, 180, 18000), (day(n), "yt:UCjonathan", "BGMI", 12000, 0, 120, 16000),
             (day(n), "kick:rachitroo_1", "Just Chatting", 3000, 0, 240, 9000), (day(n), "kick:neyoo_gaming", "Just Chatting", 40000, 0, 200, 70000),
             (day(n), "twitch:shroud", "PUBG: Battlegrounds", 20000, 0, 300, 80000), (day(n), "yt:UCmortalfan", "BGMI", 40, 0, 60, 30)]
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", rows)
c.executemany("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)",
              [(day(n), "yt:UCmortal", 7000000 + 1000 * (40 - n), 900000000 + 100000 * (40 - n), None, 0) for n in range(40, -1, -1)])
c.commit()
ranks.compute()
scene._search_build()

# names, nicknames, typos
for q in ("MortaL", "mortal", "Mortal", "naman", "mortall", "Mortal_yt"):
    m = A.find_channel(q)["matches"]
    assert m and m[0]["sid"] == "yt:UCmortal", (q, [x["name"] for x in m])
f = A.find_channel("mortal")
assert f["note"] == "", f["note"]                         # the exact name wins; no need to ask
assert A.find_channel("jonathan")["matches"][0]["sid"] == "yt:UCjonathan"
assert A.find_channel("rachitroo", platform="kick")["matches"][0]["sid"] == "kick:rachitroo_1"
assert A.find_channel("x")["error"]
print("NAMES OK")

# rankings: same numbers and places as the rankings page
r = A.rankings("hours", "30d", "kick", "IN")
assert r["top"][0]["name"] == "neyoo_gaming" and r["top"][1]["name"] == "rachitroo_1", r["top"]
assert r["top"][0]["display"].endswith(" h") and r["top"][0]["value"] == ranks._R["rows"]["kick:neyoo_gaming"]["live_30d"]
assert r["list"]["country"] == "India" and "/india/rankings?" in r["links"][0]
r = A.rankings("hours", platform="kick", country="IN", name="rachitroo")
assert r["matches"][0]["rank"] == 2, r                    # its real place, not 1
r = A.rankings("peak", "30d", "youtube", "IN")
assert [x["name"] for x in r["top"][:2]] == ["Jonathan Gaming", "MortaL"], r["top"]
r = A.rankings("peak", platform="youtube", country="IN", date_from=day(3), date_to=day(1))
assert r["list"]["when"] == f"{day(3)} to {day(1)}" and r["top"][0]["name"] == "Jonathan Gaming", r
assert A.rankings("bogus")["error"]
assert "Not in this list" in A.rankings("peak", platform="youtube", country="IN", name="shroud")["note"]
print("RANKINGS OK")

# one channel, compare
s = A.channel_stats("yt:UCmortal")
assert s["name"] == "MortaL" and s["periods"]["30d"]["peak"]["value"] == ranks._R["rows"]["yt:UCmortal"]["peak_30d"], s["periods"]
assert s["links"][0].endswith("/india/ch/yt:UCmortal") and "," in s["periods"]["all"]["hours_watched"]["display"]
assert A.channel_stats("not a sid")["error"]
cp = A.compare(["yt:UCmortal", "yt:UCjonathan", "yt:nobody"], "7d")
assert cp["channels"][0]["peak"]["value"] == ranks._R["rows"]["yt:UCmortal"]["peak_7d"] and "not in the rankings" in cp["channels"][2]["note"]
print("CHANNELS OK")

# games, tournaments (page functions stubbed: no scan here)
scene.categories = lambda region, limit=200, rng="1m", **kw: {"updated": 0, "rows": [
    {"game": "BGMI", "slug": "bgmi", "viewers": 123456, "streams": 900, "change": 12.5, "peak30": 2000000, "hw30": 5000000}]}
g = A.game_stats("bgmi", "in")
assert g["viewers_now"]["display"] == "1,23,456" and g["peak_in_range"]["value"] == 2000000 and g["links"][0].endswith("/india/c/bgmi")
scene.tours_overview = lambda region: {"tracked": [{"name": "PGC 2026", "key": "lp-pgc-2026-4949", "url": "/e/lp-pgc-2026-4949/"}],
                                       "tournaments": [{"name": "BOM 2026", "slug": "bom-2026"}]}
scene.tour_data = lambda name, region: {"name": name, "slug": "bom-2026", "peak": 5000, "hw": 12000, "status": "live", "days": []}
t = A.tournament_summary("bom")
assert t["tournament"] == "BOM 2026" and t["peak"]["value"] == 5000 and "split" in t["note"], t
assert A.find_tournament("PGC")["key"] == "lp-pgc-2026-4949"
store.kv_set("events", {"pic": {"key": "pic", "name": "PIC 2026"}})   # ended: gone from the tournaments page (4 Dec)
t = A.find_tournament("PIC 2026")
assert t["key"] == "pic" and t["_region"] == "in" and t["url"] == "/e/pic/", t
assert A.find_tournament("PUBG India Challenge 2026")["key"] == "pic"          # the long name (7 Dec eval miss)
store.kv_set("events", {})
assert A.tournament_summary("nothing like it")["error"]
print("GAMES AND TOURNAMENTS OK")

# how the site works; the model's entry point
assert "10+ minutes" in A.site_info("how are rankings made")["text"] or "10+ minutes" in A.site_info("rankings")["text"]
assert A.site_info("predict")["links"][0].endswith("/predict")
assert A.run("nope", {})["error"] and "bad arguments" in A.run("rankings", {"wrong": 1})["error"]
out = A.run("find_channel", {"name": "naman"})
assert out["matches"][0]["sid"] == "yt:UCmortal" and "_ms" in out
assert {t["name"] for t in A.TOOLS} == set(A._FN)
json.dumps(A.TOOLS)
for k in ("predict", "email", "users"):                  # nothing private in what the model can call
    assert not any(k in t["name"] for t in A.TOOLS)
print("TOOL ENTRY OK")

# the checking endpoint: full access only, the same result as run()
from tracker import web as _web, auth as _auth
_auth.ENABLED = False                                    # sign-in off: everything open, as in the other page tests
with _web.app.test_client() as cl:
    j = cl.get('/api/ask/lookup?tool=find_channel&args={"name":"naman"}').json
    assert j["matches"][0]["sid"] == "yt:UCmortal", j
    assert cl.get("/api/ask/lookup?tool=rankings&args=notjson").status_code == 400
    _auth.full = lambda: False
    assert cl.get('/api/ask/lookup?tool=site_info&args={}').status_code == 403
print("LOOKUP ENDPOINT OK")

# a date range that takes too long: the answer doesn't hang (the sum keeps going in the background)
import time as _time
_tr = ranks.top_range
ranks.top_range = lambda *a, **k: _time.sleep(3) or {"rows": []}
A.RANGE_WAIT = 1
assert "still adding up" in A.rankings("peak", platform="youtube", country="IN", date_from=day(9), date_to=day(8))["error"]
ranks.top_range, A.RANGE_WAIT = _tr, 25
print("SLOW RANGE OK")

# 7 Dec holdout fixes
scene.live_data = lambda slug, region: {"updated": 0, "live": [{"sid": "kick:neyoo_gaming", "name": "neyoo_gaming", "platform": "kick",
                                       "viewers": 40000, "game": "Just Chatting"}], "live_count": 1, "live_total": 40000, "india_total": 40000}
assert A.live_now("in", "all")["streams"][0]["name"] == "neyoo_gaming"          # 'all' named no stream
ranks._R["daily_from"] = day(30)
e = A.rankings("peak", date_from="2026-09-01", date_to="2026-09-30", country="IN")
assert "begin on " + day(30) in e["error"], e                                  # before the data: says when it begins
assert A.rankings("hours", "today", country="IN")["list"]["when"] == f"{day(0)} to {day(0)}"
assert A.rankings("hours", country="IN")["list"]["platform"] == "all"         # all platforms unless named
hs = A.rankings("hours_streamed", "7d", country="IN")
assert hs["top"][0]["name"] == "rachitroo_1" and hs["top"][0]["display"].endswith(" h live"), hs   # 240 min a day
assert "begin on" in A.site_info("coverage")["text"] and "viewbot" in A.site_info("flags")["text"].lower()
scene.categories = lambda region, limit=200, rng="1m", **kw: {"updated": 0, "rows": [
    {"game": "BGMI", "slug": "bgmi", "viewers": 1000, "hw30": 500000, "peak30": 90000},
    {"game": "GTA 6", "slug": "gta-6", "viewers": 9000, "hw30": 800000, "peak30": 50000}]}
gr = A.game_rankings("hours", "7d", "in")
assert [x["game"] for x in gr["top"]] == ["GTA 6", "BGMI"] and A.game_rankings("peak")["top"][0]["game"] == "BGMI"
ytextra.window_superchats = lambda d0, d1: {"yt:UCmortal": {"usd": 120.5, "inr": 10000, "count": 12},
                                             "yt:UCjonathan": {"usd": 300.0, "inr": 25000, "count": 30}}
sc = A.superchats("7d", country="IN")
assert [x["name"] for x in sc["top"]] == ["Jonathan Gaming", "MortaL"] and sc["top"][0]["inr"] == "25,000", sc
assert A.superchats("24h", sid="yt:UCmortal")["super_chats"]["count"] == 12
assert A.superchats("24h", sid="yt:UCnobody")["super_chats"] is None
assert {"game_rankings", "superchats"} <= {t["name"] for t in A.TOOLS} and set(A._FN) == {t["name"] for t in A.TOOLS}
print("HOLDOUT FIXES OK")
assert "approximate" in A.rankings("subs_gained", "30d", country="IN").get("note", "")
print("ROUNDED GAINS OK")
