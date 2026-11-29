"""China (owner, 29 Nov: "we need to track China as well"; he picked a separate China section).

Huya and Douyu publish a popularity score per room (Huya 人气, Douyu 热度), not a count of people watching: one
streamer alone shows 2.5M to 5M. So China is its own page (/global/china), labelled as the platforms' own scores and
never added to any viewer total, chart, ranking or tournament peak. Bilibili's room list needs signed requests and
Douyin answers with a captcha: neither is read (nothing is bypassed).

Every 2 minutes (owner, 29 Nov: 5 was too long): the first pages of each platform's live list (most popular first)
plus its Honor of Kings, CrossFire and Delta Force lists, the same public requests their web pages make, about 1.5 s
apart (about 20 requests a read: faster risks the platforms refusing the server, and then China shows nothing). Kept: the latest snapshot, and today's highest score
per room and per game (kv, so a restart keeps the day)."""
import html
import re
import threading
import time
from datetime import datetime

import requests

from tracker import store

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0.0.0 Safari/537.36")
EVERY = 120
PAGES = 4                    # 120 rooms a page: the 480 most popular rooms on each platform
GAP = 1.5
HUYA = "https://www.huya.com/cache.php?m=LiveList&do=getLiveListByPage&tagAll=0&page={n}"
HUYA_GAME = "https://www.huya.com/cache.php?m=LiveList&do=getLiveListByPage&gameId={g}&tagAll=0&page={n}"
DOUYU = "https://www.douyu.com/gapi/rkc/directory/mixList/0_0/{n}"
DOUYU_GAME = "https://www.douyu.com/gapi/rkc/directory/mixList/2_{g}/{n}"
# Games whose own lists are read too, for their smaller event rooms (owner, 29 Nov: Honor of Kings, CrossFire, Delta
# Force). A list's id is learned from the rooms in the main lists (Huya gid, Douyu cid2); Honor of Kings' is known.
EVENT_GAMES = ("王者荣耀", "穿越火线", "三角洲行动")
KNOWN_IDS = {("huya", "王者荣耀"): "2336", ("douyu", "王者荣耀"): "181"}
_IDS = dict(KNOWN_IDS)
PLATFORMS = {"huya": "Huya", "douyu": "Douyu"}

# Chinese category names as the platforms write them -> the name the rest of the site uses (covers come from it).
GAMES = {
    "王者荣耀": "Honor of Kings", "英雄联盟": "League of Legends", "英雄联盟手游": "League of Legends: Wild Rift",
    "和平精英": "Game for Peace", "绝地求生": "PUBG: Battlegrounds", "穿越火线": "CrossFire", "CF手游": "CrossFire Mobile",
    "无畏契约": "VALORANT", "三角洲行动": "Delta Force", "永劫无间": "NARAKA: BLADEPOINT", "永劫无间手游": "NARAKA: BLADEPOINT Mobile",
    "金铲铲之战": "Teamfight Tactics Mobile", "云顶之弈": "Teamfight Tactics", "第五人格": "Identity V", "原神": "Genshin Impact",
    "我的世界": "Minecraft", "DOTA2": "Dota 2", "CS2": "Counter-Strike", "CS:GO": "Counter-Strike", "反恐精英": "Counter-Strike",
    "暗区突围": "Arena Breakout", "火影忍者": "Naruto Mobile", "QQ飞车": "QQ Speed", "炉石传说": "Hearthstone",
    "魔兽世界": "World of Warcraft", "DNF": "Dungeon & Fighter", "地下城与勇士": "Dungeon & Fighter", "逆水寒": "Justice Online",
    "梦幻西游": "Fantasy Westward Journey", "蛋仔派对": "Eggy Party", "球球大作战": "Battle of Balls", "使命召唤手游": "Call of Duty: Mobile",
    "崩坏：星穹铁道": "Honkai: Star Rail", "鸣潮": "Wuthering Waves", "黑神话：悟空": "Black Myth: Wukong", "主机游戏": "Console games",
    "单机热游": "Single-player games", "综合手游": "Mobile games", "网游竞技": "PC games", "新游推荐": "New games",
    "户外": "IRL", "一起看": "Watch together", "星秀": "Just Chatting", "颜值": "Just Chatting", "交友": "Just Chatting",
    "音乐": "Music", "二次元": "Anime", "美食": "Food & Drink", "体育": "Sports", "足球": "Football", "篮球": "Basketball",
    "中国象棋": "Xiangqi (Chinese chess)", "国际象棋": "Chess", "棋牌": "Board & card games", "数码科技": "Tech",
    "Apex英雄": "Apex Legends", "APEX英雄": "Apex Legends", "守望先锋": "Overwatch 2", "街头篮球": "FreeStyle",
    "热门游戏": "Popular games", "主机其他游戏": "Console games", "lol云顶之弈": "Teamfight Tactics", "天天象棋": "Xiangqi (Chinese chess)",
    "自走棋": "Auto Chess", "才艺": "Talent shows", "一起玩": "Play together", "二次元游戏": "Anime games", "坦克世界": "World of Tanks",
    "DNF手游": "Dungeon & Fighter Mobile", "三国杀": "Legends of the Three Kingdoms", "无畏契约：源能行动": "VALORANT Mobile",
    "FC ONLINE": "EA SPORTS FC Online", "饥荒": "Don't Starve", "剑网3": "JX Online 3", "魔兽争霸": "Warcraft III",
    "格斗游戏": "Fighting games", "雀魂": "Mahjong Soul", "欢乐麻将": "Mahjong", "掌心全民麻将": "Mahjong", "JJ斗地主": "Dou Dizhu (card game)",
    "足球游戏": "Football games", "恐怖游戏": "Horror games", "竖屏美女": "Just Chatting", "原创": "Original content",
}
NOT_GAMES = {"IRL", "Watch together", "Just Chatting", "Music", "Anime", "Food & Drink", "Tech", "Console games",
             "Single-player games", "Mobile games", "PC games", "New games", "Popular games", "Talent shows", "Play together",
             "Anime games", "Fighting games", "Mahjong", "Dou Dizhu (card game)", "Football games", "Horror games",
             "Original content", "Board & card games"}

# Esports and events in a room's title or name. 决赛圈 (the final circle) is ordinary battle royale play, and 赛季 (a
# ranked season) and 晋级赛 (a ranked promotion series) are everyday ranked streaming: none of them counts.
ESPORTS = re.compile(r"(?:总|半)?决赛(?!圈)|联赛|世界赛|世界杯|锦标赛|邀请赛|冠军杯|冠军赛|职业|赛事|淘汰赛|小组赛|季后赛|常规赛|选拔赛|"
                     r"国家队|国家杯|电竞|\bKPL\b|\bKGL\b|\bLPL\b|\bLDL\b|\bPEL\b|\bCFPL\b|\bCFML\b|\bVCT\b|\bMSI\b|\bWorlds\b|"
                     r"\bMajor\b|\bMasters\b|\bNation\b|\bEWC\b|\bFFWS\b|\bPMGC\b|\bTI\d*\b", re.I)
OFFICIAL = re.compile(r"官方|赛事")
CO_STREAM = re.compile(r"陪看|二路|观赛|看比赛|一起看|解说")

_NOW = {}          # the latest snapshot (api())
_DAY = {}          # {"day": "YYYY-MM-DD", "rooms": {sid: room + peak, at}, "games": {name: {huya, douyu, at}}}
_LOCK = threading.Lock()
_http = requests.Session()
_http.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})


def _today(ts=None) -> str:
    from tracker import events
    return datetime.fromtimestamp(ts or time.time(), events.REPORT_TZ).strftime("%Y-%m-%d")


def _https(u: str) -> str:
    u = (u or "").strip()
    return "https://" + u[7:] if u.startswith("http://") else u


def kind_of(name: str, title: str) -> str:
    """'official' (the organiser's or platform's event room), 'co-stream' (a streamer watching along), 'esports'
    (other event rooms), or '' (everything else)."""
    t = f"{name} {title}"
    if not ESPORTS.search(t):
        return ""
    if OFFICIAL.search(name or "") or re.search(r"官方直播|官方频道", title or ""):
        return "official"
    return "co-stream" if CO_STREAM.search(t) else "esports"


def _room(p, rid, name, title, game_zh, score, logo, url, gid=""):
    game_zh = (game_zh or "").strip()
    name, title = html.unescape(name or "").strip(), html.unescape(title or "").strip()    # Douyu writes &middot;
    return {"sid": f"{p}:{rid}", "p": p, "name": name[:60], "title": title[:120],
            "game_zh": game_zh, "game": GAMES.get(game_zh, ""), "score": int(score or 0), "logo": _https(logo),
            "url": url, "kind": kind_of(name, title), "gid": str(gid or "") if str(gid or "").isdigit() else ""}


def huya_rooms(js) -> list:
    out = []
    for x in ((js or {}).get("data") or {}).get("datas") or []:
        rid = str(x.get("profileRoom") or "").strip()
        if not rid.isdigit():
            continue
        try:
            score = int(x.get("totalCount") or 0)
        except (TypeError, ValueError):
            continue
        out.append(_room("huya", rid, x.get("nick"), x.get("introduction") or x.get("roomName"), x.get("gameFullName"),
                         score, x.get("avatar180"), f"https://www.huya.com/{rid}", x.get("gid")))
    return out


def douyu_rooms(js) -> list:
    out = []
    for x in ((js or {}).get("data") or {}).get("rl") or []:
        if x.get("type") != 1:                  # 1 is a live room; others are ads, videos, topic cards
            continue
        rid = str(x.get("rid") or "").strip()
        if not rid.isdigit():
            continue
        try:
            score = int(x.get("ol") or 0)
        except (TypeError, ValueError):
            continue
        av = (x.get("av") or "").strip()
        logo = f"https://apic.douyucdn.cn/upload/{av}_middle.jpg" if re.fullmatch(r"[A-Za-z0-9_/.-]{4,160}", av) else ""
        out.append(_room("douyu", rid, x.get("nn"), x.get("rn"), x.get("c2name"), score, logo, f"https://www.douyu.com/{rid}",
                         x.get("cid2")))
    return out


def _get(url):
    r = _http.get(url, timeout=20)
    r.raise_for_status()
    return r.json()


def fetch() -> dict:
    """One read of both platforms: {"rooms": [...], "ok": {p: bool}, "errors": {p: str}, "listed": {p: n}}."""
    rooms, ok, errors, listed = {}, {}, {}, {}
    parse = {"huya": huya_rooms, "douyu": douyu_rooms}
    jobs = [("huya", HUYA.format(n=n)) for n in range(1, PAGES + 1)] + [("douyu", DOUYU.format(n=n)) for n in range(1, PAGES + 1)]

    def run(jobs, first):
        for i, (p, url) in enumerate(jobs):
            if i or not first:
                time.sleep(GAP)
            try:
                got = parse[p](_get(url))
            except Exception as e:
                errors.setdefault(p, f"{type(e).__name__}: {str(e)[:120]}")
                continue
            if got:
                ok[p] = True
            for r in got:
                listed[p] = listed.get(p, 0) + (r["sid"] not in rooms)
                if r["sid"] not in rooms or r["score"] > rooms[r["sid"]]["score"]:
                    rooms[r["sid"]] = r

    run(jobs, True)
    for r in rooms.values():                    # learn each event game's list id from its rooms
        if r["game_zh"] in EVENT_GAMES and r["gid"] and (r["p"], r["game_zh"]) not in KNOWN_IDS:
            _IDS[(r["p"], r["game_zh"])] = r["gid"]
    more = [(p, (HUYA_GAME if p == "huya" else DOUYU_GAME).format(g=g, n=n))
            for (p, game), g in sorted(_IDS.items()) if game in EVENT_GAMES for n in (1, 2)]
    run(more, False)
    for p in PLATFORMS:
        ok.setdefault(p, False)
    return {"rooms": sorted(rooms.values(), key=lambda r: -r["score"]), "ok": ok, "errors": errors, "listed": listed}


def _games(rooms) -> list:
    g = {}
    for r in rooms:
        k = r["game"] or r["game_zh"] or "Other"
        x = g.setdefault(k, {"name": k, "zh": r["game_zh"] if r["game"] else "", "huya": 0, "douyu": 0, "rooms": 0, "top": None})
        x[r["p"]] += r["score"]
        x["rooms"] += 1
        if not x["top"] or r["score"] > x["top"]["score"]:
            x["top"] = {"name": r["name"], "p": r["p"], "score": r["score"], "url": r["url"]}
    return sorted(g.values(), key=lambda x: -(x["huya"] + x["douyu"]))


def take(snap: dict, ts=None):
    """Keep a read: the snapshot, and today's highest score per room and per game."""
    ts = int(ts or time.time())
    rooms = snap["rooms"]
    games = _games(rooms)
    day = _today(ts)
    with _LOCK:
        prev = _NOW.get("rooms") or []
        keep_old = {p for p, good in snap["ok"].items() if not good}   # a platform that failed keeps its last rooms
        if keep_old and prev:
            rooms = sorted([r for r in rooms if r["p"] not in keep_old] + [r for r in prev if r["p"] in keep_old],
                           key=lambda r: -r["score"])
            games = _games(rooms)
        _NOW.clear()
        _NOW.update(ts=ts, rooms=rooms, games=games, ok=snap["ok"], errors=snap["errors"], listed=snap["listed"])
        if _DAY.get("day") != day:
            _DAY.clear()
            _DAY.update(day=day, rooms={}, games={})
        for r in snap["rooms"]:
            d = _DAY["rooms"].get(r["sid"])
            if not d or r["score"] > d["peak"]:
                _DAY["rooms"][r["sid"]] = dict(r, peak=r["score"], at=ts)
        for g in _games(snap["rooms"]):
            d = _DAY["games"].setdefault(g["name"], {"name": g["name"], "zh": g["zh"], "huya": 0, "douyu": 0, "at": ts})
            if g["huya"] + g["douyu"] > d["huya"] + d["douyu"]:
                d.update(huya=g["huya"], douyu=g["douyu"], at=ts)
        if len(_DAY["rooms"]) > 3000:            # the day's 1,500 biggest rooms are plenty
            top = sorted(_DAY["rooms"].values(), key=lambda r: -r["peak"])[:1500]
            _DAY["rooms"] = {r["sid"]: r for r in top}


def _save():
    with _LOCK:
        now = dict(_NOW, rooms=(_NOW.get("rooms") or [])[:600])
        day = {"day": _DAY.get("day"), "games": dict(list((_DAY.get("games") or {}).items())[:400]),
               "rooms": {r["sid"]: r for r in sorted((_DAY.get("rooms") or {}).values(), key=lambda r: -r["peak"])[:500]}}
    store.kv_set("china_now", now)
    store.kv_set("china_day", day)


def _load():
    now, day = store.kv_get("china_now") or {}, store.kv_get("china_day") or {}
    with _LOCK:
        if now.get("rooms") and not _NOW:
            _NOW.update(now)
        if day.get("day") == _today() and not _DAY:
            _DAY.update(day)


ICON_OF = {"IRL": "irl", "Just Chatting": "just-chatting", "Music": "music", "Sports": "sports", "Football": "sports",
           "Basketball": "sports", "Chess": "sports", "Xiangqi (Chinese chess)": "sports", "Talent shows": "music",
           "Popular games": "gaming", "Console games": "gaming", "Single-player games": "gaming", "Mobile games": "gaming",
           "PC games": "gaming", "New games": "gaming", "Anime games": "gaming", "Fighting games": "gaming",
           "Football games": "gaming", "Horror games": "gaming", "Play together": "gaming"}


def _art(game: str) -> str:
    """A cover for a game the rest of the site knows by this name; an icon tile for the rest (never a guess)."""
    from tracker import caticon, scene
    if not game or game in NOT_GAMES or game in ICON_OF:
        return caticon.url(ICON_OF.get(game, "other"))
    try:
        return scene.cat_art(game) or caticon.url("gaming")
    except Exception:
        return caticon.url("gaming")


def _public(r: dict, peak=False) -> dict:
    o = {k: r.get(k) for k in ("sid", "p", "name", "title", "game", "game_zh", "score", "logo", "url", "kind")}
    if peak:
        o.update(score=r.get("peak"), at=r.get("at"))
    return o


def api() -> dict:
    """/api/china: the latest read, today's biggest rooms and games."""
    with _LOCK:
        now, day = dict(_NOW), {"day": _DAY.get("day"), "rooms": dict(_DAY.get("rooms") or {}), "games": dict(_DAY.get("games") or {})}
    rooms = now.get("rooms") or []
    plats = []
    for p, label in PLATFORMS.items():
        mine = [r for r in rooms if r["p"] == p]
        plats.append({"p": p, "name": label, "ok": bool((now.get("ok") or {}).get(p)), "rooms": len(mine),
                      "score": sum(r["score"] for r in mine), "top": _public(mine[0]) if mine else None,
                      "error": (now.get("errors") or {}).get(p, "")})
    games = []
    for g in (now.get("games") or [])[:80]:
        d = day["games"].get(g["name"]) or {}
        games.append(dict(g, art=_art(g["name"] if g["zh"] else ""), day_peak=(d.get("huya", 0) + d.get("douyu", 0)) or None))
    esports = [_public(r) for r in rooms if r.get("kind")][:120]
    today = sorted(day["rooms"].values(), key=lambda r: -r["peak"])[:150]
    return {"updated": now.get("ts"), "day": day["day"], "every": EVERY, "platforms": plats, "games": games,
            "esports": esports, "rooms": [_public(r) for r in rooms[:150]], "today": [_public(r, peak=True) for r in today],
            "today_esports": [_public(r, peak=True) for r in today if r.get("kind")][:60],
            "note": "Huya and Douyu popularity scores (人气 / 热度), not viewer counts. Never added to viewer totals."}


def run_once():
    snap = fetch()
    if snap["rooms"] or not _NOW:
        take(snap)
        _save()
    return snap


def loop():
    try:
        _load()
    except Exception as e:
        print(f"China: could not load the saved day: {str(e)[:160]}")
    time.sleep(20)
    while True:
        t0 = time.time()
        try:
            s = run_once()
            if s["errors"]:
                print("China: " + "; ".join(f"{p} {e}" for p, e in s["errors"].items()))
        except Exception as e:
            print(f"China read failed: {str(e)[:200]}")
        time.sleep(max(30, EVERY - (time.time() - t0)))


def start():
    import os
    if os.getenv("CHINA", "true").lower() != "true":
        return
    threading.Thread(target=loop, daemon=True, name="china").start()
