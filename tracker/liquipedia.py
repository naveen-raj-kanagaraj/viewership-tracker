"""Which esports tournaments are on: Liquipedia's tournament lists (Upcoming / Ongoing / Completed), one page per game
wiki, read every 6 hours. Streams are matched to a tournament by its name in their titles (scene.tournament), so every
channel broadcasting or co-streaming it, in any country or language, counts towards one combined number.

Liquipedia content is CC-BY-SA 3.0; pages that use it link back to it. Their rules for automated reading: a
descriptive User-Agent, gzip, and no more than one page every 2 seconds (we read one every 4)."""
import os
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from tracker import events, store

UA = "letsgrowesports-live/1.0 (https://live.letsgrowesports.com; live viewership tracker)"
EVERY = 6 * 3600
GAP = 4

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


def fetch_once(only=None) -> int:
    """Read every wiki's tournament list (one page every GAP seconds), or just the wikis in `only` (a game added to
    WIKIS is read at the next start, not up to 6 hours later). Keeps the last good list of a wiki that fails."""
    have = store.kv_get("lp_tours") or {}
    by_wiki = {}
    for t in have.get("tours", []):
        by_wiki.setdefault(t["wiki"], []).append(t)
    n = 0
    for wiki in (only or WIKIS):
        try:
            r = events._http.get(f"https://liquipedia.net/{wiki}/Liquipedia:Tournaments", params={"action": "raw"},
                                 headers={"User-Agent": UA, "Accept-Encoding": "gzip"}, timeout=20)
            if r.status_code == 200 and "*" in r.text:
                by_wiki[wiki] = parse(wiki, r.text)
                n += 1
                STATUS[wiki] = {"ts": int(time.time()), "tours": len(by_wiki[wiki])}
            else:
                print(f"Liquipedia {wiki}: HTTP {r.status_code}")
                STATUS[wiki] = {"ts": int(time.time()), "error": f"HTTP {r.status_code}", "bytes": len(r.text or "")}
        except Exception as e:
            print(f"Liquipedia {wiki}: {str(e)[:100]}")
            STATUS[wiki] = {"ts": int(time.time()), "error": str(e)[:100]}
        time.sleep(GAP)
    tours = [t for w in by_wiki.values() for t in w]
    if tours:
        store.kv_set("lp_tours", {"ts": have.get("ts") or time.time() if only else time.time(), "tours": tours})
        _CACHE["ts"] = 0
        try:
            from tracker import autoev
            autoev._LAST["ts"] = 0         # look for new tournaments to track on the next discovery poll
        except Exception:
            pass
        try:
            from tracker import scene
            scene.merge_aliases()          # readings filed under a league name move onto the edition on now
        except Exception as e:
            print(f"Tournament merge: {str(e)[:120]}")
    return n


def loop():
    time.sleep(20)
    tried, again = set(), {}
    while True:
        have = store.kv_get("lp_tours") or {}
        new = [w for w in WIKIS if w not in {t["wiki"] for t in have.get("tours") or []} and w not in tried]
        if time.time() - (have.get("ts") or 0) > EVERY - 60:
            fetch_once()
        elif new and have.get("tours"):
            tried.update(new)                 # once per start: a wiki that has no list stays quiet until the 6-hour read
            fetch_once(only=new)
        else:                                 # Liquipedia said 'too many requests' (29 Nov, after restarts): those wikis
            busy = [w for w, v in STATUS.items() if str(v.get("error", "")).startswith("HTTP 429")   # again after 30
                    and time.time() - v.get("ts", 0) > 1800 and again.get(w, 0) < 3]                 # min, 3 times at most
            if busy:
                for w in busy:
                    again[w] = again.get(w, 0) + 1
                fetch_once(only=busy)
        time.sleep(600)


_CACHE = {"ts": 0, "all": [], "active": []}


def _today():
    """Today in India (a function so tests can set the day)."""
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def tours() -> list:
    """Every tournament Liquipedia lists (upcoming, ongoing, recent), from the database, refreshed each minute."""
    if time.time() - _CACHE["ts"] > 60:
        with _LOCK:
            have = store.kv_get("lp_tours") or {}
            allt = [dict(t) for t in have.get("tours") or []]
            fix = _dates_by_hand()
            for t in allt:                 # dates Liquipedia's list leaves out, given by hand (tracker/live/tour_dates.json)
                if t.get("wiki") == "pubgmobile" and t.get("game") == "PUBG Mobile" and \
                        (_BGMI.search(t["name"]) or _BGMI.search(t.get("full") or "")):
                    t["game"] = "BGMI"         # read before a BGMI name was known (Battlin, 29 Nov)
                d = fix.get(t["name"]) or fix.get(t.get("page", ""))
                if d and not t.get("start"):
                    t["start"], t["end"] = d[0], (d[1] if len(d) > 1 else d[0])
            today = _today()
            act = []
            for t in allt:
                try:
                    s = datetime.fromisoformat(t["start"]).date() if t.get("start") else None
                    e = datetime.fromisoformat(t["end"]).date() if t.get("end") else s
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
    return g == t["game"].lower() or any(g == n or g.startswith(n) for n in names)


def start():
    threading.Thread(target=loop, daemon=True).start()
