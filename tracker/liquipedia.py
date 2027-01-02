"""Which esports tournaments are on: Liquipedia's tournament lists (Upcoming / Ongoing / Completed), one page per game
wiki, read every 6 hours. Streams are matched to a tournament by its name in their titles (scene.tournament), so every
channel broadcasting or co-streaming it, in any country or language, counts towards one combined number.

Liquipedia content is CC-BY-SA 3.0; pages that use it link back to it. Their rules for automated reading: a
descriptive User-Agent, gzip, no fast reading. 2 Jan: a list every 6 s got the server blocked after the first few each
time, so the later games were never read (BGIS 2027 was missing). Now one request every SPACING seconds at most: every
game's list once a day, India's games twice, then the pages of the tournaments coming up (country, exact dates,
official channels), up to BATCH of them in one request. Nobody has to add an Indian tournament by hand."""
import os
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from tracker import events, store

UA = "letsgrowesports-live/1.1 (https://live.letsgrowesports.com; mail2lge@gmail.com)"
GAP = 60                # seconds between team-logo pages (tracker/pmgc.py)
SPACING = int(os.getenv("LP_SPACING_SEC", "600"))    # at most one request this often, restarts included
INDIA_WIKIS = ("pubgmobile", "freefire", "valorant", "pubg")      # read first, twice a day
LIST_EVERY = 24 * 3600
LIST_EVERY_IN = 12 * 3600
BATCH = 20               # tournament pages asked for in one request
AHEAD = 45               # days ahead a tournament's page is read (and India's are listed)
INFO_EVERY = 3 * 86400   # a page is read again after this; the day before it starts, after a day


class Busy(Exception):
    """The source asked us to slow down (HTTP 429)."""


def cool_left() -> float:
    """Seconds left of the rest they asked for. 26 Dec: every list had answered 429 for a week because each round kept
    asking the other 25 after the first refusal, again after 30 minutes, three times over."""
    return max(0.0, ((store.kv_get("lp_cool") or {}).get("until") or 0) - time.time())


def _refused(r):
    """Rest: what Retry-After says, else 1 h, doubling to 24 h while they keep refusing."""
    last = store.kv_get("lp_cool") or {}
    step = min(24 * 3600, max(3600, (last.get("step") or 1800) * 2))
    try:
        step = max(step, min(48 * 3600, int((getattr(r, "headers", None) or {}).get("Retry-After") or 0)))
    except ValueError:
        pass
    store.kv_set("lp_cool", {"until": time.time() + step, "step": step})


def pages(wiki: str, titles: list) -> dict:
    """{title asked for: wikitext} in one request, through the documented API. Raises Busy when resting or refused."""
    if cool_left() > 0:
        raise Busy("resting")
    store.kv_set("lp_asked", time.time())
    r = events._http.get(f"https://liquipedia.net/{wiki}/api.php", timeout=30,
                         params={"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "titles": "|".join(titles),
                                 "redirects": 1, "format": "json", "formatversion": 2},
                         headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    if r.status_code == 429:
        _refused(r)
        raise Busy("HTTP 429")
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    if store.kv_get("lp_cool"):
        store.kv_set("lp_cool", None)
    q = r.json().get("query") or {}
    moved = {x["from"]: x["to"] for k in ("normalized", "redirects") for x in q.get(k) or [] if x.get("from")}
    got = {pg.get("title"): ((((pg.get("revisions") or [{}])[0]).get("slots") or {}).get("main") or {}).get("content") or ""
           for pg in q.get("pages") or []}
    out = {}
    for t in titles:
        k = t
        for _ in range(3):                     # underscores to spaces, then a renamed page
            k = moved.get(k, k)
        out[t] = got.get(k) or got.get(t.replace("_", " ")) or (next(iter(got.values())) if len(titles) == len(got) == 1 else "")
    return out


def page(wiki: str, title: str) -> str:
    """One page's wikitext."""
    return pages(wiki, [title])[title]

# Liquipedia wiki -> (game name used on this site, other names the platforms use for it)
WIKIS = {
    "freefire": ("Free Fire", ["free fire", "garena free fire", "free fire max"]),
    "pubgmobile": ("PUBG Mobile", ["pubg mobile", "bgmi", "battlegrounds mobile india"]),
    "pubg": ("PUBG: Battlegrounds", ["pubg: battlegrounds", "pubg"]),
    "valorant": ("Valorant", ["valorant"]),
    "counterstrike": ("Counter-Strike 2", ["counter-strike", "counter-strike 2", "cs2"]),
    "dota2": ("Dota 2", ["dota 2"]),
    "leagueoflegends": ("League of Legends", ["league of legends"]),
    "wildrift": ("League of Legends: Wild Rift", ["wild rift"]),
    "mobilelegends": ("Mobile Legends", ["mobile legends", "mobile legends: bang bang", "mlbb"]),
    "rainbowsix": ("Rainbow Six Siege", ["rainbow six", "rainbow six siege", "tom clancy's rainbow six siege", "rainbow six siege x"]),
    "rocketleague": ("Rocket League", ["rocket league"]),
    "apexlegends": ("Apex Legends", ["apex legends"]),
    "callofduty": ("Call of Duty", ["call of duty", "cod mobile", "call of duty: warzone", "call of duty: black ops 7",
                                    "call of duty: black ops 6"]),
    "overwatch": ("Overwatch 2", ["overwatch", "overwatch 2"]),
    "fortnite": ("Fortnite", ["fortnite"]),
    "honorofkings": ("Honor of Kings", ["honor of kings"]),
    "marvelrivals": ("Marvel Rivals", ["marvel rivals"]),
    "easportsfc": ("EA Sports FC", ["ea sports fc", "ea sports fc 26", "ea sports fc 25", "fifa"]),
    "brawlstars": ("Brawl Stars", ["brawl stars"]),
    "clashroyale": ("Clash Royale", ["clash royale"]),
    "starcraft2": ("StarCraft II", ["starcraft ii", "starcraft 2"]),
    "deadlock": ("Deadlock", ["deadlock"]),
    "tft": ("Teamfight Tactics", ["teamfight tactics"]),
    "arenaofvalor": ("Arena of Valor", ["arena of valor", "honor of kings"]),   # the same game (international / Chinese
                                                                                # editions); the wiki holds HoK events too
    "fighters": ("Fighting games", ["street fighter 6", "tekken 8", "fatal fury", "mortal kombat 1", "2xko"]),
    "crossfire": ("CrossFire", ["crossfire", "crossfire hd", "crossfire: legends", "crossfire mobile"]),   # owner, 29 Nov
    "deltaforce": ("Delta Force", ["delta force", "delta force: hawk ops"]),
}
_BGMI = re.compile(r"\b(bgmi|bgis|bmps|bmsd|bmic|bmoc|battlin|battlegrounds mobile india)\b", re.I)   # Battlin: KRAFTON's
                                                                                                   # BGMI platform
_MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_LOCK = threading.Lock()


def _date(txt: str):
    """'Nov 06' (Liquipedia leaves out the year) -> the nearest date to today."""
    m = re.match(r"\s*([A-Za-z]{3})[a-z]*\s+(\d{1,2})(?:,?\s*(\d{4}))?", txt or "")
    if not m or m.group(1).lower() not in _MON:
        return None
    today = datetime.now(timezone.utc).date()
    mon, day = _MON[m.group(1).lower()], int(m.group(2))
    if m.group(3):
        years = [int(m.group(3))]
    else:
        years = [today.year - 1, today.year, today.year + 1]
    best = None
    for y in years:
        try:
            d = datetime(y, mon, day).date()
        except ValueError:
            continue
        if best is None or abs((d - today).days) < abs((best - today).days):
            best = d
    return best.isoformat() if best else None


def parse(wiki: str, text: str) -> list:
    """The raw Liquipedia:Tournaments page -> [{id, wiki, game, page, name, full, series, status, start, end, url}]."""
    game, _ = WIKIS.get(wiki, (wiki, []))
    out, status = [], None
    for line in (text or "").splitlines():
        s = line.strip()
        if s.startswith("*") and not s.startswith("**"):
            w = s.lstrip("*").strip().lower()
            status = "upcoming" if w.startswith("upcoming") else "ongoing" if w.startswith("ongoing") else \
                "completed" if w.startswith("completed") else None
            continue
        if not s.startswith("**") or not status:
            continue
        parts = [p.strip() for p in s.lstrip("*").split("|")]
        if len(parts) < 2 or not parts[0]:
            continue
        page, name = parts[0], parts[1] or parts[0]
        kv = dict(p.split("=", 1) for p in parts[2:] if "=" in p)
        full = re.sub(r"\s+", " ", page.replace("_", " ").replace("/", " ")).strip()
        series = page.split("/")[0].replace("_", " ").strip()
        g = "BGMI" if wiki == "pubgmobile" and (_BGMI.search(name) or _BGMI.search(full)) else game
        if wiki == "arenaofvalor" and "honor of kings" in full.lower():
            g = "Honor of Kings"       # 29 Nov: HoK Nation Clash was filed as Arena of Valor and its HoK streams taken off
        out.append({"id": f"{wiki}/{page}", "wiki": wiki, "game": g, "page": page, "name": name.strip(), "full": full,
                    "series": series, "status": status, "start": _date(kv.get("startdate", "")),
                    "end": _date(kv.get("enddate", "")) or _date(kv.get("startdate", "")),
                    "url": f"https://liquipedia.net/{wiki}/{page}"})
    return out


STATUS = {}      # each wiki's last read (health page): tournaments found, or why not (29 Nov: are CrossFire and Delta
                 # Force read at all?)


def read_list(wiki: str) -> bool:
    """Read one game's tournament list. A game whose read fails keeps its last good list."""
    reads = store.kv_get("lp_reads") or {}
    try:
        text = page(wiki, "Liquipedia:Tournaments")
        if "*" not in text:
            raise RuntimeError("empty list")
        new = parse(wiki, text)
    except Busy as e:                      # refused: nobody else is asked until the rest is over, this one goes first then
        STATUS[wiki] = {"ts": int(time.time()), "error": str(e)}
        print(f"Tournament lists: {e}, next try in {cool_left() / 3600:.1f} h")
        return False
    except Exception as e:
        print(f"Liquipedia {wiki}: {str(e)[:100]}")
        STATUS[wiki] = {"ts": int(time.time()), "error": str(e)[:100]}
        store.kv_set("lp_reads", {**reads, wiki: time.time()})     # its next turn comes with the next round
        return False
    have = store.kv_get("lp_tours") or {}
    store.kv_set("lp_tours", {"ts": time.time(), "tours": [t for t in have.get("tours") or [] if t["wiki"] != wiki] + new})
    store.kv_set("lp_reads", {**reads, wiki: time.time()})
    STATUS[wiki] = {"ts": int(time.time()), "tours": len(new)}
    _changed()
    try:
        from tracker import scene
        scene.merge_aliases()              # readings filed under a league name move onto the edition on now
    except Exception as e:
        print(f"Tournament merge: {str(e)[:120]}")
    return True


def _changed():
    _CACHE["ts"] = 0
    try:
        from tracker import autoev
        autoev._LAST["ts"] = 0             # look for new tournaments to track on the next discovery poll
    except Exception:
        pass


_FIELD = re.compile(r"\|\s*((?:youtube|twitch|kick)\d*|country|type|sdate|edate|date|liquipediatier)\s*=\s*([^|\n]*)", re.I)


def info_of(text: str) -> dict:
    """What a tournament's page says in its box: country, online or not, exact dates, tier, official channels (kept as
    the box's own lines, which autoev.links reads)."""
    i = (text or "").lower().find("{{infobox league")
    if i < 0:
        return {}
    box = text[i:]                       # the box ends at a line of its own: '}}'
    m = re.search(r"^\}\}", box, re.M)
    box = box[:m.start()] if m else box[:6000]
    f = {}
    for k, v in _FIELD.findall(re.sub(r"<!--.*?-->", "", box, flags=re.S)):
        if v.strip(" }"):
            f.setdefault(k.lower(), v.strip(" }"))
    day = lambda v: v if re.fullmatch(r"20\d\d-\d\d-\d\d", v or "") else None
    return {"country": f.get("country", ""), "type": f.get("type", "").lower(), "tier": f.get("liquipediatier", ""),
            "start": day(f.get("sdate") or f.get("date")), "end": day(f.get("edate") or f.get("date")),
            "text": "\n".join(f"|{k}={v}" for k, v in f.items() if re.match(r"youtube|twitch|kick|country", k))}


def _info_due(wiki: str, now: float) -> list:
    """Tournaments of a game whose page should be read: on now or starting within AHEAD days."""
    info, today, out = store.kv_get("lp_info") or {}, _today(), []
    for t in (store.kv_get("lp_tours") or {}).get("tours") or []:
        if t["wiki"] != wiki or not t.get("start") or not t.get("page"):
            continue
        s, e = t["start"], t.get("end") or t["start"]
        if s > (today + timedelta(days=AHEAD)).isoformat() or e < today.isoformat():
            continue
        near = s <= (today + timedelta(days=2)).isoformat()
        age = now - ((info.get(t["id"]) or {}).get("ts") or 0)
        if age > (86400 if near else INFO_EVERY):
            out.append((not near, s, t))
    return [t for _, _, t in sorted(out, key=lambda x: x[:2])]


def read_info(wiki: str, due: list) -> int:
    due = due[:BATCH]
    try:
        got = pages(wiki, [t["page"] for t in due])
    except Exception as e:
        print(f"Liquipedia pages {wiki}: {str(e)[:100]}")
        if isinstance(e, Busy):
            return 0
        got = {}                               # broken, not refused: asked again in a day, not every ten minutes
    info, now = store.kv_get("lp_info") or {}, int(time.time())
    for t in due:
        new = info_of(got.get(t["page"]) or "")
        info[t["id"]] = {**(info.get(t["id"]) or {}), **new, "ts": now}
    keep = {t["id"] for t in (store.kv_get("lp_tours") or {}).get("tours") or []}
    store.kv_set("lp_info", {k: v for k, v in info.items() if k in keep})
    _changed()
    return len(got)


def step(now: float = None) -> str:
    """At most one request: the list most overdue (India's games first), else a batch of tournament pages."""
    now = now or time.time()
    if cool_left() > 0 or now - (store.kv_get("lp_asked") or 0) < SPACING:
        return ""
    reads = store.kv_get("lp_reads") or {}
    for group, every in ((INDIA_WIKIS, LIST_EVERY_IN), ([w for w in WIKIS if w not in INDIA_WIKIS], LIST_EVERY)):
        late = [w for w in group if now - (reads.get(w) or 0) > every]
        if late:
            w = min(late, key=lambda w: reads.get(w) or 0)
            read_list(w)
            return f"list {w}"
        for w in group:
            due = _info_due(w, now)
            if due:
                read_info(w, due)
                return f"pages {w}"
    return ""


def loop():
    time.sleep(20)
    while True:
        try:
            step()
        except Exception as e:
            print(f"Tournament lists: {str(e)[:120]}")
        time.sleep(30)


def health() -> dict:
    """For the health page: how old each game's list is, and India's tournaments coming up."""
    now, reads = time.time(), store.kv_get("lp_reads") or {}
    return {"read_h_ago": {w: round((now - reads[w]) / 3600, 1) for w in WIKIS if reads.get(w)},
            "never_read": [w for w in WIKIS if not reads.get(w)], "pages": len(store.kv_get("lp_info") or {}),
            "errors": {w: v["error"] for w, v in STATUS.items() if v.get("error")},
            "india_next": [[t["name"], t["game"], t["start"]] for t in sorted(
                (t for t in tours() if t.get("india") and t.get("start") and t["status"] != "completed"), key=lambda t: t["start"])[:20]]}


_CACHE = {"ts": 0, "all": [], "active": []}
HAND_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live", "tours.json")


def _words(t: dict) -> set:
    return set(re.findall(r"[a-z0-9]+", f"{t.get('name', '')} {t.get('full', '')}".lower())) - \
        {"2025", "2026", "2027", "season", "championship", "world", "the", "of", "series", "league", "cup", "international", "s1", "finals"}


def _merge_hand(allt: list) -> list:
    """The hand-kept tournaments (tracker/live/tours.json) join the automatic lists; when both know one (the same game,
    dates within 3 days, a word of its own in common), the automatic row stays and takes the hand-kept channels."""
    try:
        with open(HAND_FILE, encoding="utf-8") as f:
            hand = json.load(f).get("tours") or []
    except (OSError, ValueError):
        return allt
    def near(a, b):
        try:
            return abs((datetime.fromisoformat(a) - datetime.fromisoformat(b)).days) <= 3
        except (TypeError, ValueError):
            return False
    for h in hand:
        if h.get("stages"):                     # one tournament from its first stage to its final: its stages on the
            pre = h["name"].lower()              # automatic list ('BGIS 2027: The Grind') are not events of their own
            allt = [t for t in allt if t.get("hand") or t.get("game") != h["game"] and t.get("wiki") != h.get("wiki")
                    or not t["name"].lower().startswith(pre)]
        same = [t for t in allt if not t.get("hand") and (t["name"].lower() == h["name"].lower() or t.get("game") == h["game"] and
                near(t.get("start"), h.get("start")) and (near(t.get("end"), h.get("end")) or not h.get("end")) and _words(t) & _words(h))]
        extra = {k: h[k] for k in ("alias", "youtube", "twitch", "queries", "gl", "games") if h.get(k)}
        if same:
            same[0]["india_hand"] = h.get("india")
            for k, v in extra.items():
                same[0].setdefault(k, v)
            if h.get("start") and same[0]["name"].lower() == h["name"].lower():
                same[0]["start"], same[0]["end"] = h["start"], h.get("end") or same[0].get("end")
            continue
        end = h.get("end")
        if not end and h.get("start"):          # not announced: open_days after the start (the page shows the start only)
            extra["open_end"] = (datetime.fromisoformat(h["start"]) + timedelta(days=h.get("open_days") or 7)).date().isoformat()
        allt.append({"id": "hand/" + h["name"], "wiki": h.get("wiki") or "", "game": h["game"], "page": "", "name": h["name"],
                     "full": h.get("full") or h["name"], "series": h.get("series") or h["name"], "status": "ongoing", "india_hand": h.get("india"),
                     "start": h.get("start"), "end": end, "url": "", "hand": True, **extra})
    return allt


_IN_NAME = re.compile(r"\b(?:[Ii]ndian?|INDIAN?|BGMI|BGIS|BMPS|BMIC|BMSD|BMOC|Battlin|(?i:skyesports|upthrust|jioblast|nodwin|krafton india))\b")


def is_india(t: dict) -> bool:
    """An Indian tournament: its page says India, it is BGMI, or its name says so."""
    if t.get("india_hand"):
        return True
    c = (t.get("country") or "").strip().lower()
    if c:
        return c in ("india", "in", "ind") or t.get("game") == "BGMI"
    return t.get("game") == "BGMI" or bool(_IN_NAME.search(f"{t.get('name', '')} {t.get('full', '')}"))


def _today():
    """Today in India (a function so tests can set the day)."""
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def tours() -> list:
    """Every tournament Liquipedia lists (upcoming, ongoing, recent), from the database, refreshed each minute."""
    if time.time() - _CACHE["ts"] > 60:
        with _LOCK:
            have = store.kv_get("lp_tours") or {}
            allt = _merge_hand([dict(t) for t in have.get("tours") or []])
            fix, info = _dates_by_hand(), store.kv_get("lp_info") or {}
            for t in allt:                 # dates Liquipedia's list leaves out, given by hand (tracker/live/tour_dates.json)
                if t.get("wiki") == "pubgmobile" and t.get("game") == "PUBG Mobile" and \
                        (_BGMI.search(t["name"]) or _BGMI.search(t.get("full") or "")):
                    t["game"] = "BGMI"         # read before a BGMI name was known (Battlin, 29 Nov)
                f = info.get(t["id"]) or {}
                t["country"], t["online"] = f.get("country") or "", f.get("type") == "online"
                if f.get("start"):             # the page's own dates have the year; the list leaves it out
                    t["start"], t["end"] = f["start"], f.get("end") or t.get("end") or f["start"]
                if t.get("wiki") == "pubgmobile" and t["country"].strip().lower() in ("india", "in"):
                    t["game"] = "BGMI"         # PUBG Mobile is banned in India
                t["india"] = is_india(t)
                d = fix.get(t["name"]) or fix.get(t.get("page", ""))
                if d and not t.get("start"):
                    t["start"], t["end"] = d[0], (d[1] if len(d) > 1 else d[0])
            today = _today()
            act = []
            for t in allt:
                try:
                    s = datetime.fromisoformat(t["start"]).date() if t.get("start") else None
                    last = t.get("end") or t.get("open_end")
                    e = datetime.fromisoformat(last).date() if last else s
                except ValueError:
                    continue
                if s and e:                # the dates decide, not the status last read (19 Dec: Liquipedia answering 429
                    # for days left FFWS, CEGC, PIC and others 'ongoing' weeks after they ended)
                    t["status"] = "completed" if e < today else "upcoming" if s > today else "ongoing"
                if s and e and s - timedelta(days=1) <= today <= e + timedelta(days=1) or not (s and e) and t["status"] == "ongoing":
                    act.append(t)
            _CACHE.update(ts=time.time(), all=allt, active=act)
    return _CACHE["all"]


DATES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live", "tour_dates.json")


def _dates_by_hand() -> dict:
    """{tournament name or Liquipedia page: [start, end]} for tournaments whose dates Liquipedia's list leaves out
    (29 Nov: PGL Major Singapore 2026 had none, so readings from a month before it began stayed under it and gave it
    a 631K peak from 31 Oct). A live list: read again when it changes, no restart."""
    try:
        with open(DATES_FILE, encoding="utf-8") as f:
            return {k: v for k, v in json.load(f).items() if isinstance(v, list) and v}
    except (OSError, ValueError):
        return {}


def active() -> list:
    """Tournaments on now (Liquipedia's 'ongoing', or within a day of their dates): the ones streams are matched to."""
    tours()
    return _CACHE["active"]


def game_ok(t: dict, game: str) -> bool:
    """Can a stream filed under `game` be this tournament's broadcast? Unknown games ('', 'Other') can."""
    if not game or game in ("Other", "Other tournaments"):
        return True
    g = game.lower()
    if t["game"] == "BGMI":
        return g in ("bgmi", "pubg mobile")
    _, names = WIKIS.get(t["wiki"], ("", []))
    names = names + (t.get("games") or [])
    return g == t["game"].lower() or any(g == n or g.startswith(n) for n in names)


def start():
    threading.Thread(target=loop, daemon=True).start()
