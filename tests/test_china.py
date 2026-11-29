"""China (owner, 29 Nov: "we need to track China as well"): Huya and Douyu live lists on their own page, as each
platform's popularity score, never mixed into viewer totals. Fixtures are shaped like the server's probe answers.
Run: python3 tests/test_china.py"""
import json, os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/c.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import china, store, web

HUYA = {"status": 200, "message": "", "data": {"page": 1, "pageSize": 120, "totalPage": 68, "datas": [
    {"gameFullName": "王者荣耀", "totalCount": 2517727, "nick": "王者荣耀赛事", "introduction": "2026王者荣耀国家杯 总决赛",
     "avatar180": "https://huyaimg.msstatic.com/avatar/1076/a.jpg", "profileRoom": 660002, "uid": 1},
    {"gameFullName": "和平精英", "totalCount": 1800000, "nick": "某主播", "introduction": "决赛圈吃鸡 新赛季上分",
     "avatar180": "http://huyaimg.msstatic.com/avatar/2/b.jpg", "profileRoom": "485503", "uid": 2},
    {"gameFullName": "户外", "totalCount": "3176521", "nick": "彡彡九户外", "introduction": "上山", "avatar180": "", "profileRoom": 485504},
    {"gameFullName": "王者荣耀", "totalCount": 50000, "nick": "陪看主播", "introduction": "陪看KPL季后赛", "profileRoom": 700},
    {"gameFullName": "三角洲行动", "totalCount": 200, "nick": "df", "introduction": "跑刀", "profileRoom": 3002, "gid": 6219},
    {"gameFullName": "X", "totalCount": "n/a", "profileRoom": 1},             # unreadable score: left out
    {"gameFullName": "X", "totalCount": 5, "profileRoom": "abc"}]}}         # not a room number: left out
DOUYU = {"code": 0, "msg": "success", "data": {"ct": {}, "rl": [
    {"type": 1, "rid": 9209119, "rn": "斗鱼和平精英冒险之旅-冰雪篇", "nn": "斗鱼和平活动直播间", "c2name": "和平精英", "ol": 5062799,
     "av": "avatar_v3/202611/5ae192e4250b40b8ab7229f", "od": "官方活动直播间"},
    {"type": 1, "rid": 793400, "rn": "KPL 总决赛 二路解说", "nn": "DL丶拖米", "c2name": "王者荣耀", "ol": 900000, "av": "bad av!"},
    {"type": 1, "rid": 3001, "rn": "休闲", "nn": "cf玩家", "c2name": "穿越火线", "ol": 100, "cid2": 33},
    {"type": 2, "rid": 5, "rn": "ad", "nn": "ad", "c2name": "", "ol": 9e9}]}}

# esports and events: tournament words count; the final circle and ranked seasons don't
assert china.kind_of("王者荣耀赛事", "2026王者荣耀国家杯 总决赛") == "official"
assert china.kind_of("某主播", "决赛圈吃鸡 新赛季上分") == ""
assert china.kind_of("陪看主播", "陪看KPL季后赛") == "co-stream"
assert china.kind_of("DL丶拖米", "KPL 总决赛 二路解说") == "co-stream"
assert china.kind_of("Faker", "LPL spring") == "esports"
assert china.kind_of("x", "SKPLAY") == ""                    # KPL inside a word is not KPL
assert china.kind_of("是猴子嗷", "【铁皮双倍】晋级赛/上分/带粉") == ""        # a ranked promotion series
assert china._room("douyu", "1", "a", "万象王牌&middot;S1决赛", "热门游戏", 5, "", "")["title"] == "万象王牌·S1决赛"
assert china._art("Popular games") == "/caticon/gaming.svg" and china._art("Talent shows") == "/caticon/music.svg"

h = china.huya_rooms(HUYA)
assert [r["sid"] for r in h] == ["huya:660002", "huya:485503", "huya:485504", "huya:700", "huya:3002"], h
assert h[4]["gid"] == "6219" and h[4]["game"] == "Delta Force"
assert h[0]["game"] == "Honor of Kings" and h[0]["game_zh"] == "王者荣耀" and h[0]["kind"] == "official" and h[0]["url"] == "https://www.huya.com/660002"
assert h[1]["logo"].startswith("https://huyaimg.msstatic.com/") and h[2]["score"] == 3176521 and h[2]["game"] == "IRL"
d = china.douyu_rooms(DOUYU)
assert [r["sid"] for r in d] == ["douyu:9209119", "douyu:793400", "douyu:3001"], d
assert d[2]["gid"] == "33" and d[2]["game"] == "CrossFire"
assert d[0]["logo"] == "https://apic.douyucdn.cn/upload/avatar_v3/202611/5ae192e4250b40b8ab7229f_middle.jpg" and d[1]["logo"] == ""
assert d[0]["kind"] == "" and d[0]["game"] == "Game for Peace"          # a platform's own event room is not esports

# one read: every list, rooms seen twice kept once (their higher score)
seen = []
china.GAP = 0
def fake(url):
    seen.append(url)
    if "huya" in url:
        return HUYA if "page=1" in url else {"data": {"datas": []}}
    if "/0_0/1" in url or "/2_181/1" in url:
        return DOUYU
    return {"data": {"rl": []}}
china._get = fake
s = china.fetch()
# the main lists, then Honor of Kings (known ids), CrossFire and Delta Force (ids learned from the main lists), 2 pages each
assert len(seen) == china.PAGES * 2 + 8, seen
assert {u.split("gameId=")[1].split("&")[0] for u in seen if "gameId=" in u} == {"2336", "6219"}
assert {u.split("mixList/")[1].split("/")[0] for u in seen if "/2_" in u} == {"2_181", "2_33"}
assert s["ok"] == {"huya": True, "douyu": True} and not s["errors"]
assert [r["sid"] for r in s["rooms"]][:3] == ["douyu:9209119", "huya:485504", "huya:660002"]
assert len({r["sid"] for r in s["rooms"]}) == len(s["rooms"]) == 8
T = 1795900000
china.take(s, T)
china._save()

# Douyu fails on the next read: its last rooms stay, today's peaks keep the highest score
HUYA["data"]["datas"][0]["totalCount"] = 3000000
def fake2(url):
    if "douyu" in url:
        raise OSError("timed out")
    return HUYA if "page=1" in url else {"data": {"datas": []}}
china._get = fake2
s2 = china.fetch()
assert s2["ok"] == {"huya": True, "douyu": False} and "douyu" in s2["errors"]
china.take(s2, T + 300)
a = china.api()
assert {r["p"] for r in a["rooms"]} == {"huya", "douyu"}
hok = next(g for g in a["games"] if g["name"] == "Honor of Kings")
assert hok["huya"] == 3000000 + 50000 and hok["douyu"] == 900000 and hok["rooms"] == 3 and hok["zh"] == "王者荣耀"
assert a["games"][0]["name"] == "Game for Peace"                   # 1.8M + 5.06M
es = [r["sid"] for r in a["esports"]]
assert es == ["huya:660002", "douyu:793400", "huya:700"], es
top = {r["sid"]: r for r in a["today"]}
assert top["huya:660002"]["score"] == 3000000 and top["huya:660002"]["at"] == T + 300
assert [p["ok"] for p in a["platforms"]] == [True, False] and a["platforms"][1]["error"]
assert "not viewer counts" in a["note"]
assert {r["sid"] for r in a["today_esports"]} == {"huya:660002", "douyu:793400", "huya:700"}

# a restart keeps the day
china._NOW.clear(); china._DAY.clear()
store.kv_set("china_day", dict(store.kv_get("china_day"), day=china._today()))
china._load()
assert china._NOW["rooms"] and china._DAY["rooms"]

# the page and its data
c = web.app.test_client()
r = c.get("/global/china")
assert r.status_code == 200, r.status_code
body = r.get_data(as_text=True)
assert "China <em>live</em>" in body and "never added to any viewer total" in body and "/api/china" in body
assert c.get("/china").status_code == 301 and c.get("/china").headers["Location"].endswith("/global/china")
j = json.loads(c.get("/api/china").get_data(as_text=True))
assert j["platforms"][0]["name"] == "Huya" and j["rooms"]
assert web._imgp_ok("https://huyaimg.msstatic.com/avatar/1076/a.jpg") and web._imgp_ok("https://apic.douyucdn.cn/upload/a_middle.jpg")
assert not web._imgp_ok("https://evil-msstatic.com/a.jpg")
from tracker import scenepage
assert "/global/china" in scenepage.PAGE if hasattr(scenepage, "PAGE") else True
print("CHINA OK")
