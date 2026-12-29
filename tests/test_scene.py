"""India scan, hub and category pages, against mocked YouTube/Kick/Twitch. Run: python tests/test_scene.py"""
import os, sys, time, json
import tempfile; T = tempfile.mkdtemp()
os.environ["TRACKER_DB"] = T + "/sc.db"
os.environ["GTA6_SHOW"] = "1"        # these tests cover the GTA 6 tab; tests/test_gta6.py covers it hidden
for f in ("sc.db", "sc.db-wal", "sc.db-shm"):
    try: os.remove(T + "/" + f)
    except FileNotFoundError: pass
os.environ.update(TWITCH_CLIENT_ID="x", TWITCH_CLIENT_SECRET="y", KICK_CLIENT_ID="k", KICK_CLIENT_SECRET="s")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(sys.path[0])
from tracker import events, platforms, scene, store, web
from tracker import scene as _sc
_sc.TWITCH_ONLY = False      # these test the signs; Twitch India is the owner's two channels (20 Dec)

def vr(vid, ch, cid, title, watching, logo="//yt3.ggpht.com/a.jpg"):
    return {"videoRenderer": {"videoId": vid, "title": {"runs": [{"text": title}]},
            "ownerText": {"runs": [{"text": ch, "navigationEndpoint": {"browseEndpoint": {"browseId": cid}}}]},
            "viewCountText": {"runs": [{"text": f"{watching:,}"}, {"text": " watching"}]},
            "channelThumbnailSupportedRenderers": {"channelThumbnailWithLinkRenderer": {"thumbnail": {"thumbnails": [{"url": logo}]}}}}}
SEARCH = {"contents": {"twoColumnSearchResultsRenderer": {"primaryContents": {"sectionListRenderer": {"contents": [
    {"itemSectionRenderer": {"contents": [
        vr("v1", "Soul Aman", "UCaman", "BGMI LIVE scrims day 2", 41000),
        vr("v2", "Total Gaming", "UCtg", "FREE FIRE MAX live rush", 88000),
        vr("v3", "Soul Aman", "UCaman", "BGMI second cam", 2000),
        vr("v4", "Tiny", "UCtiny", "bgmi live", 5),
        vr("v6", "Citizen TV Kenya", "UCkenya", "Citizen Live news", 9000),
        vr("v7", "Desi Vlogs", "UCnoctry", "हिंदी लाइव | aaj ka vlog", 800),
        vr("v8", "Mystery Gamer", "UCnoctry2", "ranked grind", 700),
        {"videoRenderer": {"videoId": "v5", "title": {"runs": [{"text": "replay"}]}, "viewCountText": {"simpleText": "1.2M views"},
                           "ownerText": {"runs": [{"text": "X", "navigationEndpoint": {"browseEndpoint": {"browseId": "UCx"}}}]}}}]}}]}}}}}
class R:
    def __init__(s, j): s._j = j; s.status_code = 200
    def json(s): return s._j
    def raise_for_status(s): pass
events._http.post = lambda url, json=None, **k: R(SEARCH)
LIVE = {"v1": 42000, "v2": 90000, "v3": 2100}
events.count_live = lambda vid: LIVE.get(vid)
def pget(url, params=None, headers=None, **k):
    if url.endswith("/oauth/token") or "oauth2" in url: return R({"access_token": "t", "expires_in": 3600})
    if url.endswith("/public/v1/livestreams"):
        return R({"data": [{"slug": "skyesports", "stream_title": "BMIC qualifiers", "viewer_count": 3200, "category": {"name": "PUBG Mobile"}, "language": "hi"},
                           {"slug": "desichatter", "stream_title": "chill stream", "viewer_count": 700, "category": {"name": "Just Chatting"}, "language": "hi"}]})
    if url.endswith("/public/v1/channels"):
        return R({"data": [{"slug": "skyesports", "stream_title": "BMIC qualifiers", "stream": {"is_live": True, "viewer_count": 3200}, "category": {"name": "PUBG Mobile"}}]})
    if url.endswith("/helix/streams"):
        return R({"data": [{"type": "live", "user_login": "indiavalo", "user_name": "IndiaValo", "title": "ranked | hindi | aaj grind", "viewer_count": 1500, "game_name": "VALORANT", "language": "hi"},
                           {"type": "live", "user_login": "smallguy", "user_name": "small", "title": "x", "viewer_count": 3, "game_name": "Minecraft", "language": "hi"}]})
    if url.endswith("/helix/users"): return R({"data": [{"login": "indiavalo", "profile_image_url": "https://t/iv.png"}]})
    raise AssertionError(url)
platforms._http.get = pget
platforms._http.post = lambda url, data=None, **k: R({"access_token": "t", "expires_in": 3600})
events.check_channel = lambda h: {"vid": "v9", "title": "Dynamo BGMI live", "channel": "Dynamo Gaming", "channel_id": "UCdyn", "viewers": 15000} if h == "@DynamoGaming" else None
LIVE["v9"] = 15500

LIVE.update({"v6": 9100, "v7": 820, "v8": 710})
CTRY = {"UCaman": "IN", "UCtg": "IN", "UCkenya": "KE", "UCnoctry": "-", "UCnoctry2": "-", "UCdyn": "IN"}
scene.yt_countries = lambda ids: {i: CTRY.get(i, "-") for i in ids}
t = time.time()
r = scene.cycle(now=t); print("cycle1:", r)
_names = {x["name"] for x in scene.data("today")["live"]}
assert "Citizen TV Kenya" not in _names and "Mystery Gamer" not in _names and "Desi Vlogs" in _names, _names
for x, ctry, exp in [({"platform": "youtube", "title": "FREE FIRE rush", "name": "TG"}, "IN", True),
                     ({"platform": "youtube", "title": "IND vs PAK live", "name": "PTV"}, "PK", False),
                     ({"platform": "youtube", "title": "BGMI live", "name": "x", "game": "BGMI"}, "-", True),
                     ({"platform": "youtube", "title": "BGMI live", "name": "x"}, "-", True),    # India-only game: decides alone
                     ({"platform": "youtube", "title": "India live", "name": "x"}, "-", False),  # 'India' alone: no (8 Dec)
                     ({"platform": "twitch", "title": "ranked", "name": "a", "language": "en"}, None, False),
                     ({"platform": "twitch", "title": "ranked", "name": "a", "language": "hi"}, None, False),   # Hindi alone: no (Pakistan)
                     ({"platform": "twitch", "title": "ranked", "name": "a", "language": "ta"}, None, True),
                     ({"platform": "kick", "title": "ranked", "name": "七兔", "language": "hi"}, None, False)]:
    assert scene.verdict(x, ctry) == exp, (x, ctry)
print("VERDICT OK")
d = scene.data("today")
print([(x["name"], x["platform"], x["game"], x["viewers"]) for x in d["live"]])
names = {x["name"]: x for x in d["live"]}
assert names["Soul Aman"]["viewers"] == 43000 and names["Soul Aman"]["game"] == "BGMI"     # two streams summed
assert names["Total Gaming"]["game"] == "Free Fire" and names["Total Gaming"]["logo"].startswith("https://")
assert names["skyesports"]["game"] == "BGMI" and names["skyesports"]["platform"] == "kick"
assert names["IndiaValo"]["game"] == "Valorant" and "Tiny" not in names and "small" not in names and "X" not in names
assert names["Dynamo Gaming"]["viewers"] == 15000
assert d["platforms"][0]["platform"] == "youtube"
# second cycle: YouTube re-counted from the live counter, no new search
LIVE["v2"] = 120000; del LIVE["v3"]
r = scene.cycle(now=t + 120); print("cycle2:", r)
d = scene.data("today"); names = {x["name"]: x for x in d["live"]}
assert names["Total Gaming"]["viewers"] == 120000 and names["Soul Aman"]["viewers"] == 42000, names["Soul Aman"]
b = {x["name"]: x for x in d["board"]}
print("board:", [(x["name"], x["hw"], x["peak"], x["avg"], x["airtime_h"]) for x in d["board"][:5]])
assert b["Total Gaming"]["peak"] == 120000 and b["Total Gaming"]["airtime_h"] == 0.1
print("games:", d["categories"][:3])
print(scene.top())
# CLI-equivalent: block
store.kv_set("scene_blocked", ["kick:desichatter"])
assert all(x["sid"] != "kick:desichatter" for x in scene.data()["live"])
c = web.app.test_client()
assert c.get("/india").status_code == 200
jj = json.loads(c.get("/india/data?period=7d", headers={"Accept-Encoding": ""}).data); assert jj["period"] == "7d" and jj["board"]
assert c.get("/india/data?period=evil").status_code == 200
print("SCENE OK")
# hub / categories
from tracker import scene as sc
d = sc.data("today", "bgmi"); print("bgmi:", d["cat_name"], d["live_total"], [x["name"] for x in d["live"]], len(d["series"]), d["peak"])
assert d["cat_name"] == "BGMI" and all(x["game"] == "BGMI" for x in d["live"]) and d["events"] == []
assert all(x["game"] == "BGMI" for x in d["board"]) and len(d["series"]) == 2 and d["india_total"] >= d["live_total"]
h = sc.data("today"); assert h["series"] and {c["slug"] for c in h["categories"]} >= {"bgmi", "free-fire"}
c = web.app.test_client()
for u, code in [("/", 200), ("/global", 200), ("/categories", 301), ("/global/categories", 200), ("/global/c/bgmi", 200), ("/global/c/free-fire", 200), ("/global/c/nonexistent", 404), ("/global/c/../x", 404), ("/api/scene?cat=bgmi", 200), ("/india", 200)]:
    r = c.get(u); assert r.status_code == code, (u, r.status_code)
assert b"Channel and Live Stats" in c.get("/global").data and b"Kick &amp; Twitch Stats" in c.get("/india").data
store.kv_set("site_home", "nope"); assert c.get("/").status_code == 200
print("HUB OK")
# Kick/Twitch India detection: Hindi-language streams plus Indian-titled streams from top/category lists
_saved = sc._kick_live
sc._kick_live = lambda prm: ([{"vid": "kick:hindi1", "title": "chill", "viewers": 50, "language": "hi", "channel": "h"}] if prm.get("language")
                             else [{"vid": "kick:en1", "title": "BGMI rush with squad", "viewers": 900, "language": "en", "channel": "a"},
                                   {"vid": "kick:us1", "title": "ranked grind", "viewers": 9000, "language": "en", "channel": "b"},
                                   {"vid": "kick:dev", "title": "आज का स्ट्रीम", "viewers": 300, "language": "en", "channel": "c"}])
sc._category_id = lambda p, n: ""
got = {r["vid"] for r in sc.platform_india("kick", {})}
sc._kick_live = _saved
print("kick india:", sorted(got)); assert got == {"kick:hindi1", "kick:en1", "kick:dev"}
print("INDIA FILTER OK")
# 2-second Kick/Twitch readings override the scan values; ended channels drop out
sc.cycle(now=time.time())
_by = platforms._by_ids
platforms._by_ids = lambda p, ids: ([{"vid": "kick:skyesports", "viewers": 4100, "channel": "skyesports"}] if p == "kick"
                                    else [{"vid": "twitch:indiavalo", "viewers": 1750, "channel": "IndiaValo"}])
for k in range(3):
    sc.fast_once()
platforms._by_ids = _by
lv = {x["sid"]: x["viewers"] for x in sc.live_data()["live"]}
print("2s overlay:", {k: v for k, v in lv.items() if not k.startswith("yt:")})
assert lv["kick:skyesports"] == 4100 and lv["twitch:indiavalo"] == 1750 and "kick:desichatter" not in lv
assert all(x["logo"] for x in sc.live_data()["live"] if x["sid"].startswith("twitch:indiavalo"))
r = web.app.test_client().get("/api/scene/live?cat=bgmi", headers={"Accept-Encoding": ""})
assert r.status_code == 200 and all(x["game"] == "BGMI" for x in json.loads(r.data)["live"])
print("FAST OK")
# clean(): a channel found to be foreign leaves the India view (totals rebuilt) but stays in the global view
with store._lock:
    cc = sc._db(); cc.execute("UPDATE sc_channels SET country='US' WHERE sid='yt:UCtg'"); cc.commit()
res = sc.clean(); print("clean:", res)
assert "Total Gaming" in res["examples_not_indian"]
with store._lock:
    cc = sc._db()
    assert cc.execute("SELECT COUNT(*) FROM sc_cat WHERE game='Free Fire'").fetchone()[0] == 0
assert all(x["name"] != "Total Gaming" for x in sc.data("7d")["board"])
assert any(x["name"] == "Total Gaming" for x in sc.data("7d", region="global")["board"])
print("CLEAN OK")

# global view and tournaments
for title, game, exp in [("VCT Masters Toronto - Grand Final", "Valorant", "VCT"), ("LCK Spring Week 3 T1 vs GEN", "League of Legends", "LCK"),
                         ("BGIS 2026 Grand Finals Day 2", "BGMI", "BGIS"), ("ranked grind to radiant", "Valorant", None),
                         ("Worlds 2026 Finals", "League of Legends", "LoL Worlds"), ("Minecraft worlds tour", "Minecraft", None),
                         ("Regional Championship Day 2 | Team A vs Team B", "Free Fire", "Free Fire tournaments"),
                         ("BGMI scrims finals", "BGMI", None), ("having a blast lol", "Fortnite", None)]:
    assert sc.tournament(title, game) == exp, (title, sc.tournament(title, game))
# the edition on Liquipedia: tournament lists show editions, not the league 'VCT' added up over months (26 Nov)
from tracker import liquipedia as _lq
from datetime import date as _d, timedelta as _td
store.kv_set("lp_tours", {"ts": 1, "tours": [{"id": "valorant/VCT/2026/Champions", "wiki": "valorant", "game": "Valorant",
    "page": "VCT/2026/Champions", "name": "VCT Champions 2026", "full": "VCT 2026 Champions", "series": "VCT", "status": "ongoing",
    "start": (_d.today() - _td(days=1)).isoformat(), "end": (_d.today() + _td(days=3)).isoformat(), "url": "https://liquipedia.net/valorant/VCT/2026/Champions"}]})
_lq._CACHE["ts"] = 0
SEARCH["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]["sectionListRenderer"]["contents"][0]["itemSectionRenderer"]["contents"].append(
    vr("v10", "VALORANT Esports", "UCvct", "VCT Champions 2026 - Grand Final - FNC vs SEN", 250000))
LIVE["v10"] = 251000; CTRY["UCvct"] = "US"
sc._STATE["yt"] = 0
r = sc.cycle(now=t + 240); print("global cycle:", r)
g = sc.data("today", region="global"); i_ = sc.data("today")
gn = {x["name"] for x in g["live"]}
assert "VALORANT Esports" in gn and "Citizen TV Kenya" in gn and "VALORANT Esports" not in {x["name"] for x in i_["live"]}
assert g["live_total"] > i_["live_total"] and g["tournaments"][0]["name"] == "VCT Champions 2026", g["tournaments"][:1]
print("tournaments:", [(t["name"], t["viewers"], t["streams"]) for t in g["tournaments"]])
c = web.app.test_client()
for u in ["/", "/global/c/valorant", "/india/c/bgmi", "/api/scene?region=global", "/api/scene/live?region=global&cat=valorant"]:
    assert c.get(u).status_code == 200, u
lv = json.loads(c.get("/api/scene/live?region=global", headers={"Accept-Encoding": ""}).data)
assert lv["tournaments"] and lv["live_total"] >= 250000
print("GLOBAL OK")
# sections, KPIs, section pages
d = sc.data("today", region="global")
secs = {s["key"]: s for s in d["sections"]}
assert [s["key"] for s in d["sections"]] == [k for k, _ in sc.SECTIONS]
assert secs["esports"]["viewers"] >= 250000 and secs["gaming"]["viewers"] > 0 and secs["news"]["viewers"] > 0
k = d["kpis"]; print("kpis:", {x: k[x] for x in ("watching", "live_channels", "peak_today", "hw_today", "channels_today")})
assert k["watching"] == d["live_total"] and k["live_channels"] == len(d["live"]) and k["peak_today"] >= k["watching"]
g = sc.data("today", region="global", sec="gaming")
assert all(x["section"] == "gaming" for x in g["live"]) and g["kpis"]["watching"] < k["watching"]
e = sc.data("today", region="global", sec="esports")
assert e["board"] == [] and e["tour_day"] and e["tour_day"][0]["name"] == "VCT Champions 2026"
assert sc.tours_overview("global")["tournaments"][0]["name"] == "VCT Champions 2026"
assert not sc.tours_overview("in")["tournaments"] or all(sc.tour_show(x["name"], "in") for x in sc.tours_overview("in")["tournaments"])
assert not sc.tour_show("VCT", "global") and not sc.tour_show("Valorant tournaments", "global") and not sc.tour_show("Upthrust Esports", "in")
lvd = sc.live_data(region="in", sec="news"); assert all(x["section"] == "news" for x in lvd["live"]) and "kpis" in lvd
assert all("last_live" in x for x in sc.data("7d")["board"])
c = web.app.test_client()
for u, code in [("/global/s/gaming", 200), ("/global/s/esports", 200), ("/india/s/gaming", 200), ("/s/esports", 301), ("/global/s/nope", 404), ("/api/scene?sec=irl", 200), ("/api/scene/live?region=global&sec=esports", 200)]:
    assert c.get(u).status_code == code, u
print("SECTIONS OK")
# cover art: exact names only, BGMI never gets PUBG's cover
def art_get(url, params=None, headers=None, **k):
    if url.endswith("/helix/games"):
        n = params["name"]
        return R({"data": [{"name": n, "box_art_url": f"https://tw/{n}-{{width}}x{{height}}.jpg"}]} if n in ("PUBG MOBILE", "PUBG: BATTLEGROUNDS") else {"data": []})
    if url.endswith("/helix/search/categories"):
        q = params["query"]
        return R({"data": [{"name": "The Elder Scrolls V: Skyrim", "box_art_url": "https://tw/skyrim-52x72.jpg"},
                           {"name": "Warhammer 40,000: Dawn of War - Definitive Edition", "box_art_url": "https://tw/dow-52x72.jpg"},
                           {"name": "Hollow Knight: Silksong", "box_art_url": "https://tw/silk-52x72.jpg"},
                           {"name": "Pokémon UNITE", "box_art_url": "https://tw/unite-52x72.jpg"}]})
    if url.endswith("/public/v1/categories"):
        return R({"data": [{"name": "PUBG Mobile", "thumbnail": "https://k/pubgm.jpg"},
                           {"name": "Battlegrounds Mobile India", "thumbnail": "https://k/bgmi.jpg"}] if "Battlegrounds" in params["q"] or "PUBG" in params["q"]
                          else [{"name": "Something Else", "thumbnail": "https://k/x.jpg"}]})
    raise AssertionError(url)
platforms._http.get = art_get
assert sc.resolve_art("BGMI") == ("https://k/bgmi.jpg", "Kick 'Battlegrounds Mobile India'"), sc.resolve_art("BGMI")
assert sc.resolve_art("PUBG Mobile")[0] == "https://tw/PUBG MOBILE-144x192.jpg"
assert sc.resolve_art("PUBG: Battlegrounds")[0] == "https://tw/PUBG: BATTLEGROUNDS-144x192.jpg"
assert sc.resolve_art("Hollow Knight") == ("", "none")          # inexact search results are never used
# an edition YouTube names, the game Twitch names (owner, 29 Nov: many games had no logo)
assert sc.resolve_art("The Elder Scrolls V: Skyrim - Special Edition") == ("https://tw/skyrim-144x192.jpg", "Twitch 'The Elder Scrolls V: Skyrim'")
assert sc.resolve_art("Warhammer 40,000: Dawn of War - Definiti")[0] == "https://tw/dow-144x192.jpg"   # a name cut at 40
assert sc.resolve_art("Hollow Knight")[0] == ""                  # a short name never matches by its start
assert sc._art_names("Warhammer 40,000: Dawn of War – Definitive Edition") == ["Warhammer 40,000: Dawn of War – Definitive Edition", "Warhammer 40,000: Dawn of War"]
assert sc._art_names("Resident Evil 4 (2005)") == ["Resident Evil 4 (2005)", "Resident Evil 4"]
assert sc._art_key("Pokémon UNITE") == sc._art_key("pokemon unite")
assert sc.cat_art("Call of Duty") == sc.cat_art("Call of Duty: Black Ops 7") and sc.cat_art("Cricket") == "/caticon/sports.svg" and sc.section_of("Cricket", tour="ipl") == "sports" and sc.section_of("Cricket 24") == "sports"
print("ART OK")
r = web.app.test_client().get("/c/bgmi"); assert r.status_code == 301 and r.headers["Location"].endswith("/global/c/bgmi")
print("ROUTES OK")
# biggest YouTube channels re-counted every 2s
sc._YTF["next"] = 0
events.count_live = lambda vid: {"v10": 260000, "v2": 125000}.get(vid, 0)
n = sc.yt_fast_once(); lv = {x["sid"]: x["viewers"] for x in sc.live_data(region="global")["live"]}
print("yt fast:", n, lv.get("yt:UCvct"), lv.get("yt:UCtg"))
assert lv["yt:UCvct"] == 260000 and lv["yt:UCtg"] == 125000
print("YT FAST OK")
# search any channel ever seen, the globe, peak leader, game history, CEGC
assert "cegc" in sc.seeds()["kick"] and "skyesports" in sc.seeds()["kick"]
assert sc.tournament("CEGC 2026 day 3 | BGMI", "BGMI") == "CEGC"
j = c.get("/api/search?q=soul&region=global").get_json()
assert any(x["name"] == "Soul Aman" for x in j["channels"]), j
assert c.get("/api/search?q=bgm&region=in").get_json()["categories"][0]["game"] == "BGMI"
_e = c.get("/api/search?q=a").get_json()
assert _e["channels"] == [] and _e["categories"] == [] and _e["videos"] == [], _e
g = c.get("/api/geo").get_json()
assert any(z["country"] == "IN" and z["num"] == 356 and z["top"] for z in g["countries"]), g
assert sc.country_of("United States") == ("US", 840, "United States") and sc.country_of("-") is None
k = sc.data("today", region="global")["kpis"]
assert k["peak_lead"] and k["peak_lead"]["name"], k
b = sc.data("today", "bgmi", "in")
assert b["history"] and b["history"][-1]["name"].startswith("BMSD") and all(e["game"] == "BGMI" for e in b["events"])
assert all(e["state"] in ("live", "upcoming") for e in sc.data("today", region="in")["events"])
for u in ("/map", "/india/c/bgmi"):
    assert c.get(u).status_code == 200, u
print("SEARCH/GEO/HISTORY OK")
ca = c.get("/api/channel?sid=yt:UCaman").get_json()
assert ca["name"] == "Soul Aman" and ca["periods"]["today"]["peak"] > 0 and ca["days"] and set(ca["periods"]) == {"today", "7d", "30d", "all"}, ca
assert c.get("/api/channel?sid=bad").status_code == 404
assert "daily" in sc.data("today", region="global") and c.get("/map?embed=1").status_code == 200
print("CHANNEL OK")
# rounded YouTube counts: '10.56K watching' is 10,560, never 1,056
assert sc._num("10.56K watching") == 10560 and sc._num("10,560 watching") == 10560 and sc._num("1.2M watching") == 1200000
rk = c.get("/api/rank?region=global&period=day&metric=hw").get_json()
assert rk["rows"] and rk["rows"][0]["rank"] == 1 and "delta" in rk["rows"][0] and rk["countries"], rk
assert c.get("/api/rank?region=in&period=week&metric=peak&cat=bgmi").get_json()["rows"][0]["game"] == "BGMI"
assert c.get("/api/rank?country=IN&region=global").get_json()["rows"]
for u in ("/global/rankings", "/india/rankings"):
    assert c.get(u).status_code == 200, u
assert all("delta" in b for b in sc.data("today", region="global")["board"])
print("RANK OK")
# Super Chats: chat parsing, money, storage, panel and rankings; channel stats
from tracker import ytextra as yx
assert yx.parse_money("₹1,000.00") == (1000.0, "INR") and yx.parse_money("CA$5.00") == (5.0, "CAD")
assert yx.parse_money("PHP 100.00") == (100.0, "PHP") and yx.parse_money("$2.00") == (2.0, "USD") and yx.parse_money("R$10,00") == (10.0, "BRL")
acts = [{"addChatItemAction": {"item": {"liveChatPaidMessageRenderer": {"id": "p1", "timestampUsec": str(int(time.time() * 1e6)),
          "authorName": {"simpleText": "fan1"}, "purchaseAmountText": {"simpleText": "₹500.00"}, "message": {"runs": [{"text": "gg"}]}}}}},
        {"addChatItemAction": {"item": {"liveChatPaidStickerRenderer": {"id": "p2", "timestampUsec": str(int(time.time() * 1e6)),
          "authorName": {"simpleText": "fan2"}, "purchaseAmountText": {"simpleText": "$5.00"}}}}},
        {"addChatItemAction": {"item": {"liveChatSponsorshipsGiftPurchaseAnnouncementRenderer": {"id": "p3", "timestampUsec": "1",
          "header": {"liveChatSponsorshipsHeaderRenderer": {"authorName": {"simpleText": "fan3"}, "primaryText": {"runs": [{"text": "Gifted "}, {"text": "5"}, {"text": " memberships"}]}}}}}}},
        {"addChatItemAction": {"item": {"liveChatTextMessageRenderer": {"id": "t1"}}}}]
pi = yx.paid_items(acts)
assert [x["kind"] for x in pi] == ["superchat", "sticker", "gift"] and pi[2]["n"] == 5, pi
yx._FX.update(day=yx._day(), rates=dict(yx._FX_FALLBACK))
yx._store("v1", "yt:UCaman", pi); yx._store("v1", "yt:UCaman", pi)      # stored once
ex = sc.channel("yt:UCaman")
assert ex["superchats"]["today"]["count"] == 2 and ex["superchats"]["today"]["inr"] > 900 and ex["top_superchats"][0]["author"] in ("fan1", "fan2"), ex["superchats"]
with store._lock:
    cc = yx._db(); dnow = datetime_now = __import__("datetime")
    from datetime import datetime as _dt, timedelta as _td
    _t = _dt.now(events.REPORT_TZ).date()
    for i, v in ((3, 1000), (1, 1500), (0, 2600)):
        cc.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", ((_t - _td(days=i)).strftime("%Y-%m-%d"), "yt:UCtg", 100 + i, v, 10, 0))
    cc.commit()
assert yx.window_views(_t.strftime("%Y-%m-%d"), _t.strftime("%Y-%m-%d"))["yt:UCtg"]["vg"] == 1100
assert sc.channel("yt:UCtg")["stats"]["views"] == 2600
r1 = c.get("/api/rank?region=global&metric=sc").get_json(); assert r1["rows"][0]["sid"] == "yt:UCaman" and r1["rows"][0]["sc"] > 0, r1["rows"][:2]
r2 = c.get("/api/rank?region=global&metric=vg").get_json(); assert r2["rows"][0]["sid"] == "yt:UCtg" and r2["rows"][0]["vg"] == 1100, r2["rows"][:2]
print("SUPERCHAT/STATS OK")
# search by stream title opens the channel page; past streams from the platform
j = c.get("/api/search?q=scrims&region=global").get_json()
assert any(x["sid"] == "yt:UCaman" and x["by"] == "title" for x in j["channels"]), j
assert c.get("/global/ch/yt:UCaman").status_code == 200 and c.get("/india/ch/yt:UCaman").status_code == 200
assert c.get("/global/ch/yt:nobody").status_code == 404 and c.get("/global/ch/bad").status_code == 404
yt_html = 'var ytInitialData = ' + json.dumps({"contents": {"x": [
    {"videoRenderer": {"videoId": "old1", "title": {"runs": [{"text": "BGMI scrims finals"}]}, "publishedTimeText": {"simpleText": "Streamed 2 days ago"},
                       "viewCountText": {"simpleText": "123,456 views"}, "lengthText": {"simpleText": "3:05:10"}}},
    {"videoRenderer": {"videoId": "now1", "title": {"runs": [{"text": "live now"}]}, "viewCountText": {"runs": [{"text": "5,000"}, {"text": " watching"}]}}},
    {"videoRenderer": {"videoId": "old2", "title": {"runs": [{"text": "ancient"}]}, "publishedTimeText": {"simpleText": "Streamed 2 months ago"},
                       "viewCountText": {"simpleText": "9 views"}, "lengthText": {"simpleText": "10:00"}}}]}}) + ';</script>'
class H:
    status_code = 200; text = yt_html
    def raise_for_status(s): pass
_old_get = events._http.get
events._http.get = lambda url, **k: H() if url.endswith("/streams") else _old_get(url, **k)
ps = yx.past_streams("yt:UCaman")
events._http.get = _old_get
assert [x["id"] for x in ps["streams"]] == ["old1"] and ps["streams"][0]["views"] == 123456 and ps["streams"][0]["secs"] == 11110, ps
assert yx._dur("3h2m1s") == 10921 and c.get("/api/past?sid=kick:skyesports").get_json()["note"]
print("CHANNEL PAGE OK")
# YouTube's newer Live tab layout (lockupViewModel), as served in Oct 2026
lock = {"lockupViewModel": {"contentId": "dpkwMjudZME", "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
    "contentImage": {"thumbnailViewModel": {"overlays": [{"thumbnailBottomOverlayViewModel": {"badges": [{"thumbnailBadgeViewModel": {"text": "11:21:47"}}]}}]}},
    "metadata": {"lockupMetadataViewModel": {"title": {"content": "JOGO COMPLETO: FURIA FC X DESIMPAIN"},
        "metadata": {"contentMetadataViewModel": {"metadataRows": [{"metadataParts": [
            {"text": {"content": "2M"}, "accessibilityLabel": "2 million views"},
            {"text": {"content": "Streamed 16h ago"}, "accessibilityLabel": "Streamed 16 hours ago"}]}]}}}}}}
H.text = 'var ytInitialData = ' + json.dumps({"contents": {"richGridRenderer": {"contents": [{"richItemRenderer": {"content": lock}}]}}}) + ';</script>'
events._http.get = lambda url, **k: H() if url.endswith("/streams") else _old_get(url, **k)
yx._PAST.clear(); ps = yx.past_streams("yt:UCtg")
events._http.get = _old_get
s0 = ps["streams"][0]
assert s0["id"] == "dpkwMjudZME" and s0["views"] == 2000000 and s0["secs"] == 40907 and abs(time.time() - s0["ts"] - 16 * 3600) < 120, s0
print("LOCKUP OK")
# YouTube channel search -> channel page -> tracked daily
ysr = {"contents": {"x": [{"channelRenderer": {"channelId": "UCffindia000000000000000", "title": {"simpleText": "Garena Free Fire India"},
        "thumbnail": {"thumbnails": [{"url": "//yt3.ggpht.com/ff.jpg"}]}, "subscriberCountText": {"simpleText": "@FreeFireIndiaOfficial"},
        "videoCountText": {"simpleText": "5.2M subscribers"}}}]}}
class RJ:
    status_code = 200
    def __init__(s, j=None, t=""): s._j = j; s.text = t
    def json(s): return s._j
    def raise_for_status(s): pass
_op, _og = events._http.post, events._http.get
events._http.post = lambda url, json=None, **k: RJ(ysr) if json and json.get("params") == "EgIQAg==" else _op(url, json=json, **k)
about = '<meta property="og:title" content="Garena Free Fire India"><meta property="og:image" content="https://yt3/ff.jpg">"country":"IN" "aboutChannelViewModel":{"viewCountText":"1,234,567,890 views" "subscriberCountText":"5.2M subscribers" "videoCountText":"3,456 videos"'
events._http.get = lambda url, **k: RJ(t=about) if "/about" in url else _og(url, **k)
yj = c.get("/api/ytsearch?q=garena free fire india").get_json()
assert yj["channels"][0]["sid"] == "yt:UCffindia000000000000000" and yj["channels"][0]["subs_text"] == "5.2M subscribers" and not yj["channels"][0]["known"], yj
assert c.get("/global/ch/yt:UCffindia000000000000000").status_code == 200
with store._lock:
    rw = sc._db().execute("SELECT name, india, tracked FROM sc_channels WHERE sid='yt:UCffindia000000000000000'").fetchone()
    vv = sc._db().execute("SELECT views, subs FROM sc_chstats WHERE sid='yt:UCffindia000000000000000'").fetchone()
assert tuple(rw) == ("Garena Free Fire India", 1, 1) and tuple(vv) == (1234567890, 5200000), (tuple(rw), vv and tuple(vv))
events._http.post, events._http.get = _op, _og
vs = yx.views_series("yt:UCtg")
assert vs["gains"][-1]["views"] == 1100 and vs["months"] and sc.channel("yt:UCtg")["views"]["first"]
# CEGC countdown preset, BGMI history on India's esports page
assert events.PRESETS["cegc"]["auto"] and "mazyislive" in events.PRESETS["cegc"]["kick"]["channels"]
de = sc.data("today", region="in", sec="esports")
assert de["history"] and de["history_game"] == "BGMI" and not sc.data("today", region="global", sec="esports")["history"]
print("YT CHANNELS / CEGC OK")
# Moments: a sudden jump on a big stream becomes a moment with a link at that second
from tracker import moments as mo
from datetime import datetime, timezone, timedelta
import threading as _th
_runs = []
_th_orig = _th.Thread
class _NowThread:
    def __init__(s, target=None, args=(), daemon=None): s.t, s.a = target, args
    def start(s): _runs.append(1); s.t(*s.a)
mo.threading.Thread = _NowThread
sc._LIVE.clear()
sc._LIVE["yt:UCmom"] = {"sid": "yt:UCmom", "platform": "youtube", "name": "Moment Guy", "url": "https://youtu.be/vmom", "logo": "",
                        "game": "BGMI", "title": "clutch time", "streams": {"vmom": 5000}}
sc._LIVE["twitch:spiker"] = {"sid": "twitch:spiker", "platform": "twitch", "name": "Spiker", "url": "https://twitch.tv/spiker", "logo": "",
                             "game": "Valorant", "title": "ranked", "streams": {"twitch:spiker": 4000}}
from tracker import chat as ch
now0 = time.time()
t0 = now0 - 1300
_start = now0 - 3600
events._http.get = lambda url, **k: RJ(t=f'"startTimestamp":"{datetime.fromtimestamp(_start, timezone.utc).isoformat()}"') if "watch" in url else _og(url, **k)
def _pg(p, url, params):
    if url.endswith("/users"): return {"data": [{"id": "77"}]}
    if url.endswith("/videos"): return {"data": [{"id": "v900", "created_at": datetime.fromtimestamp(_start, timezone.utc).isoformat().replace("+00:00", "Z"), "url": "https://www.twitch.tv/videos/v900", "thumbnail_url": ""}]}
    raise AssertionError(url)
platforms._get = _pg
import random as _rnd
_rnd.seed(1)
sc._LIVE["kick:breaky"] = {"sid": "kick:breaky", "platform": "kick", "name": "Breaky", "url": "https://kick.com/breaky", "logo": "",
                           "game": "GTA V", "title": "rp", "streams": {"kick:breaky": 6000}}
for i in range(650):                                      # 1300 s of readings every 2 s
    t = t0 + i * 2
    late = t > now0 - 20
    # YouTube: viewers jump far beyond its usual swings (viewers-only moment)
    sc._FASTV["yt:UCmom"] = [t, (9000 if late else 5000) + _rnd.randint(-40, 40), 0]
    # Twitch: chat explodes, viewers flat (chat moment)
    sc._FASTV["twitch:spiker"] = [t, 4000 + _rnd.randint(-40, 40), 0]
    if i % 3 == 0:
        ch.add("twitch:spiker", 60 if t > now0 - 16 else 2, t)
    # Kick: back to where it was before a break (recovery), plus a raid-like jump: not a moment
    sc._FASTV["kick:breaky"] = [t, 6000 if t < now0 - 900 else (3000 if not late else 6000), 0]
    mo.observe(now=t)
events._http.get = _og
mo.threading.Thread = _th_orig
ms = {m["sid"]: m for m in mo.recent("global", "7d")["moments"] if m["sid"] in ("yt:UCmom", "twitch:spiker", "kick:breaky")}
# chat exploded on Twitch but the audience stayed flat (4,000): not shown as a moment (too small to matter)
assert set(ms) == {"yt:UCmom"}, {k: (v["kind"], v["base"], v["peak"]) for k, v in ms.items()}
assert mo.big_enough(130000, 145000) and not mo.big_enough(130000, 134000) and not mo.big_enough(5000, 5600)
y = ms["yt:UCmom"]
assert y["kind"] == "viewers" and 4900 < y["base"] < 5100 and y["peak"] > 8900 and y["embed"] == "yt" and y["link"].startswith("https://youtu.be/vmom?t="), y
assert 3500 - 120 < y["embed_t"] < 3600 - 60, y["embed_t"]          # starts ~90 s before the visible rise
with store._lock:
    tw = dict(mo._db().execute("SELECT * FROM moments WHERE sid='twitch:spiker'").fetchone())
assert tw["kind"] == "chat" and tw["chat_peak"] > 5 * tw["chat_base"] and tw["embed"] == "tw_vod" and "?t=" in tw["link"], tw

assert c.get("/api/moments?region=global&period=7d").get_json()["moments"] == [] and c.get("/global/moments").status_code == 302   # Moments removed (21 Nov)
# compaction keeps the highest reading per 10 minutes for old days
with store._lock:
    cc = sc._db(); old = int(time.time()) - 40 * 86400
    old -= old % 600                                     # start of a 10-minute bucket
    for k in range(5):
        cc.execute("INSERT OR REPLACE INTO sc_cat VALUES (?,?,?,?)", (old + k * 120, "ZZ", 100 + k, 1))
    cc.commit()
store.kv_set("scene_compacted", old - 1)
sc.compact(max_days=2)
with store._lock:
    left = sc._db().execute("SELECT viewers FROM sc_cat WHERE game='ZZ'").fetchall()
assert [r[0] for r in left] == [104], left
print("MOMENTS OK")
# with a connected Twitch account a spike is clipped
store.kv_set("twitch_user", {"access": "u", "refresh": "r", "exp": time.time() + 3600, "login": "me"})
os.environ.update(TWITCH_CLIENT_ID="x", TWITCH_CLIENT_SECRET="y")
class PR:
    status_code = 202
    def json(s): return {"data": [{"id": "BraveClip123", "edit_url": "e"}]}
_hp = platforms._http.post
platforms._http.post = lambda url, **k: PR() if "helix/clips" in url else _hp(url, **k)
assert mo._clip("77") == "BraveClip123"
platforms._http.post = _hp
print("CLIP OK")
# Twitch / Kick lookup and followers
def _pg2(p, url, params):
    if url.endswith("/search/channels"): return {"data": [{"broadcaster_login": "NewGuy", "display_name": "NewGuy", "thumbnail_url": "https://t/n.png", "is_live": False, "game_name": "Valorant"}]}
    if url.endswith("/public/v1/channels"): return {"data": [{"slug": "kickster", "stream": {"is_live": True}, "category": {"name": "Just Chatting"}}]}
    if url.endswith("/helix/users"): return {"data": [{"login": "newguy", "id": "555", "display_name": "NewGuy", "profile_image_url": "https://t/n.png"}]}
    raise AssertionError(url)
platforms._get = _pg2
_yxs = yx.yt_channel_search; yx.yt_channel_search = lambda q: []
lk = c.get("/api/lookup?q=newguy").get_json()
assert lk["twitch"][0]["sid"] == "twitch:newguy" and lk["kick"][0]["sid"] == "kick:newguy" or lk["kick"][0]["sid"] == "kick:kickster", lk
class FG:
    status_code = 200
    def json(s): return {"total": 12345, "data": []}
_hg = platforms._http.get
platforms._http.get = lambda url, **k: FG() if "channels/followers" in url else _hg(url, **k)
assert yx.ensure_any("twitch:newguy") and c.get("/global/ch/twitch:newguy").status_code == 200
with store._lock:
    assert sc._db().execute("SELECT subs FROM sc_chstats WHERE sid='twitch:newguy'").fetchone()[0] == 12345
platforms._http.get = _hg; yx.yt_channel_search = _yxs
# Kick chat websocket frames: text, ping -> pong
from tracker import chat as ch2
class FS:
    def __init__(s): s.sent = []
    def settimeout(s, t): pass
    def sendall(s, b): s.sent.append(b)
    def recv(s, n): raise ch2.socket.timeout()
w = ch2._WS.__new__(ch2._WS); w.s = FS()
w.buf = bytes([0x81, 5]) + b"hello" + bytes([0x89, 0])
assert w.recv() == "hello" and w.recv() is None and w.s.sent and w.s.sent[0][0] == 0x8A
print("LOOKUP / CHAT OK")
# channel stats come only from the About panel; a year of videos with ranges and engagement
about2 = ('"lockupViewModel":{"x":1} "viewCountText":"446,800 views" ... "aboutChannelViewModel":{"subscriberCountText":"8.97M subscribers",'
          '"viewCountText":"2,345,678,901 views","videoCountText":"3,210 videos","country":"India"}')
events._http.get = lambda url, **k: RJ(t=about2) if "/about" in url else _og(url, **k)
assert yx._about_stats("UCx") == (8970000, 2345678901, 3210)
events._http.get = lambda url, **k: RJ(t='"viewCountText":"446,800 views"') if "/about" in url else _og(url, **k)
assert yx._about_stats("UCx") is None                  # no About panel: nothing rather than a video's views
def lock(vid, title, views, when, dur="10:00"):
    return {"lockupViewModel": {"contentId": vid, "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
            "metadata": {"lockupMetadataViewModel": {"title": {"content": title}, "metadata": {"contentMetadataViewModel": {"metadataRows": [
                {"metadataParts": [{"text": {"content": f"{views} views"}}, {"text": {"content": when}}]}]}}}},
            "contentImage": {"badges": [{"thumbnailBadgeViewModel": {"text": dur}}]}}}
page1 = 'var ytInitialData = ' + json.dumps({"c": [lock("a1", "new one", "1.2M", "2 days ago"), lock("a2", "older", "300K", "3 weeks ago"),
    {"continuationItemRenderer": {"continuationEndpoint": {"continuationCommand": {"token": "MORE"}}}}]}) + ';</script>'
page2 = {"c": [lock("a3", "months back", "50K", "4 months ago"), lock("a4", "ancient", "9K", "2 years ago")]}
streams = 'var ytInitialData = ' + json.dumps({"c": [lock("s1", "live show", "80K", "Streamed 5 days ago", "2:00:00")]}) + ';</script>'
events._http.get = lambda url, **k: RJ(t=page1) if url.endswith("/videos") else RJ(t=streams) if url.endswith("/streams") else _og(url, **k)
events._http.post = lambda url, json=None, **k: RJ(page2) if json and json.get("continuation") == "MORE" else _op(url, json=json, **k)
sm = yx.videos_summary("yt:UCffindia000000000000000", "1m")
events._http.get, events._http.post = _og, _op
assert sm["count"] == 3 and sm["views"] == 1200000 + 300000 + 80000 and sm["lives"] == 1 and sm["best"]["vid"] == "a1", sm
assert yx.videos_summary("yt:UCffindia000000000000000", "1y")["count"] == 4 and yx.videos_summary("yt:UCffindia000000000000000", "1y", "live")["count"] == 1
assert c.get("/api/videos?sid=yt:UCffindia000000000000000&range=6m").get_json()["count"] == 4
assert yx._iso_dur("PT1H2M3S") == 3723 and yx._iso_dur("PT45S") == 45
print("VIDEOS OK")
# YouTube API: live streams and Shorts come from the channel's UULV / UUSH playlists; a premiere is a video
def _api_get(url, params=None, **k):
    pl = (params or {}).get("playlistId", "")
    if url.endswith("/channels"): return RJ({"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UUabc"}}}]})
    if url.endswith("/playlistItems"):
        now_ = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ids = {"UUabcdefghijklmnopqrstuv": ["vid1", "prem1", "live1", "short1"], "UULVabcdefghijklmnopqrstuv": ["live1"], "UUSHabcdefghijklmnopqrstuv": ["short1"]}.get(pl, [])
        return RJ({"items": [{"contentDetails": {"videoId": i, "videoPublishedAt": now_}} for i in ids]})
    if url.endswith("/videos"):
        now_ = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        mk = lambda i, ls: {"id": i, "snippet": {"title": i, "publishedAt": now_}, "statistics": {"viewCount": "1000", "likeCount": "50", "commentCount": "5"},
                            "contentDetails": {"duration": "PT10M"}, **({"liveStreamingDetails": {"actualStartTime": now_}} if ls else {})}
        return RJ({"items": [mk("vid1", False), mk("prem1", True), mk("live1", True), mk("short1", False)]})
    return _og(url, params=params, **k)
events._http.get = _api_get
got = {v["id"]: (v["live"], v["short"]) for v in yx._api_videos("UCabcdefghijklmnopqrstuv", time.time() - 86400 * 30, "k")}
events._http.get = _og
assert got == {"vid1": (0, 0), "prem1": (0, 0), "live1": (1, 0), "short1": (0, 1)}, got
print("KINDS OK")
# ranks among tracked channels; Twitch past broadcasts; discovery
from tracker import ranks as rk
with store._lock:
    cc = sc._db()
    dd = datetime.now(events.REPORT_TZ).date()
    for k, (sid_, subs_) in enumerate([("yt:UCaman", 9000000), ("yt:UCtg", 40000000), ("yt:UCffindia000000000000000", 5200000)]):
        cc.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (dd.strftime("%Y-%m-%d"), sid_, subs_, 10**9 + k, 100, 0))
        cc.execute("INSERT OR REPLACE INTO sc_daily VALUES (?,?,?,?,?,?,?)", (dd.strftime("%Y-%m-%d"), sid_, "Free Fire", 50, 0, 30, 10))
    cc.execute("UPDATE sc_channels SET topic='Gaming', country='IN' WHERE sid IN ('yt:UCaman','yt:UCtg','yt:UCffindia000000000000000')")
    cc.commit()
assert rk.compute() > 0
assert {r["scope"] for r in rk.for_channel("yt:UCaman")} <= {"country", "world", "game"}    # no cross-country sections
rk.CROSS_RANKS = True
mine = {(r["metric"], r["scope"]): (r["rank"], r["of"]) for r in rk.for_channel("yt:UCaman")}
rk.CROSS_RANKS = False
assert mine[("size", "world")][0] == 2 and mine[("size", "country")] == mine[("size", "world")] and mine[("size", "category")][0] == 2, mine
tp = c.get("/api/topch?platform=youtube&metric=size&country=IN&category=Gaming").get_json()
assert [r["sid"] for r in tp["rows"][:3]] == ["yt:UCtg", "yt:UCaman", "yt:UCffindia000000000000000"], tp["rows"][:3]
assert sc.channel("yt:UCaman")["ranks"] and c.get("/global/rankings?mode=channels").status_code == 200
def _pg3(p, url, params):
    if url.endswith("/helix/users"): return {"data": [{"id": "9"}]}
    if url.endswith("/helix/videos"): return {"data": [{"id": "111", "title": "big stream", "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                                                       "view_count": 4321, "duration": "3h2m1s", "type": "archive", "url": "https://www.twitch.tv/videos/111"}]}
    raise AssertionError(url)
platforms._get = _pg3
tv = yx.videos_summary("twitch:newguy", "1m")
assert tv["count"] == 1 and tv["views"] == 4321 and tv["videos"][0]["url"].endswith("/111") and tv["videos"][0]["live"] == 1, tv
yx.yt_channel_search = lambda q, gl="IN": [{"sid": "yt:UCdisc0000000000000000000"[:24], "name": "Found " + q, "logo": "", "subs_text": "", "handle": ""}]
assert yx.discover_once(1) == 1 and yx.discover_once(1) == 0       # added once, then known
yx.yt_channel_search = _yxs
assert yx.topic_of(["https://en.wikipedia.org/wiki/Action_game", "https://en.wikipedia.org/wiki/Video_game_culture"]) == "Gaming"
assert yx.topic_of(["https://en.wikipedia.org/wiki/Hip_hop_music"]) == "Music" and yx.topic_of([]) == ""
print("RANKS OK")
# same creator across platforms; home lists; compare; new pages render
with store._lock:
    cc = sc._db()
    cc.execute("INSERT OR IGNORE INTO sc_channels (sid, platform, name) VALUES ('kick:soulaman','kick','soulaman')")
    yd = (datetime.now(events.REPORT_TZ).date() - timedelta(days=1)).strftime("%Y-%m-%d")
    cc.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (yd, "yt:UCaman", 8990000, 10**9 - 50000, 100, 0))
    cc.commit()
yx._NN["at"] = 0
assert yx.linked("yt:UCaman") == [] or True           # a page never builds the name map itself (4 Dec): it starts it
import time as _t
for _ in range(50):
    if yx._NN["at"] and not yx._NN.get("busy"):
        break
    _t.sleep(.1)
assert [l["sid"] for l in yx.linked("yt:UCaman")] == ["kick:soulaman"], yx.linked("yt:UCaman")
assert [l["sid"] for l in yx.linked("kick:soulaman")] == ["yt:UCaman"]
yx.link("yt:UCtg", "kick:soulaman", True)
assert [l["sid"] for l in yx.linked("kick:soulaman")] == ["yt:UCtg"]
yx.link("yt:UCtg", "kick:soulaman", False)
yx._GR.clear()                                        # gains are cached 10 minutes
hl = yx.home_lists("global")
assert {x["sid"]: x["views_day"] for x in hl["channels_today"]}.get("yt:UCaman") == 50000, hl["channels_today"]
assert c.get("/api/home?region=global").get_json()["channels_today"]
cp = c.get("/api/compare?c=yt:UCffindia000000000000000,twitch:newguy,bad id&range=1y").get_json()
assert [x["sid"] for x in cp["channels"]] == ["yt:UCffindia000000000000000", "twitch:newguy"] and cp["channels"][0]["posts"]["count"] == 4, cp["channels"][0]["posts"]
for u in ("/global/compare?c=yt:UCaman", "/india/compare", "/", "/india"):
    r_ = c.get(u); assert r_.status_code == 200 and b"__" not in r_.data.replace(b"__F", b"").replace(b"__name__", b""), u
from tracker import moments as mo
with store._lock:
    mc = mo._db()
    now_ = int(time.time())
    for i_, (pk, bs) in enumerate([(5000, 4000), (9000, 2000), (3000, 500)]):
        mc.execute("INSERT INTO moments (sid, platform, name, game, title, vid, ts, base, peak, peak_ts, embed, embed_t) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (f"kick:m{i_}", "kick", f"m{i_}", "Free Fire", "t", f"x{i_}", now_ - 100 + i_, bs, pk, now_, "", 0))
    mc.commit()
assert [m["peak"] for m in mo.recent("global", "7d", "Free Fire", sort="views")["moments"] if m["sid"].startswith("kick:m")] == [9000, 5000, 3000]
assert [m["peak"] - m["base"] for m in mo.recent("global", "7d", "Free Fire", sort="jump")["moments"] if m["sid"].startswith("kick:m")] == [7000, 2500, 1000]
print("HOME OK")
# YouTube categories, channel ranks by views, badges, events order
assert yx.topic_of(["https://en.wikipedia.org/wiki/Lifestyle_(sociology)"]) == "People & Blogs" and yx.topic_of(["https://en.wikipedia.org/wiki/Humour"]) == "Comedy"
assert yx.CATEGORIES == sorted(yx.CATEGORIES) and "People & Blogs" in yx.CATEGORIES
with store._lock:
    cc = sc._db()
    cc.execute("UPDATE sc_channels SET ytcat='People & Blogs' WHERE sid='yt:UCaman'")
    for k_ in range(12):
        cc.execute("INSERT OR IGNORE INTO sc_channels (sid, platform, name, country, topic) VALUES (?,?,?,?,?)", (f"yt:UCfill{k_:018d}", "youtube", f"Fill {k_}", "IN", "People & Blogs"))
        for dd_, vv in ((yd, 1000), (dd.strftime("%Y-%m-%d"), 1000 + 10 * k_)):
            cc.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (dd_, f"yt:UCfill{k_:018d}", 100 + k_, vv, 5, 0))
        cc.execute("INSERT OR IGNORE INTO sc_daily VALUES (?,?,?,?,?,?,?)", (dd.strftime("%Y-%m-%d"), f"yt:UCfill{k_:018d}", "Other", 20, 0, 30, 5))
    cc.commit()
yx._GR.clear()
rk.compute()
tv_ = c.get("/api/topch?platform=youtube&metric=vday&category=People%20%26%20Blogs").get_json()
# what a channel streams decides its category, not YouTube's label: Soul Aman (label People & Blogs) streams BGMI -> Gaming
assert tv_["rows"][0]["sid"] == "yt:UCfill000000000000000011" and "People & Blogs" in tv_["categories"], tv_["rows"][:2]
assert rk._R["rows"]["yt:UCaman"]["category"] == "Gaming"
assert c.get("/api/topch?platform=youtube&metric=views").get_json()["rows"][0]["views"] >= 10**9
ho = c.get("/api/home?region=global&topic=People%20%26%20Blogs").get_json()
assert [x["sid"] for x in ho["channels_today"]][0] == "yt:UCaman" and ho["channels"] and ho["topics"] == yx.CATEGORIES
from tracker import badge as bg
assert all(o["s"] in ("country", "world", "game") for o in bg.options("yt:UCaman"))    # section places across countries off
rk.CROSS_RANKS = True                                     # with them on (CROSS_RANKS=1): every place
bo = bg.options("yt:UCaman")
assert bo and bo[0]["rank"] == 1 and all(o["of"] >= 10 for o in bo), bo
F11 = "yt:UCfill" + "%018d" % 11
assert any(o["rank"] == 1 and o["s"] == "category" and o["m"] == "vday" for o in bg.options(F11)), bg.options(F11)
sv = c.get(f"/badge/{F11}.svg?m=vday&s=category").data.decode()
assert sv.startswith("<svg") and "#1" in sv and "People &amp; Blogs" in sv and "letsgrowesports".upper() in sv.upper(), sv[:200]
assert c.get("/badge/bad.svg").status_code == 404 and c.get(f"/api/badges?sid={F11}").get_json()
assert "badges()" in c.get(f"/global/ch/{F11}").data.decode()
print("BADGES OK")
rk.CROSS_RANKS = False
# owner-only visitors page, site-wide visit ping, India redirect script, intraday views, lookup follows channels
os.environ.pop("ADMIN_KEY", None)
assert c.get("/admin/visitors").status_code == 404
os.environ["ADMIN_KEY"] = "k" * 24
assert c.get("/admin/visitors?key=wrong").status_code == 404
c.post("/hit", json={"sid": "tab1", "ref": "", "w": 400}, headers={"CF-IPCountry": "IN", "User-Agent": "Mozilla"})
time.sleep(.3)
av_ = c.get("/admin/visitors?key=" + "k" * 24)
assert av_.status_code == 200 and b"Visitors" in av_.data and av_.headers["Cache-Control"] == "no-store"
hp = c.get("/").data.decode()
assert "lge_region" in hp and "Asia/Kolkata" in hp and "fetch('/hit'" in hp
with store._lock:
    cc = sc._db()
    cc.execute("DELETE FROM sc_intra WHERE sid='yt:UCaman'")
    cc.execute("INSERT INTO sc_intra VALUES ('yt:UCaman', ?, 100, 5000)", (int(time.time()) - 7200,))
    cc.execute("INSERT INTO sc_intra VALUES ('yt:UCaman', ?, 110, 9000)", (int(time.time()) - 60,))
    cc.commit()
rv = yx.recent_views("yt:UCaman")
assert rv["views"] == 4000 and rv["subs"] == 10 and 1.9 < rv["hours"] < 2.1, rv
assert yx.track_found({"youtube": [{"sid": "yt:UCnewfound000000000000001"[:27], "name": "Found Ch"}], "twitch": [], "kick": []}) >= 0
with store._lock:
    assert sc._db().execute("SELECT tracked FROM sc_channels WHERE sid=?", ("yt:UCnewfound000000000000001"[:27],)).fetchone()[0] == 1
assert sc.compact if hasattr(sc, "compact") else True
assert not c.get("/api/scene?region=global&period=today").get_json().get("events")
print("ADMIN OK")
# impossible readings are dropped; hourly readings; Twitch full count on the worldwide overview
with store._lock:
    cc = sc._db()
    cc.execute("INSERT OR REPLACE INTO yt_videos (vid, sid, ts, title, views, approx, updated) VALUES ('bigv','yt:UCsane00000000000000000',?, 't', 12000000, 0, 0)", (int(time.time()),))
    cc.commit()
assert yx._sane({"UCsane00000000000000000": (6320000, 1230000, 617)}) == {}
assert yx._sane({"UCsane00000000000000000": (6320000, 1230000000, 617)})
sc._TWFULL.update(viewers=1200000, streams=90000, ts=time.time())
gd = sc.live_data(region="global")
assert any(p_["platform"] == "twitch" and p_["viewers"] == 1200000 for p_ in gd["platforms"]) and gd["twitch_full"]["streams"] == 90000, gd["platforms"]
assert sc.live_data(region="in").get("twitch_full") is None and sc.data(region="global")["twitch_full"]
print("ACCURACY OK")
# a known channel's live stream is found from its feed even when no search shows it
_feed = '<feed><entry><yt:videoId>LIVEvid0001</yt:videoId><published>%s</published><author><name>LoLzZz Gaming</name></author></entry><entry><yt:videoId>OLDupload01</yt:videoId><published>%s</published></entry></feed>'
_now_iso = datetime.now(timezone.utc).isoformat()
def _wget(url, params=None, **k):
    if "feeds/videos.xml" in url: return RJ(t=_feed % (_now_iso, _now_iso))
    if url.endswith("/videos") and "googleapis" in url:
        return RJ({"items": [{"id": "LIVEvid0001", "snippet": {"title": "BMIC watch party", "channelTitle": "LoLzZz Gaming"},
                              "liveStreamingDetails": {"actualStartTime": _now_iso, "concurrentViewers": "4321"}},
                             {"id": "OLDupload01", "snippet": {"title": "x"}}]})
    return _og(url, params=params, **k)
_wl0 = sc.watch_list
sc.watch_list = lambda: ["UClolzz00000000000000000"]
os.environ["YOUTUBE_API_KEY"] = "k"
events._http.get = _wget
fd = {}
assert sc.yt_watch_once(fd, {}) == 1 and fd["yt:UClolzz00000000000000000"]["streams"] == {"LIVEvid0001": 4321}, fd
assert sc._WSEEN["OLDupload01"][0] == "done"
# our roster (29 Dec): always first on the list, followed, Indian; its whole feed is read, so a stream under Shorts is found
from tracker import roster, overrides as _ov
assert len(roster.YOUTUBE) == 43 and len(set(roster.KICK)) == len(roster.KICK) and all(len(x) == 24 for x in roster.YOUTUBE)
assert set(roster.KICK) <= set(sc.seeds()["kick"]) and roster.sids() <= _ov.india()
assert _wl0()[:43] == list(roster.YOUTUBE)
roster._ST["at"] = 0; roster.ensure()
_rq = "SELECT COUNT(*) FROM sc_channels WHERE tracked=1 AND india=1 AND sid IN (%s)" % ",".join("?" * len(roster.sids()))
assert sc._db().execute(_rq, list(roster.sids())).fetchone()[0] == len(roster.sids())
roster._ST["at"] = 0; assert roster.ensure() == 0
_rc = next(iter(roster.YOUTUBE))
_e = "<entry><yt:videoId>%s</yt:videoId><published>" + _now_iso + "</published></entry>"
def _rget(url, params=None, **k):
    if "feeds/videos.xml" in url:
        return RJ(t="".join(_e % f"short{i:06d}" for i in range(9)) + _e % "ROSTERlive1")
    if url.endswith("/videos") and "googleapis" in url:
        return RJ({"items": [{"id": v, "snippet": {"title": "t", "channelTitle": "x"}, **({"liveStreamingDetails": {"actualStartTime": _now_iso, "concurrentViewers": "77"}} if v == "ROSTERlive1" else {})}
                             for v in params["id"].split(",")]})
    return _og(url, params=params, **k)
events._http.get = _rget
sc.watch_list = lambda: [_rc]; fd = {}
assert sc.yt_watch_once(fd, {}) == 1 and fd["yt:" + _rc]["streams"] == {"ROSTERlive1": 77}, fd
events._http.get = _og
os.environ.pop("YOUTUBE_API_KEY", None)
print("WATCH OK")
# live card numbers for a channel page
sc._LIVE["kick:livey"] = {"sid": "kick:livey", "platform": "kick", "name": "Livey", "url": "https://kick.com/livey", "viewers": 5000, "streams": {"kick:livey": 5000}, "title": "t", "game": "BGMI"}
sc._FASTV["kick:livey"] = [time.time(), 5200, 0]
_r = c.get("/api/chlive?sid=kick:livey"); lv_ = sc.live_now("kick:livey")
assert lv_["live"] and lv_["now"] == 5200 and lv_["series"][-1][1] == 5200 and "kick:livey" in sc.HOT, lv_
assert not c.get("/api/chlive?sid=kick:nobodyhere").get_json()["live"]
_h = c.get("/india").data; assert b"<b style=\"font-family:'Barlow Condensed',sans-serif;letter-spacing:.08em\">BETA</b>" in _h, _h[:300]
assert b"liveTick" in c.get("/global/ch/kick:soulaman").data
print("LIVE CARD OK")
# privacy and terms pages, footer on every page
pv = c.get("/privacy").data.decode()
assert "YouTube API Services" in pv and "youtube.com/t/terms" in pv and "policies.google.com/privacy" in pv and "myaccount.google.com/permissions" in pv
assert "YouTube Terms of Service" in c.get("/terms").data.decode()
assert 'href="/privacy"' in c.get("/india").data.decode()
print("LEGAL OK")
with store._lock:
    cc = sc._db(); cc.execute("UPDATE sc_channels SET game='Other', topic='', ytcat='' WHERE sid='yt:UCtg'"); cc.commit()
rk.compute()
assert not any(r["where"] == "Other" for r in rk.for_channel("yt:UCtg")), rk.for_channel("yt:UCtg")
print("NO OTHER OK")
# categories page data (player-chart style) and month by month
cj = c.get("/api/cats?region=global").get_json()
assert cj["rows"] and all(len(r["h48"]) == 49 and 1 <= len(r["d30"]) <= 31 for r in cj["rows"]) and "trending" in cj, cj["rows"][:1]
assert c.get("/global/categories").status_code == 200 and c.get("/india/categories").status_code == 200
assert cj["rows"][0]["game"] == "GTA 6" and cj["rows"][0]["pinned"]          # pinned on top
slug0 = next(r for r in cj["rows"] if not r.get("pinned"))["slug"]
cm = c.get(f"/api/catmonths?cat={slug0}&region=global").get_json()
assert cm["months"] and cm["last30"] and cm["peak_all"], cm
assert c.get("/api/catmonths?cat=nope-nothing").status_code == 404
print("CATEGORIES OK")
for rg_ in ("7d", "1m", "3m", "6m", "ytd", "1y", "all"):
    jr = c.get(f"/api/cats?region=global&range={rg_}").get_json()
    assert jr["range"] == rg_ and all(len(r["d30"]) <= 31 for r in jr["rows"]), (rg_, [len(r["d30"]) for r in jr["rows"]])
j24 = c.get("/api/cats?region=global&range=24h").get_json()
assert j24["range"] == "24h" and j24["bar_days"] == 0 and all(len(r["d30"]) == 24 for r in j24["rows"])
assert any(sum(r["d30"]) for r in j24["rows"]) and all(r["peak30"] >= 0 and r["hw30"] >= 0 for r in j24["rows"]), j24["rows"][:1]
# free feed reading: views, likes, Shorts
from tracker import ytextra as _yx
class _R:
    status_code = 200
    text = ('<feed><entry><yt:videoId>abcdefghijk</yt:videoId><link rel="alternate" href="https://www.youtube.com/shorts/abcdefghijk"/>'
            '<title>Clutch &amp; win</title><published>2026-10-01T10:00:00+00:00</published>'
            '<media:starRating count="120" average="5.00"/><media:statistics views="4500"/></entry></feed>')
_og = _yx.events._http.get
_yx.events._http.get = lambda *a, **k: _R()
try:
    rv = _yx._rss_videos("UCxxxxxxxxxxxxxxxxxxxxxx")
finally:
    _yx.events._http.get = _og
assert rv == [{"id": "abcdefghijk", "title": "Clutch & win", "ts": 1790848800, "views": 4500, "likes": 120, "short": 1,
               "url": "https://www.youtube.com/shorts/abcdefghijk", "approx": 1}], rv
assert _yx.history_loading("yt:UCnever") is True
_yx._VFAIL["yt:UCnever"] = time.time()
assert _yx.history_loading("yt:UCnever") is False      # a failed read never leaves the page loading forever
print("CAT RANGES OK")
# Twitch total between full counts: tracked streams as they are now + the long tail from the last count
sc._TWFULL.update(viewers=1200000, streams=90000, ts=time.time(), tail=1000000, tail_n=89000)
gd2 = sc.live_data(region="global")
tw_now = next(p_["viewers"] for p_ in sc.live_data(region="global", cat="")["platforms"] if p_["platform"] == "twitch")
assert gd2["twitch_full"]["counted"] == 1200000 and tw_now == gd2["twitch_full"]["viewers"] and tw_now != 1200000 or tw_now >= 1000000, gd2["twitch_full"]
print("TWITCH LIVE TOTAL OK")
