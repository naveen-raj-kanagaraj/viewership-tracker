"""Tournament trackers made automatically from Liquipedia.

Every 6 hours (right after the Liquipedia tournament lists are read) the ongoing and upcoming tournaments are
looked at. The ones that matter here get their own tracker at /e/<key>/, the same as a hand-made one (PMGC, CEGC):
  - every Indian tournament, in any game (its page says India, or its name does), starting within 2 days or on now,
  - the world's in games played in India (BGMI, PUBG Mobile, Free Fire, PUBG), or
  - any other tournament Indian channels watched (5,000+ viewers at once in India in the last 3 days).
At most AUTO_IN_MAX Indian and AUTO_MAX other ones run at once, so the site's own scans never slow down.

Each tracker then follows the events.poll loop: off air it only checks the official channels (from the
tournament's Liquipedia page: its YouTube, Twitch and Kick links); once one goes live it searches YouTube, Kick
and Twitch (the game's categories) and the site-wide live scan for every other stream carrying it, and counts
all of them every 2 seconds. A tournament with no official channel listed is on air whenever the site's scan sees
streams of it. Streams belong to it when the site's tournament matcher (scene.tournament: its Liquipedia name,
short tag and series) names it in their title, so its numbers agree with its Esports category card.

Hand-made presets win: a tournament already tracked by one (same tag: 'PMGC 2026' -> pmgc) is skipped. The
trackers are kept in kv 'auto_presets' and merged into events.PRESETS at startup and after each check."""
import hashlib
import os
import re
import time
from datetime import date, timedelta

from tracker import events, store

AUTO_MAX = int(os.getenv("AUTO_EVENTS_MAX", "4"))
AUTO_IN_MAX = int(os.getenv("AUTO_EVENTS_IN_MAX", "12"))     # Indian events have their own places
AUTO_ON = os.getenv("AUTO_EVENTS", "1") == "1"
IN_PEAK = int(os.getenv("AUTO_EVENTS_IN_PEAK", "5000"))
GAMES = {"BGMI", "PUBG Mobile", "Free Fire", "PUBG: Battlegrounds"}
# Who counts as the official broadcast: the publisher's own channels, by name (owner, 28 Nov: Liquipedia's stream
# list also names co-streaming creators, e.g. RAADVAI YT, Jotinha, BAK for FFWS, and they were shown as official).
# Every other channel carrying it, Liquipedia-listed or not, is a watch party.
OFFICIAL_RX = {
    "Free Fire": r"\bgarena\b|^free ?fire ?esports|^free ?fire ?(india|official|nepal|malaysia|global|brasil|brazil|latam|"
                 r"middle east|bangladesh|mena|pakistan|indonesia|thailand|vietnam)\b|^ff ?esports\b",
    "PUBG Mobile": r"pubg ?mobile|\bkrafton\b|battlegrounds mobile india|^bgmi ?esports",
    "BGMI": r"pubg ?mobile|\bkrafton\b|battlegrounds mobile india|^bgmi ?esports",
    # PUBG's own channels in every language (owner, 3 Dec: PGC's Korean, Twitch, Brazilian, Turkish, Russian, CIS,
    # Taiwan and Japan broadcasts were counted as watch parties, so official read 23% of hours)
    "PUBG: Battlegrounds": r"^pubg[\s_:]*(esports|battlegrounds)|^pubg[\s_]*(cis|taiwan|tw|br|bra|brasil|japan|jp|kr|korea|thailand|"
                           r"th|vn|vietnam|tr|turkiye|türkiye|latam|na|eu|sea|apac|mena|ru|ua|id)\b|^배틀그라운드\s*(이|e)?스포츠|\bkrafton\b",
    "Valorant": r"^valorant|riot ?games|^vct\b",
    "League of Legends": r"lol ?esports|riot ?games|^(lck|lec|lcs|lpl)\b",
    "Mobile Legends": r"mobile legends|^mlbb|^mpl\b|moonton",
    "Counter-Strike 2": r"^(esl|blast|pgl|cct)\b|esports world cup",
    "Dota 2": r"^(esl|blast|pgl)\b|^dota ?2\b|esports world cup",
}
# Each region's YouTube, in its own words, so co-streamers in Brazil, Indonesia ... are found (owner, 28 Nov: "no
# Brazilian streamers, they are doing watch parties too")
WORLD = {
    "Free Fire": [("{s}", "BR"), ("{s} ao vivo", "BR"), ("mundial free fire", "BR"), ("{s}", "MX"), ("{s} en vivo", "MX"),
                  ("{s}", "ID"), ("nobar {s}", "ID"), ("{s}", "TH"), ("{s}", "VN"), ("{s}", "BD"), ("{s}", "PK"), ("{s}", "SA")],
    "PUBG Mobile": [("{s}", "ID"), ("nobar {s}", "ID"), ("{s}", "TR"), ("{s} izle", "TR"), ("{s}", "PK"), ("{s}", "TH"),
                    ("{s}", "MY"), ("{s}", "SA"), ("{s}", "BR"), ("{s}", "VN")],
    "_": [("{s}", "BR"), ("{s}", "ID"), ("{s}", "TR"), ("{s}", "MX"), ("{s}", "PH")],
}
CATS = {   # the game's category on Kick / Twitch (streams in it still need the tournament in their title)
    "BGMI": (["Battlegrounds Mobile India", "PUBG Mobile"], ["Battlegrounds Mobile India", "PUBG MOBILE"]),
    "PUBG Mobile": (["PUBG Mobile"], ["PUBG MOBILE"]),
    "Free Fire": (["Free Fire"], ["Garena Free Fire"]),
    "PUBG: Battlegrounds": (["PUBG: Battlegrounds"], ["PUBG: BATTLEGROUNDS"]),
    "Valorant": (["Valorant"], ["VALORANT"]),
    "Counter-Strike 2": (["Counter-Strike 2"], ["Counter-Strike"]),
    "Dota 2": (["Dota 2"], ["Dota 2"]),
    "League of Legends": (["League of Legends"], ["League of Legends"]),
    "Mobile Legends": (["Mobile Legends: Bang Bang"], ["Mobile Legends: Bang Bang"]),
    "Call of Duty": (["Call of Duty"], ["Call of Duty"]),
}
BASE = {k: v for k, v in events.PRESETS.items() if not v.get("lp")}   # the hand-made presets
_LAST = {"ts": 0}


def key_of(t: dict) -> str:
    sl = re.sub(r"[^a-z0-9]+", "-", t["name"].lower()).strip("-")[:12].strip("-")
    return f"lp-{sl}-{hashlib.md5(t['id'].encode()).hexdigest()[:4]}"


def load() -> dict:
    """Merge the stored automatic trackers into events.PRESETS (a new dict: readers never see it half-built)."""
    from tracker import liquipedia
    auto = store.kv_get("auto_presets") or {}
    for p in auto.values():
        p.pop("links", None)                    # made before 26 Nov carried a Liquipedia link
        if p.get("official_strict") and OFFICIAL_RX.get(p.get("game")):
            p["official_rx"] = OFFICIAL_RX[p["game"]]   # the current rule, not the one stored when it was made
        if p.get("game") == "PUBG Mobile" and liquipedia._BGMI.search(p.get("name") or ""):
            p["game"] = "BGMI"                  # an Indian event made before its name was known as BGMI (Battlin, 29 Nov):
            p["official_rx"] = OFFICIAL_RX["BGMI"]   # India's categories on Kick and Twitch too
            p["kick"] = dict(p.get("kick") or {}, category=CATS["BGMI"][0])
            p["twitch"] = dict(p.get("twitch") or {}, category=CATS["BGMI"][1])
    hand = {(v.get("lp_name") or "").lower() for v in BASE.values() if v.get("lp_name")}
    for p in auto.values():                     # a hand-made tracker follows this Liquipedia page (owner, 15 Dec: "why
        if (p.get("name") or "").lower() in hand and not p.get("hidden"):   # two?" GPA BGMI 2026 next to gpa)
            p.update(ended=True, hidden=True, dup_of_hand=True)
    events.PRESETS = {**auto, **BASE}
    return auto


def links(text: str) -> dict:
    """Official channels from a Liquipedia page's wikitext: |youtube= |twitch= |kick= (and youtube2=, twitch2= ...).
    Returns {'youtube': [UC id or @handle], 'twitch': [login], 'kick': [slug]}."""
    out = {"youtube": [], "twitch": [], "kick": []}
    for k, v in re.findall(r"^\s*\|\s*(youtube|twitch|kick)\d*\s*=\s*([^\n|}]+)", text or "", re.M | re.I):
        v = v.strip().strip("/")
        if not v:
            continue
        k = k.lower()
        if k == "youtube":
            m = re.search(r"(UC[\w-]{22})", v)
            h = m.group(1) if m else "@" + re.split(r"[/@]", v)[-1].strip()
            if len(h) > 1:
                out[k].append(h)
        else:
            x = re.split(r"/", v)[-1].strip().lower()
            if re.fullmatch(r"[a-z0-9_-]{2,40}", x):
                out[k].append(x)
    return {k: list(dict.fromkeys(v)) for k, v in out.items()}


def _page(t: dict) -> str:
    """The lines of the tournament's page a tracker needs (country, official channels), already read by
    liquipedia.read_info. Never a request of its own."""
    return ((store.kv_get("lp_info") or {}).get(t["id"]) or {}).get("text") or ""


def _known(t: dict) -> bool:
    return bool(t.get("hand") or t["id"] in (store.kv_get("lp_info") or {}))


def build(t: dict, page: str) -> dict:
    """A tracker preset for one Liquipedia tournament."""
    from tracker import scene
    name, game = t["name"], t["game"]
    if game == "PUBG Mobile" and re.search(r"\|\s*country\s*=\s*(India|IN)\b|\bBGMI\b|Battlegrounds Mobile India", page or "", re.I):
        game = "BGMI"                           # PUBG Mobile is banned in India: an Indian event on that wiki is BGMI
    tag = scene.tour_tag(name)
    short = next((nm for rx, nm, _ in scene._T_RX if rx.search(name)), None)
    off = links(page)
    k_cat, t_cat = CATS.get(game, ([], []))
    for p_ in ("youtube", "twitch"):
        off[p_] = list(dict.fromkeys((t.get(p_) or []) + off.get(p_, [])))
    has_off = any(off.values())
    q = [name, f"{short or name} live", f"{short or name} watch party", f"{short or name} watchparty"]
    if t.get("series") and t["series"].lower() != name.lower():
        q.append(t["series"])
    return {
        "name": name, "game": game, "auto": True, "lp": t["id"], "tour": name, "tag": tag,
        "start": t.get("start"), "end": t.get("end"),
        "official_channels": off["youtube"],
        "official": [o.lower() for o in off["youtube"] if o.startswith("UC")],
        "kick": {"official": off["kick"], "category": k_cat},
        "twitch": {"official": off["twitch"], "category": t_cat},
        "official_title": True, "scene_world": True,
        "official_rx": OFFICIAL_RX.get(game), "official_strict": bool(OFFICIAL_RX.get(game)),
        "world_queries": [(q.format(s=short or name), gl) for q, gl in WORLD.get(game, WORLD["_"])],
        "all_watch": has_off,                   # with an official broadcast every other stream is a co-stream
        "need_official": has_off,               # without one: on air whenever streams of it are live
        "match": [name.lower()], "queries": list(dict.fromkeys(q))[:6],
        "india": bool(t.get("india")) or game == "BGMI", "src": page or "",
        "ended": False, "v": 3,                 # no links out: everything stays on the site (owner)
    }


def _india_peaks() -> dict:
    t3 = time.time() - 3 * 86400
    try:
        from tracker import scene
        with store.reading():
            return {n: p for n, p in scene._db().execute(
                "SELECT tour, peak FROM sc_tour WHERE region='in' AND last_ts>=?", (t3,))}
    except Exception:
        return {}


# another country's own league (owner, 1 Dec: PGC 2026 ran untracked while 'PMCB PK 2026' held one of the four
# slots): skipped unless Indian channels watched it (IN_PEAK). India's own events and world finals go first.
FOREIGN_RX = re.compile(r"\b(PK|PAK|Pakistan|NP|Nepal|BD|Bangladesh|SL|Sri ?Lanka|ID|Indonesia|MY|Malaysia|SG|VN|Vietnam|TH|"
                        r"Thailand|PH|Philippines|KR|Korea|JP|Japan|CN|China|TW|Taiwan|MN|Mongolia|BR|Brazil|Brasil|LATAM|"
                        r"LAFF|NA|SA|EU|EMEA|MENA|ME|Arab|TR|Turkey|T[uü]rkiye|CIS|RU|Russia|KZ|UZ|Uzbekistan|IQ|Iraq|EG|Egypt)\b", re.I)
REGIONS = {"world", "international", "global", "asia", "south asia", "asia-pacific", "apac", "europe", "americas"}   # not one country
INDIA_RX = re.compile(r"\b(India|Indian|BGMI|BGIS|BMPS|BMIC|BMSD|Skyesports|Upthrust|Jio|Krafton India)\b", re.I)


def candidates(tours: list, today: date, peaks: dict) -> list:
    """Tournaments that should have a tracker now: India's own first, then world events, then the rest by India peak."""
    from tracker import scene
    taken = {scene.tour_tag(p.get("name") or k) for k, p in BASE.items()} | \
        {scene.tour_tag(p["lp_name"]) for p in BASE.values() if p.get("lp_name")}   # hand-made tracker of a Liquipedia page
    out = []
    for t in tours:
        if t.get("status") not in ("ongoing", "upcoming"):
            continue
        try:
            s = date.fromisoformat(t["start"]) if t.get("start") else None
            e = date.fromisoformat(t["end"]) if t.get("end") else s
        except ValueError:
            continue
        if not s or s > today + timedelta(days=2) or (e and e < today):
            continue
        pk = peaks.get(t["name"], 0)
        nm = f"{t.get('name', '')} {t.get('full', '')}"
        india = bool(t.get("india")) or t["game"] == "BGMI" or not t.get("country") and bool(INDIA_RX.search(nm))
        if not india and (t["game"] not in GAMES or t.get("hand")) and pk < IN_PEAK:   # added by hand: listed anyway, a tracker if India watches
            continue
        foreign = FOREIGN_RX.search(nm) or t.get("online") and t.get("country") and t["country"].strip().lower() not in REGIONS
        if not india and foreign and pk < IN_PEAK:
            continue                          # another country's league nobody in India watched
        if scene.tour_tag(t["name"]) in taken:
            continue                          # a hand-made tracker already follows it
        out.append((not india, -pk, t["game"] not in GAMES, t))
    out.sort(key=lambda x: x[:3])
    return [x[3] for x in out]


def sync(force: bool = False) -> dict:
    """Create trackers for new tournaments, finish the ones whose dates are over. Cheap: local data, plus one
    Liquipedia page per new tracker."""
    if not AUTO_ON:
        return {}
    from tracker import liquipedia
    if not force and time.time() - _LAST["ts"] < 6 * 3600:
        return {}
    _LAST["ts"] = time.time()
    auto = load()
    today = date.today()
    changed, made, done = False, [], []
    for k, p in auto.items():                 # over (a day of slack for late finals)
        try:
            over = p.get("end") and date.fromisoformat(p["end"]) < today - timedelta(days=1)
        except ValueError:
            over = False
        if over and not p.get("ended"):
            p["ended"] = True
            changed = True
            done.append(p["name"])
    pk_in = _india_peaks()
    for k, p in auto.items():                 # another country's league holding a slot (PMCB PK, 1 Dec): stopped
        nm = p.get("name") or ""
        if not p.get("ended") and not p.get("india") and FOREIGN_RX.search(nm) and not INDIA_RX.search(nm) and p.get("game") != "BGMI" \
                and pk_in.get(nm, 0) < IN_PEAK:
            p["ended"] = True
            changed = True
            done.append(nm)
    running = [k for k, p in auto.items() if not p.get("ended")]
    lp = {t["id"]: t for t in liquipedia.tours()}
    for k in running:                         # made by an older build, or its page now names other channels (a tracker
        p = auto[k]                           # is often made before the organiser's channel is on the page)
        t = lp.get(p.get("lp"))
        if t and (p.get("v") != 3 or _page(t) and _page(t) != p.get("src", "")):
            auto[k] = {**build(t, _page(t)), "start": t.get("start") or p.get("start"), "end": t.get("end") or p.get("end")}
            changed = True
    room = {True: AUTO_IN_MAX, False: AUTO_MAX}
    for k in running:
        room[bool(auto[k].get("india"))] -= 1
    for t in candidates(liquipedia.tours(), today, pk_in):
        k = key_of(t)
        india = bool(t.get("india")) or t["game"] == "BGMI"
        if k in auto or any(not p.get("ended") and p["name"].lower() == t["name"].lower() for p in auto.values()):
            continue                          # the same event, first kept by hand and then found on the list
        if room[india] <= 0 or not _known(t) and t["status"] == "upcoming":   # its page is read before it starts
            continue
        auto[k] = build(t, _page(t))
        running.append(k)
        room[india] -= 1
        made.append(t["name"])
        changed = True
    if changed:
        store.kv_set("auto_presets", auto)
        load()
        for k in [k for k in auto if auto[k]["name"] in made]:
            events.create(k)
    if made or done:
        print(f"Auto trackers: new {made or '-'}, finished {done or '-'}")
    return {"new": made, "finished": done, "running": running}
