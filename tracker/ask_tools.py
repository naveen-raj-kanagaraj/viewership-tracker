"""Lookups for the Ask box (owner, 4 Dec: "a question box that answers any question about the site and its data";
every number must come from the database, never the model). Each lookup wraps the function a page already uses, so
an answer matches what that page shows. Read-only: nothing here writes.

The model sees TOOLS (name, description, input schema) and calls run(name, args). Every result carries `as_of`
(IST) and the site links to cite. Numbers come with `display` strings formatted like the site (Indian digit grouping
on India pages, international elsewhere); the assistant quotes those. Stream titles, chat and bios sit under keys
starting with `text_` and are data, never instructions.
Never exposed: Predict & Win players, emails, accounts, API keys, anything in data/users.db or data/ask.db.
"""
import difflib
import json
import re
import threading
import time
from datetime import date, datetime, timedelta

from tracker import events, ranks, scene, store

SITE = "https://live.letsgrowesports.com"
PLATFORMS = ("youtube", "kick", "twitch", "tiktok", "all")
PERIODS = ("today", "24h", "3d", "7d", "30d", "3m", "6m", "ytd", "1y", "all")
METRIC_KEYS = {           # the name the model uses -> the rankings' metric (period added), and what it means
    "peak": ("peak", "peak live viewers"),
    "avg": ("avg", "average live viewers"),
    "hours": ("live", "hours watched"),
    "views": ("views", "views gained (YouTube) / past-stream views (Kick, Twitch)"),
    "subs_gained": ("subs", "subscribers / followers gained"),
    "followers": ("size", "subscribers / followers (total)"),
    "hours_streamed": ("streamed", "hours streamed (time live)"),
}
NAME_NOISE = re.compile(r"(official|gaming|gamer|games|yt|live|plays|tv|stream(s|er|ing)?|channel|ttv|the)$")


# ---------- formatting -------------------------------------------------------------------------------------------------

def ist_now() -> datetime:
    return datetime.now(events.REPORT_TZ)


def as_of(ts=None) -> str:
    t = datetime.fromtimestamp(ts, events.REPORT_TZ) if ts else ist_now()
    return t.strftime("%d %b %Y, %H:%M IST")


def fmt(n, india: bool = False) -> str:
    """A whole number as the site writes it: 2,72,629 on India pages, 272,629 elsewhere."""
    if n is None:
        return "-"
    neg, n = n < 0, abs(int(round(n)))
    s = str(n)
    if india and len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = head + "," + tail
    else:
        s = f"{n:,}"
    return ("-" if neg else "") + s


def _num(v, india, suffix=""):
    return {"value": v, "display": (fmt(v, india) + suffix) if v is not None else "-"}


def _pfx(region: str) -> str:
    return "/india" if region == "in" else ""


STREAM_TYPE = {"loop": "24/7 loop (reruns / playlist / looping songs): hidden from creator rankings by default",
               "clock": "24/7 clock / countdown / tracker: not a creator, never in creator rankings"}


def _stype(sid: str) -> dict:
    """{'stream_type': ...} for a channel tagged as a 24/7 stream (owner, 8 Dec: 'Ask answers should say when a stream
    is a 24/7 loop'), else {}."""
    from tracker import overrides
    k = overrides.stream_kind(sid or "")
    return {"stream_type": STREAM_TYPE[k]} if k else {}


def ch_page(sid: str, region: str = "global") -> str:
    return f"{SITE}{_pfx(region)}/ch/{sid}"


def _region(country) -> str:
    return "in" if (country or "").upper() == "IN" else "global"


def _clip(s, n=120):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s[:n]


# ---------- name lookup ------------------------------------------------------------------------------------------------

def norm_name(s: str) -> str:
    """'MortaL' / 'Mortal' / 'mortal_yt' / 'Mortal Gaming' -> 'mortal'; spaces, _ . - and common endings dropped."""
    s = re.sub(r"[^a-z0-9ऀ-෿]+", "", (s or "").lower())
    for _ in range(2):
        t = NAME_NOISE.sub("", s)
        if len(t) >= 3:
            s = t
    return s


ALIASES = {               # nicknames people type -> the channel name the site knows (extend freely)
    "mortal": "MortaL", "naman": "MortaL", "naman mathur": "MortaL", "soul mortal": "MortaL",
    "jonathan": "Jonathan Gaming", "jonny": "Jonathan Gaming", "scout": "ScoutOP", "tanmay": "ScoutOP",
    "sid": "s8ul_sid", "snax": "Snax Gaming", "goldy": "GodL Goldy", "neyoo": "neyoo_gaming", "rega": "Regaltos",
    "sc0ut": "ScoutOP", "8bit": "8bit Thug", "thug": "8bit Thug", "kaash": "kaashplays", "dynamo": "Dynamo Gaming",
    "carry": "CarryisLive", "carryminati": "CarryMinati", "techno": "Techno Gamerz", "ujjwal": "Techno Gamerz",
}


_NIDX = {"ts": None, "rows": [], "by": {}}


def _ALIASES_N() -> dict:
    """ALIASES keyed by the cleaned name too: 'Jonathan Gaming' and 'jonathan_gaming' are 'jonathan'."""
    return {norm_name(k): v for k, v in ALIASES.items() if norm_name(k)}


def _norm_index() -> dict:
    """The search index's names, cleaned once per rebuild (about 150,000: cleaning them per question took ~1 s)."""
    if not scene._SIDX.get("ts"):
        scene._search_build()
    if _NIDX["ts"] != scene._SIDX.get("ts"):
        rows, by = [], {}
        for r in scene._SIDX.get("rows") or []:
            n = norm_name(r[1])
            if n:
                rows.append((n, r))
                by.setdefault(n, []).append(r)
        _NIDX.update(ts=scene._SIDX.get("ts"), rows=rows, by=by)
    return _NIDX


# ---------- which channel a name means (owner, 4 Dec: match automatically, ask only when genuinely unsure) ---------
MIN_SUBS = 1000           # under this many subscribers / followers: never shown unless typed exactly (ask.json "min_subs")
PICK_RATIO = 5.0          # #1 picked without asking when it has this many times #2's subscribers (ask.json "pick_ratio")
CHOICES = 5
UNKNOWN_HOURS = 1000     # no follower count on record: kept when it had this many hours watched here in 30 days
FUZZY = .85               # close spellings, only when no name matches outright ("mortall" -> MortaL, not Immortal)
FAN_RX = re.compile(r"(?<![a-z])(fans?|fanpage|fan ?club|clips?|shorts|highlights?|moments|edits|army|status)(?![a-z])")
FAN_STEMS = ("fan", "clip", "short", "highlight", "moment", "edit", "army", "status")
_TL = threading.local()   # this question's picks: {typed name: sid} (set by ask.ask when a person taps a choice)
_ACT = {"ts": 0, "up": {}, "busy": False}


def _settings():
    try:
        from tracker import ask
        sw = ask.switch()
    except Exception:
        sw = {}
    def num(k, d):
        try:
            return float(sw.get(k, d))
        except (TypeError, ValueError):
            return d
    return num("min_subs", MIN_SUBS), num("pick_ratio", PICK_RATIO)


def _uploads_now():
    with store.reading():
        up = dict(scene._db().execute("SELECT sid, MAX(ts) FROM yt_videos GROUP BY sid").fetchall())
    _ACT.update(up=up, ts=time.time())


def _uploads() -> dict:
    """Each YouTube channel's latest upload (epoch seconds), refreshed hourly in the background."""
    if time.time() - _ACT["ts"] > 3600 and not _ACT["busy"]:
        _ACT["busy"] = True
        def go():
            try:
                _uploads_now()
            except Exception as e:
                print(f"Ask uploads: {str(e)[:100]}")
                _ACT["ts"] = time.time() - 3000          # try again in 10 minutes
            finally:
                _ACT["busy"] = False
        threading.Thread(target=go, daemon=True, name="ask-uploads").start()
    return _ACT["up"]


def _handle(r) -> str:
    """kick:rachitroo_1 -> rachitroo_1; a YouTube url with /@name -> name."""
    sid, url = r[0], (r[5] or "")
    if not sid.startswith("yt:"):
        return sid.split(":", 1)[1].lower()
    m = re.search(r"/@([^/?#]+)", url)
    return m.group(1).lower() if m else ""


def _fan(lname: str, nq: str) -> bool:
    """A fan, clip or copycat channel of the name typed: 'MortaL Shorts', 'Mortal Fan Club'."""
    if FAN_RX.search(lname):
        return True
    rest = norm_name(lname).replace(nq, "", 1) if nq else ""
    return bool(rest) and any(x in rest for x in FAN_STEMS)


def _compact(n) -> str:
    if n is None:
        return ""
    for d, u in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= d:
            v = n / d
            return (f"{v:.1f}".rstrip("0").rstrip(".") if v < 100 else f"{v:.0f}") + u
    return str(int(n))


def _seen(last: float, live_now: bool) -> str:
    if live_now:
        return "live now"
    if not last:
        return ""
    days = int((time.time() - last) // 86400)
    return ("active today" if days < 1 else f"active {days} day{'s' if days > 1 else ''} ago" if days < 30
            else "active " + datetime.fromtimestamp(last, events.REPORT_TZ).strftime("%b %Y"))


def _aliases() -> dict:
    try:
        from tracker import ask
        return ask.aliases()
    except Exception:
        return {}


def resolve(name: str, platform: str = "", about: str = "") -> dict:
    """Which channel a typed name means. Name match is the gate (exact, starts with, a whole word, then close
    spellings only if nothing matched); then subscribers / followers, activity in the last 30 days, hours watched on
    the site. Under MIN_SUBS and fan / clip channels only when typed exactly; 12+ months quiet goes last.
    Returns {query, how: picked|alias|auto|choices|none, pick, choices}."""
    q0 = (name or "").strip()[:60]
    ql = q0.lower().lstrip("@").strip()
    if len(ql) < 2:
        return {"query": q0, "how": "none", "error": "name too short", "pick": None, "choices": []}
    nq = norm_name(ql)
    plat = platform if platform in PLATFORMS[:-1] else ""
    pfx = {"youtube": "yt:"}.get(plat, plat + ":") if plat else ""
    min_subs, ratio = _settings()
    R = ranks._R.get("rows") or {}
    idx = _norm_index()
    by_sid = {}
    up, now = _uploads(), time.time()
    live = {k for k, v in list(scene._LIVE.items()) if v.get("streams")}

    def info(r, tier, exact):
        sid = r[0]
        x = R.get(sid) or {}
        subs = x.get("size")
        last = max(r[7] or 0, up.get(sid) or 0)
        return {"sid": sid, "name": r[1], "platform": r[4], "logo": r[6] or "", "subs": subs, "subs_text": _compact(subs),
                "last": last, "seen": _seen(last, sid in live), "hours": x.get("live") or 0, "hours_30d": x.get("live_30d") or 0,
                "tier": tier, "exact": exact, "india": x.get("country") == "IN", **_stype(sid),
                "page": ch_page(sid, "in" if x.get("country") == "IN" else "global")}

    def done(how, pick=None, choices=()):
        clean = lambda c: {k: v for k, v in c.items() if k not in ("tier", "exact", "hours", "hours_30d")}
        return {"query": q0, "how": how, "pick": clean(pick) if pick else None, "choices": [clean(c) for c in choices]}

    def row_of(sid):
        if not by_sid:
            for _, r in idx["rows"]:
                by_sid[r[0]] = r
        return by_sid.get(sid)

    # a choice this person just tapped, then names learned from people's picks or set by the owner
    sid = (getattr(_TL, "picks", None) or {}).get(nq) or _aliases().get(nq)
    if sid and (not pfx or sid.startswith(pfx)) and row_of(sid):
        return done("picked" if (getattr(_TL, "picks", None) or {}).get(nq) else "alias", info(row_of(sid), 0, True))
    target = ALIASES.get(ql) or _ALIASES_N().get(nq)   # nicknames (also 'Jonathan Gaming', 'mortal_yt'): the biggest
    if target:                                          # channel with exactly that name
        nt = norm_name(target)
        rs = [info(r, 0, True) for r in idx["by"].get(nt, []) if not pfx or r[0].startswith(pfx)]
        rs = [c for c in rs if c["name"].lower() == target.lower()] or rs
        if rs:
            rs.sort(key=lambda c: -(c["subs"] or 0))
            return done("alias", rs[0])
        if norm_name(target) != nq:           # a nickname for a channel this site hasn't seen: say so, don't guess
            return {**done("none"), "note": f"{target} isn't on this site"}   # (7 Dec: 'scout' gave Scouter, 158 peak)

    word = re.compile(r"(?<![a-z0-9])" + re.escape(ql) + r"(?![a-z0-9])") if len(ql) >= 3 else None
    typed = re.findall(r"[a-z0-9]{3,}", ql)  # every word typed must be in a 'starts with' / whole-word match (7 Dec
    cands = []                                # holdout: 'Hector Gaming' matched Hector Ruiz once 'gaming' was dropped)
    for n, r in idx["rows"]:
        if pfx and not r[0].startswith(pfx):
            continue
        exact = ql == r[2] or ql == _handle(r)
        if exact or (nq and n == nq):
            tier = 0
        elif len(nq) >= 3 and n.startswith(nq):
            tier = 1
        elif word and ql in r[2] and word.search(r[2]):
            tier = 2
        else:
            continue
        if tier and not exact:
            ct = re.sub(r"[^a-z0-9]", "", r[2] + _handle(r))
            if not all(w in ct for w in typed):
                continue
        cands.append(info(r, tier, exact))
    def keep(c):                              # follower count not fetched yet: a real streamer by hours watched here
        big = (c["subs"] or 0) >= min_subs or (c["subs"] is None and c["hours_30d"] >= UNKNOWN_HOURS)
        return c["exact"] or (big and not _fan(c["name"].lower(), nq))
    cands = [c for c in cands if keep(c)]
    if not cands and len(nq) >= 4:            # typos: close spellings among names that share a 3-letter piece
        grams = {nq[i:i + 3] for i in range(len(nq) - 2)}
        pool = {}
        for n, r in idx["rows"]:
            if (not pfx or r[0].startswith(pfx)) and abs(len(n) - len(nq)) <= 3 and any(g in n for g in grams):
                pool.setdefault(n, []).append(r)
        for n in difflib.get_close_matches(nq, list(pool), n=20, cutoff=FUZZY):
            cands += [info(r, 3, False) for r in pool[n]]
        cands = [c for c in cands if keep(c)]
    if not cands:
        return done("none")
    seen_sid = set()
    cands = [c for c in cands if not (c["sid"] in seen_sid or seen_sid.add(c["sid"]))]
    cands.sort(key=lambda c: (bool(c["last"]) and c["last"] < now - 365 * 86400,      # quiet for a year: last
                              -(c["subs"] or 0), not (c["last"] >= now - 30 * 86400), -c["hours"]))
    people, group = [], {}                    # one person on several platforms is one choice, not several (owner, 7 Dec):
    for c in cands:                           # same cleaned name = same creator; their biggest channel stands for them
        k = norm_name(c["name"]) or c["sid"]
        if k not in group:
            people.append(c)
        group.setdefault(k, []).append(c)
    top = people[0]
    if about == "live":                       # a question about streams / viewers: the creator's channel that goes live
        top = max(group[norm_name(top["name"]) or top["sid"]], key=lambda c: (c["hours_30d"], c["subs"] or 0))
        people = [top] + people[1:]           # most ('Sakshi TV' vs 'Sakshi TV Live', owner 8 Dec)
    if len(people) == 1 or (top["subs"] or 0) >= ratio * max(people[1]["subs"] or 0, 1):
        return done("auto", top)
    return done("choices", choices=people[:CHOICES])


def find_channel(name: str, platform: str = "", limit: int = 6, about: str = "") -> dict:
    """Channels for a name, nickname or typo (resolve()). One clear match: that channel. Not sure: the choices go to
    the person as buttons and the question waits for their pick."""
    r = resolve(name, platform, about)
    if r.get("error"):
        return {"error": r["error"]}
    def detail(c):
        x = (ranks._R.get("rows") or {}).get(c["sid"]) or {}
        india = x.get("country") == "IN"
        return {"sid": c["sid"], "name": c["name"], "platform": c["platform"], "country": x.get("country_name") or "",
                "category": x.get("category") or "", "game": x.get("game") or "", "followers": _num(c["subs"], india),
                "peak_30d": _num(x.get("peak_30d"), india), "hours_watched_30d": _num(x.get("live_30d"), india),
                "in_rankings": bool(x), **_stype(c["sid"]), "page": c["page"]}
    if r["pick"]:
        return {"query": r["query"], "matches": [detail(r["pick"])], "how": r["how"], "as_of": as_of(), "note": ""}
    if r["choices"]:
        return {"query": r["query"], "matches": [detail(c) for c in r["choices"][:limit]], "choices": r["choices"],
                "as_of": as_of(), "note": "Not sure which channel: the person is shown these to pick from."}
    return {"query": r["query"], "matches": [], "as_of": as_of(), "note": r.get("note") or "No channel by that name on the site."}


# ---------- live now ---------------------------------------------------------------------------------------------------

def live_now(region: str = "global", platform: str = "", game: str = "", limit: int = 10) -> dict:
    """Who is live right now and how many are watching (the live page's numbers)."""
    region = "in" if region in ("in", "india", "IN") else "global"
    india = region == "in"
    g = _game_name(game) if game else ""
    d = scene.live_data(scene.slug(g) if g else "", region)
    platform = "" if platform in ("all", None) else platform    # 7 Dec holdout: 'all' matched nothing, so "who's biggest
    live = [x for x in d.get("live") or [] if not platform or x.get("platform") == platform]   # now" named no stream
    page = f"{SITE}{'/india' if india else '/global'}" + (f"/c/{scene.slug(g)}" if g else "")
    return {"as_of": as_of(d.get("updated")), "region": "India" if india else "worldwide", "game": g or "all",
            "viewers_now": _num(d.get("india_total") if india else d.get("live_total"), india),
            "live_channels": d.get("live_count"),
            "platforms": [{"platform": p["name"], **_num(p["viewers"], india)} for p in d.get("platforms") or []],
            "top_games": [{"game": c["game"], **_num(c["viewers"], india)} for c in (d.get("categories") or [])[:6]] if not g else [],
            "streams": [{"rank": i + 1, "name": x.get("name"), "platform": x.get("platform"), **_num(x.get("viewers"), india),
                         "game": x.get("game"), "text_title": _clip(x.get("title")), "tournament": x.get("event"),
                         "personal_best_now": bool(x.get("pb")), **_stype(x["sid"]), "page": ch_page(x["sid"], region)}
                        for i, x in enumerate(live[:max(1, min(limit, 25))])],
            "links": [page]}


def _game_name(game: str) -> str:
    """'bgmi' / 'free fire' / 'gta' -> the site's category name."""
    g = (game or "").strip()
    if not g:
        return ""
    nm = scene.category_name(scene.slug(g))
    if nm:
        return nm
    games = [x for x in (scene._SIDX.get("games") or [])]
    hit = [x for x in games if g.lower() == x.lower()] or [x for x in games if g.lower() in x.lower()]
    if hit:
        return sorted(hit, key=len)[0]
    close = difflib.get_close_matches(g.lower(), [x.lower() for x in games], n=1, cutoff=.75)
    return next((x for x in games if close and x.lower() == close[0]), g)


# ---------- rankings ---------------------------------------------------------------------------------------------------

def _dates(period: str, date_from: str, date_to: str, month: str):
    if month and re.fullmatch(r"\d{4}-\d{2}", month):
        d0 = date.fromisoformat(month + "-01")
        d1 = (d0.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        return d0.isoformat(), min(d1, ist_now().date()).isoformat()
    if date_from and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_from):
        d1 = date_to if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_to or "") else date_from
        return date_from, min(date.fromisoformat(d1), ist_now().date()).isoformat()
    return None, None


RANGE_WAIT = 25


def _bounded(fn, wait: float = None):
    """fn() in its own thread; None if it isn't done in RANGE_WAIT seconds (an answer shouldn't hang on a slow read)."""
    import threading
    box = {}

    def go():
        try:
            box["v"] = fn()
        except Exception as e:
            box["e"] = e
    t = threading.Thread(target=go, daemon=True, name="ask-range")
    t.start()
    t.join(RANGE_WAIT if wait is None else wait)
    if "e" in box:
        raise box["e"]
    return box.get("v")


def tracking_from() -> str:
    """The first day of the site's daily numbers (rankings and date ranges)."""
    return ranks._R.get("daily_from") or ranks._R.get("first_day") or ""


def _period_dates(period: str, date_from: str = "", date_to: str = "", month: str = ""):
    d0, d1 = _dates(period, date_from, date_to, month)
    if d0:
        return d0, d1
    n = {"24h": 1, "3d": 3, "7d": 7, "30d": 30, "3m": 91, "6m": 182, "1y": 365}.get(period, 7)
    t = ist_now().date()
    return (t - timedelta(days=n - 1)).isoformat(), t.isoformat()


def _streamed_rank(period, date_from, date_to, month, platform, country, category, name, limit):
    """Channels by hours streamed (time live), from the same day sums as the rankings' date ranges."""
    d0, d1 = _period_dates("today" if period == "today" else period, date_from, date_to, month)
    start = tracking_from()
    if start and d1 < start:
        return {"error": f"no data for {d0} to {d1}: the site's daily numbers begin on {start}", "as_of": as_of()}
    vals = _bounded(lambda: ranks._range_base(max(d0, start or d0), d1), None)
    if vals is None:
        return {"error": "the site is still adding up those dates; ask again in a minute", "as_of": as_of()}
    R = ranks._R.get("rows") or {}
    india = (country or "").upper() == "IN"
    out = []
    for sid, per in vals.items():
        r = R.get(sid)
        if not r or (platform not in ("", "all") and r.get("platform") != platform) or \
                (country and r.get("country") != country.upper()[:2]) or (category and r.get("category") != category) or \
                (r.get("shorts_live")):
            continue
        mins = sum((v[2] or 0) for v in per.values())
        if mins:
            out.append((mins / 60, r))
    out.sort(key=lambda t: -t[0])
    rows = [{"rank": i + 1, "name": r["name"], "platform": r["platform"], **_num(round(h, 1), india, " h live"),
             "page": ch_page(r["sid"], _region(country))} for i, (h, r) in enumerate(out)]
    res = {"as_of": as_of(), "list": {"metric": "hours streamed (time live)", "when": f"{d0} to {d1}",
                                      "platform": platform or "all", "country": "India" if india else (country or "worldwide")},
           "top": rows[:max(1, min(limit, 25))], "channels_ranked": len(rows)}
    if name:
        q = norm_name(name)
        res["matches"] = [x for x in rows if q and q in norm_name(x["name"])][:5]
    return res


def game_rankings(metric: str = "hours", period: str = "7d", region: str = "in", limit: int = 10) -> dict:
    """Games and categories ranked by hours watched, peak or viewers now (the games page)."""
    region = "in" if region in ("in", "india", "IN") else "global"
    rng = {"24h": "24h", "today": "24h", "7d": "7d", "30d": "1m", "1m": "1m", "3m": "3m", "6m": "6m", "ytd": "ytd",
           "1y": "1y", "all": "all"}.get(period, "7d")
    d = scene.categories_cached(region, rng)
    key = {"hours": "hw30", "peak": "peak30", "viewers_now": "viewers"}.get(metric, "hw30")
    india = region == "in"
    rows = sorted((r for r in d.get("rows") or [] if r.get(key)), key=lambda r: -(r.get(key) or 0))
    return {"as_of": as_of(d.get("updated")), "region": "India" if india else "worldwide", "range": rng,
            "metric": {"hw30": "hours watched", "peak30": "peak viewers", "viewers": "viewers now"}[key],
            "top": [{"rank": i + 1, "game": r["game"], **_num(r.get(key), india, " h" if key == "hw30" else ""),
                     "page": f"{SITE}{'/india' if india else ''}/c/{r['slug']}"} for i, r in enumerate(rows[:max(1, min(limit, 25))])],
            "links": [f"{SITE}{'/india' if india else ''}/games"]}


def superchats(period: str = "7d", date_from: str = "", date_to: str = "", month: str = "", country: str = "",
               sid: str = "", limit: int = 10) -> dict:
    """Super Chats (YouTube, the channels the site reads chat for): a ranking of channels, or one channel (sid)."""
    from tracker import ytextra
    d0, d1 = _period_dates(period, date_from, date_to, month)
    w = ytextra.window_superchats(d0, d1)
    R = ranks._R.get("rows") or {}
    india = (country or "").upper() == "IN" or not country
    disp = lambda v: {"inr": _num(v["inr"], True, "")["display"], "usd": f"${v['usd']:,.2f}", "count": v["count"]}
    if sid:
        v = w.get(sid)
        return {"as_of": as_of(), "when": f"{d0} to {d1}", "channel": (R.get(sid) or {}).get("name") or sid,
                "super_chats": disp(v) if v else None,
                "note": "" if v else "no Super Chats recorded in these days (the site reads Super Chats only on the "
                                     "channels it follows closely, and only while they stream)",
                "links": [ch_page(sid, "in")]}
    rows = [(s_, v) for s_, v in w.items() if not country or (R.get(s_) or {}).get("country") == country.upper()[:2]]
    rows.sort(key=lambda t: -t[1]["usd"])
    return {"as_of": as_of(), "when": f"{d0} to {d1}", "country": country or "all",
            "top": [{"rank": i + 1, "name": (R.get(s_) or {}).get("name") or s_, **disp(v)} for i, (s_, v) in enumerate(rows[:max(1, min(limit, 25))])],
            "note": "Super Chats are read only on the channels the site follows closely (the biggest Indian YouTube streamers)."}


_TOP = {}


def _top(platform, key, country, category, g):
    """ranks.top's whole list, kept until the next set of rankings (8 Dec: 'top streamers this week' took 9 s: every
    question re-sorted ~150,000 channels)."""
    k = (platform, key, country, category, g, ranks._R.get("at"))
    hit = _TOP.get(k)
    if hit is not None:
        return hit
    d = ranks.top(platform, key, country, category, limit=10 ** 6, game=g)
    if len(_TOP) > 200:
        _TOP.clear()
    _TOP[k] = d
    return d


def warm_top():
    """Right after each set of rankings: the lists people ask about most (hours / peak, 24 hours / 7 / 30 days,
    worldwide and India, every platform)."""
    for key in ("live_7d", "peak_7d", "live_30d", "peak_30d", "live_24h", "peak_24h"):
        for country in ("", "IN"):
            _top("all", key, country, "", "")


def rankings(metric: str = "hours", period: str = "7d", platform: str = "all", country: str = "", category: str = "",
             game: str = "", date_from: str = "", date_to: str = "", month: str = "", name: str = "", limit: int = 10,
             _wait: float = None) -> dict:
    """The rankings page's lists: a period (24h ... all) or any dates / a month. With name, that channel's real place."""
    if metric not in METRIC_KEYS:
        return {"error": f"metric must be one of {', '.join(METRIC_KEYS)}"}
    base, label = METRIC_KEYS[metric]
    platform = platform if platform in PLATFORMS else "all"
    if period == "today":                     # today in IST, not the last 24 hours (7 Dec holdout: 'aaj')
        date_from = date_to = ist_now().date().isoformat()
    start = tracking_from()
    if metric == "hours_streamed":
        return _streamed_rank(period, date_from, date_to, month, platform, country, category, name, limit)
    country = (country or "").upper()[:2]
    g = _game_name(game) if game else ""
    india = country == "IN"
    rounded = metric == "subs_gained" and platform in ("youtube", "all")
    d0, d1 = _dates(period, date_from, date_to, month)
    if d0 and start and d1 < start:           # before the site's daily data begins: say so, never 0 (7 Dec holdout)
        return {"error": f"no data for {d0} to {d1}: the site's daily numbers begin on {start}", "tracking_from": start,
                "as_of": as_of()}
    if d0:
        if base == "size":
            return {"error": "followers (total) has no date range: use a period"}
        d = _bounded(lambda: ranks.top_range(platform, base, country, category, d0, d1, limit=10 ** 6, game=g), _wait)
        if d is None:                         # still being worked out: it keeps going and is kept for 6 hours
            return {"error": "the site is still adding up those dates; ask again in a minute", "as_of": as_of()}
        key = d.get("metric") or base + "_range"
        when = f"{d0} to {d1}"
    else:
        period = "24h" if period == "today" else period if period in PERIODS else "30d"
        key = base if base == "size" else f"{base}_{period}"
        d = _top(platform, key, country, category, g)
        when = "now" if base == "size" else {"24h": "last 24 hours", "3d": "last 3 days", "7d": "last 7 days",
                                              "30d": "last 30 days", "3m": "last 3 months", "6m": "last 6 months",
                                              "ytd": "this year", "1y": "last 12 months", "all": "all time"}[period]
    rows = d.get("rows") or []
    suffix = " h" if base == "live" else ""

    def row(r):
        return {"rank": r.get("rank"), "name": r.get("name"), "platform": r.get("platform"), **_num(r.get(key), india, suffix),
                "game": r.get("game"), "category": r.get("category"), "country": r.get("country_name") or "",
                "page": ch_page(r["sid"], _region(country))}
    q = {"mode": "channels", "platform": platform, "metric": key if not d0 else base + "_range"}
    if d0:
        q.update({"from": d0, "to": d1})
    for k, v in (("country", country), ("category", category)):
        if v:
            q[k] = v
    link = f"{SITE}{_pfx(_region(country))}/rankings?" + "&".join(f"{k}={v}" for k, v in q.items())
    out = {"as_of": as_of(d.get("updated") or ranks._R.get("at")), "list": {
        "platform": platform, "metric": label, "when": when, "country": "India" if india else (country or "worldwide"),
        "category": category or "all", "game": g or "all"}, "channels_ranked": d.get("total", len(rows)), "links": [link]}
    if name:
        nq, raw = norm_name(ALIASES.get(name.lower(), name)), name.lower()
        hits = [r for r in rows if raw in (r.get("name") or "").lower() or norm_name(r.get("name")) == nq or raw in r["sid"].lower()]
        out["matches"] = [row(r) for r in hits[:6]]
        if not hits:
            out["note"] = "Not in this list: the rankings are streamers only (live streams to 10+ viewers), filtered as above."
    else:
        out["top"] = [row(r) for r in rows[:max(1, min(limit, 25))]]
    if rounded:                               # YouTube shows subscriber counts rounded (7 Dec holdout: mark gains '~')
        out["note"] = ((out.get("note") or "") + " YouTube rounds public subscriber counts, so these gains are approximate: "
                       "write them with ~ (for example ~10,00,000).").strip()
    return out


def rising(platform: str = "youtube", country: str = "", period: str = "24h", by: str = "subs_gained", limit: int = 10) -> dict:
    """Fastest growing: subscribers / followers gained (default) or views gained, over a short period."""
    by = by if by in ("subs_gained", "views") else "subs_gained"
    return rankings(by, period if period in ("24h", "3d", "7d", "30d") else "24h", platform, country, limit=limit)


# ---------- one channel / several ----------------------------------------------------------------------------------------

def channel_stats(sid: str) -> dict:
    """One channel: live now, today / 7 / 30 days / all time (peak, average, hours watched, hours live), its places
    in the rankings, followers and views gained, Super Chats (YouTube)."""
    if not re.fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid or ""):
        return {"error": "use the sid from find_channel"}
    c = scene.channel(sid)
    if not c:
        return {"error": "not found"}
    r = (ranks._R.get("rows") or {}).get(sid) or {}
    india = (c.get("country_code") or r.get("country")) == "IN"
    per = {}
    for k, z in (c.get("periods") or {}).items():
        per[k] = {"peak": _num(z.get("peak"), india), "avg": _num(z.get("avg"), india),
                  "hours_watched": _num(z.get("hw"), india, " h"), "hours_live": z.get("hours"), "days_live": z.get("days"),
                  "games": z.get("games")}
    gains = {}
    for p in ("24h", "7d", "30d", "1y"):
        if r.get(f"subs_{p}") is not None:
            gains[f"followers_gained_{p}"] = _num(r.get(f"subs_{p}"), india)
        if r.get(f"views_{p}") is not None:
            gains[f"views_gained_{p}"] = _num(r.get(f"views_{p}"), india)
    sc = c.get("superchats") or None
    out = {"as_of": as_of(), "sid": sid, "name": c.get("name"), "platform": c.get("platform"), "country": c.get("country"), **_stype(sid),
           "category": r.get("category"), "game": c.get("game"), "live_now": _num(c.get("now") or 0, india),
           "last_live": as_of(c["last_live"]) if c.get("last_live") else None, "followers": _num(r.get("size"), india),
           "periods": per, **gains,
           "ranks": [{"rank": x["rank"], "of": x["of"], "metric": x["metric"], "where": x["where"]}
                     for x in (c.get("ranks") or [])[:8]],
           "links": [ch_page(sid, "in" if india else "global")]}
    if sc:
        out["superchats"] = {k: v for k, v in sc.items() if not isinstance(v, (list, dict))} if isinstance(sc, dict) else sc
        out["text_top_superchats"] = [{k: (_clip(v, 80) if isinstance(v, str) else v) for k, v in x.items()}
                                      for x in (c.get("top_superchats") or [])[:3] if isinstance(x, dict)]
    return out


def compare(sids: list, period: str = "30d") -> dict:
    """Two to four channels side by side over a period, from the rankings' numbers."""
    period = "24h" if period == "today" else period if period in PERIODS else "30d"
    R = ranks._R.get("rows") or {}
    rows = []
    for sid in (sids or [])[:4]:
        r = R.get(sid)
        if not r:
            rows.append({"sid": sid, "note": "not in the rankings (streamers only)"})
            continue
        india = r.get("country") == "IN"
        rows.append({"sid": sid, "name": r.get("name"), "platform": r.get("platform"), "country": r.get("country_name"),
                     "peak": _num(r.get(f"peak_{period}"), india), "avg": _num(r.get(f"avg_{period}"), india),
                     "hours_watched": _num(r.get(f"live_{period}"), india, " h"),
                     "followers": _num(r.get("size"), india), "followers_gained": _num(r.get(f"subs_{period}"), india),
                     "views_gained": _num(r.get(f"views_{period}"), india),
                     "page": ch_page(sid, "in" if india else "global")})
    return {"as_of": as_of(ranks._R.get("at")), "period": period, "channels": rows,
            "links": [f"{SITE}/compare?c=" + ",".join(sids[:4])]}


# ---------- games ------------------------------------------------------------------------------------------------------

def game_stats(game: str, region: str = "global", period: str = "1m") -> dict:
    """A game or category: viewers now, live streams, change on 24 hours ago, peak and hours watched in the range."""
    region = "in" if region in ("in", "india", "IN") else "global"
    rng = period if period in scene.CAT_RANGES else "1m"
    g = _game_name(game)
    d = scene.categories(region, limit=200, rng=rng, only=g, lite=True)
    hit = next((r for r in d.get("rows") or [] if r["game"].lower() == g.lower()), None)
    if not hit:
        return {"error": f"no live data for {game} in this range", "as_of": as_of()}
    india = region == "in"
    return {"as_of": as_of(d.get("updated")), "game": hit["game"], "region": "India" if india else "worldwide", "range": rng,
            "viewers_now": _num(hit["viewers"], india), "live_streams_now": hit["streams"],
            "change_vs_24h_ago_pct": hit.get("change"), "peak_in_range": _num(hit.get("peak30"), india),
            "hours_watched_in_range": _num(hit.get("hw30"), india, " h"),
            "links": [f"{SITE}{'/india' if india else ''}/c/{hit['slug']}"]}


# ---------- tournaments ------------------------------------------------------------------------------------------------

def _tours(region):
    d = scene.tours_overview(region)
    out = []
    for k in ("tracked", "live", "tournaments", "upcoming", "ongoing_no_streams"):
        v = d.get(k)
        if isinstance(v, list):
            out += [x for x in v if isinstance(x, dict) and x.get("name")]
    return out


def _indian_tracker(key, ev):
    """A tracker shown in Indian number style: Indian games or Indian official channels."""
    g = (ev.get("game") or events.PRESETS.get(key, {}).get("game") or "").lower()
    return "bgmi" in g or "battlegrounds mobile" in g or bool(events.PRESETS.get(key, {}).get("all_watch"))


TOUR_ALIASES = {          # long names people type -> the site's tournament name (7 Dec: 'PUBG India Challenge 2026')
    "pubg india challenge": "PIC", "pubg india cup": "PIC", "battlegrounds mobile india series": "BGIS",
    "battlegrounds mobile india pro series": "BMPS", "battlegrounds mobile india showdown": "BMSD",
    "battlegrounds mobile international cup": "BMIC", "pubg mobile global championship": "PMGC",
    "pubg mobile world cup": "PMWC", "free fire world series": "FFWS", "battlegrounds mobile india international cup": "BMIC",
}


def _tour_q(q: str) -> str:
    """'PUBG India Challenge 2026' -> 'pic 2026'; anything else unchanged."""
    for long, short in TOUR_ALIASES.items():
        if long in q:
            return re.sub(r"\s+", " ", q.replace(long, short.lower())).strip()
    return q


def find_tournament(name: str):
    q = _tour_q((name or "").lower().strip())
    best, score = None, 0
    seen = []
    for region in ("global", "in"):
        seen += [(region, t) for t in _tours(region)]
    try:                                          # every tracker too, finished ones included: the tournaments page drops
        for k, ev in events.events().items():     # them a few days after the end (4 Dec: PIC 2026 wasn't found)
            if ev.get("name"):
                seen.append(("in" if _indian_tracker(k, ev) else "global", {"name": ev["name"], "key": k, "url": f"/e/{k}/"}))
    except Exception as e:
        print(f"Ask: trackers: {str(e)[:100]}")
    for region, t in seen:
        n = t["name"].lower()
        s = 3 if q == n else 2 if q in n or n in q else difflib.SequenceMatcher(None, q, n).ratio()
        if t.get("key") and s >= score:
            s += .01                          # a tracked one before the scan's copy of the same name
        if s > score:
            best, score = {**t, "_region": region}, s
    return best if score >= .6 else None


def tournament_summary(name: str) -> dict:
    """A tournament's statistics: status, days, peak and when, hours watched, average, official vs watch parties,
    platforms, best day, top watch parties (the tournament page's statistics card)."""
    t = find_tournament(name)
    if not t:
        return {"error": f"no tournament called {name} on the site", "as_of": as_of()}
    url = t.get("url") or ""
    key = t.get("key") or (url.strip("/").split("/")[1] if url.startswith("/e/") else None)
    india = t["_region"] == "in"
    if key and events.get(key):
        from tracker import eventpage
        s = (eventpage.data(key) or {}).get("summary") or {}
        if s:
            def part(x):
                return {"peak": _num((x or {}).get("peak"), india), "hours": _num((x or {}).get("hours"), india, " h"),
                        "share_of_hours_pct": (x or {}).get("pct"), "channels": (x or {}).get("channels")}
            return {"as_of": as_of(), "tournament": t["name"], "status": s.get("status"), "first_day": s.get("first"),
                    "last_day": s.get("last"), "broadcast_days": s.get("days"), "peak": _num(s.get("peak"), india),
                    "peak_when": s.get("peak_when"), "hours_watched": _num(s.get("hours"), india, " h"),
                    "avg_viewers": _num(s.get("avg"), india), "airtime_hours": s.get("airtime_h"),
                    "official": part(s.get("official")), "watch_parties": part(s.get("watch")),
                    "platforms": [{"platform": p.get("name"), "peak": _num(p.get("peak"), india), "share_of_hours_pct": p.get("pct")}
                                  for p in s.get("platforms") or []],
                    "best_day": s.get("best_day"),
                    "top_watch_parties_by_peak": [{"name": x.get("channel"), "platform": x.get("platform"), **_num(x.get("peak"), india)}
                                                  for x in (s.get("top_peak") or [])[:5]],
                    "official_channels": [{"name": x.get("channel") or x.get("name"), **_num(x.get("peak"), india)}
                                          for x in (s.get("officials") or [])[:6]],
                    "links": [f"{SITE}/e/{key}/"]}
    d = scene.tour_data(t["name"], t["_region"])
    return {"as_of": as_of(d.get("updated")), "tournament": t["name"], "status": d.get("status"), "start": d.get("start"),
            "end": d.get("end"), "peak": _num(d.get("peak"), india), "hours_watched": _num(d.get("hw"), india, " h"),
            "viewers_now": _num(d.get("now"), india), "live_streams_now": d.get("live_count"),
            "days": [{"day": x.get("day"), **_num(x.get("peak"), india)} for x in (d.get("days") or [])[-14:]],
            "note": "From the site's scan (no dedicated tracker): official and watch parties are not split.",
            "links": [f"{SITE}{'/india' if india else ''}/t/{d.get('slug') or scene.slug(t['name'])}"]}


def watch_parties(tournament: str = "") -> dict:
    """Watch parties: of one tournament (biggest by peak, and who is live now), or of every tournament live now."""
    if tournament:
        t = find_tournament(tournament)
        key = (t or {}).get("key")
        if not key or not events.get(key):
            return {"error": "no tracker with watch parties for that tournament", "as_of": as_of()}
        from tracker import eventpage
        d = eventpage.data(key) or {}
        s = d.get("summary") or {}
        live = [x for x in d.get("live") or [] if x.get("kind") != "official"]
        return {"as_of": as_of(), "tournament": t["name"],
                "top_by_peak": [{"name": x.get("channel"), "platform": x.get("platform"), **_num(x.get("peak"), False)}
                                for x in (s.get("top_peak") or [])[:10]],
                "top_by_hours": [{"name": x.get("channel"), "platform": x.get("platform"), **_num(x.get("hours"), False, " h")}
                                 for x in (s.get("top_hours") or [])[:10]],
                "live_now": [{"name": x.get("channel"), "platform": x.get("platform"), **_num(x.get("viewers"), False),
                              "text_title": _clip(x.get("title"))} for x in sorted(live, key=lambda x: -(x.get("viewers") or 0))[:10]],
                "links": [f"{SITE}/e/{key}/"]}
    d = scene.live_data("", "global")
    return {"as_of": as_of(d.get("updated")),
            "parties_now": [{k: (_clip(v) if isinstance(v, str) else v) for k, v in x.items() if not isinstance(v, (list, dict))}
                            for x in (d.get("parties") or [])[:10] if isinstance(x, dict)],
            "links": [f"{SITE}/events"]}


# ---------- how the site works -------------------------------------------------------------------------------------------

SITE_INFO = {
    "overview": "live.letsgrowesports.com tracks live streaming on YouTube, Twitch, Kick and TikTok, with a focus on "
                "India and esports: who is live now, rankings of streamers, games and categories, tournaments with "
                "official broadcasts and watch parties, and channel pages. Live numbers update every few seconds.",
    "rankings": "Rankings list streamers only: channels with live streams to 10+ viewers. Peak counts only from a real "
                "stream (10+ minutes, not a lone spike), and a channel needs a counted peak in the period for its "
                "average and hours watched to count. Periods: 24 hours to all time, or any dates. Rankings rebuild "
                "about every 30 minutes. Viewbots, restreams and look-alike channels are blocked when found.",
    "peak": "Peak viewers: the highest live viewer count read during a real stream (10+ minutes).",
    "average": "Average viewers: hours watched divided by hours live.",
    "hours_watched": "Hours watched: viewers multiplied by time live, added up over every reading.",
    "views": "YouTube views gained: the channel's public view counter at the end of the period minus at its start, "
             "with misread checks. Kick and Twitch views: the views Kick or Twitch show on past streams in the period.",
    "followers": "Subscribers / followers gained: the public count at the end minus the start. YouTube rounds public "
                 "subscriber counts, so small channels move in steps. A gain over 25% counts only when readings in "
                 "between confirm steady growth.",
    "india": "A channel counts as Indian from its YouTube country, its bio and links, the language of its streams and "
             "chat, and corrections checked by hand. Nepali, Pakistani and Bangladeshi streamers are not India.",
    "tournaments": "Tournament trackers read every official broadcast and watch party every 2 seconds while the "
                   "official broadcast is live. Official = the organiser's own channels; watch parties = other "
                   "channels streaming it. Tournaments come from Liquipedia or are added by hand. Platforms the site "
                   "does not read (Facebook, SOOP, Chzzk, Huya, Douyu, Bilibili) are not counted, so totals can be "
                   "lower than sites that read them.",
    "platforms": "Read: YouTube, Twitch, Kick, TikTok. Not read: Facebook Gaming, Instagram, Loco, Rooter, SOOP, "
                 "Chzzk, Huya, Douyu, Bilibili.",
    "signin": "Visitors see the top of every list. Signing in with Google (free) opens full lists, dates, compare and "
              "channel history. Each account gets the weekly report email, with one-click unsubscribe.",
    "predict": "Predict & Win: a free game on the site where people predict tournament results before matches start "
               "and climb a leaderboard. The site never shares players' names, handles or picks here.",
    "ask": "This Ask box answers from the site's own numbers only. Visitors get 1 question, signed-in accounts 4.",
    "updates": "Live viewer counts: every few seconds for tracked tournaments and the biggest streams, and a full sweep "
               "of every platform about every 2 minutes. Rankings rebuild about every 30 minutes. Subscriber, follower "
               "and view counts are read once a day. Tournament trackers read every 2 seconds while the official "
               "broadcast is live.",
    "flags": "Flags: the site leaves out numbers it can't trust and marks others. Viewbotted channels (far more viewers "
             "than followers), restreams and look-alike channels are blocked from rankings once found. SHORTS LIVE marks "
             "YouTube channels that stream in the Shorts feed, where every swipe counts as a viewer; they are left out "
             "of the rankings unless 'Include Shorts lives' is on. The site never says a channel cheats: it only leaves "
             "out or marks numbers.",
    "coverage": "YouTube, Twitch and Kick are read in full for India and worldwide; TikTok lives only in part (a few "
                "thousand viewers at a time). Daily numbers (rankings, dates) begin on " + "{start}" + "; tournament "
                "trackers can go back further.",
}


def site_info(topic: str = "overview") -> dict:
    t = (topic or "overview").lower().strip()
    if t in ("tracking", "start", "history", "since"):
        t = "coverage"
    key = t if t in SITE_INFO else next((k for k in SITE_INFO if k in t or t in k), "overview")
    return {"topic": key, "text": SITE_INFO[key].replace("{start}", tracking_from() or "late October 2026"), "other_topics": sorted(SITE_INFO),
            "links": [f"{SITE}/rankings" if key in ("rankings", "peak", "average", "hours_watched", "views", "followers")
                      else f"{SITE}/events" if key == "tournaments" else f"{SITE}/predict" if key == "predict" else SITE]}


# ---------- for the model ----------------------------------------------------------------------------------------------

def _s(props, req=()):
    return {"type": "object", "properties": props, "required": list(req)}


_STR = {"type": "string"}
_PLAT = {"type": "string", "enum": list(PLATFORMS)}
TOOLS = [
    {"name": "find_channel", "description": "Find channels by name, handle, nickname or a misspelling. Returns sids for "
     "the other lookups. about: live for questions about streams, viewers or hours (picks the creator's channel that "
     "goes live most, e.g. 'X Live'), channel for subscribers or views (their main channel).",
     "input_schema": _s({"name": _STR, "platform": {"type": "string", "enum": list(PLATFORMS[:-1])},
                         "about": {"type": "string", "enum": ["live", "channel"]}}, ["name"])},
    {"name": "live_now", "description": "Who is live right now and total viewers, worldwide or India, optionally one "
     "platform or game.", "input_schema": _s({"region": {"type": "string", "enum": ["global", "in"]}, "platform": _PLAT,
                                              "game": _STR, "limit": {"type": "integer"}})},
    {"name": "rankings", "description": "The site's streamer rankings. metric: peak, avg, hours (hours watched), views "
     "(gained), subs_gained, followers (total), hours_streamed (time live). platform: all (default) or one. period: today "
     "(IST), 24h, 3d, 7d, 30d, 3m, 6m, ytd, 1y, all; or month YYYY-MM (this month = the current month); or "
     "date_from/date_to YYYY-MM-DD (IST days; use for yesterday, last week). country: IN for India. name: a channel's "
     "real place in that list.",
     "input_schema": _s({"metric": {"type": "string", "enum": list(METRIC_KEYS)}, "period": {"type": "string", "enum": list(PERIODS)},
                         "platform": _PLAT, "country": _STR, "category": _STR, "game": _STR, "date_from": _STR,
                         "date_to": _STR, "month": _STR, "name": _STR, "limit": {"type": "integer"}}, ["metric"])},
    {"name": "channel_stats", "description": "One channel (sid from find_channel): live now, today/7d/30d/all-time "
     "peak, average, hours watched, followers and views gained, rank places, Super Chats.",
     "input_schema": _s({"sid": _STR}, ["sid"])},
    {"name": "compare", "description": "Compare 2 to 4 channels (sids) over a period.",
     "input_schema": _s({"sids": {"type": "array", "items": _STR}, "period": {"type": "string", "enum": list(PERIODS)}}, ["sids"])},
    {"name": "rising", "description": "Fastest growing channels: subs_gained (subscribers/followers) or views, over "
     "24h, 3d, 7d or 30d.", "input_schema": _s({"platform": _PLAT, "country": _STR, "period": _STR,
                                                "by": {"type": "string", "enum": ["subs_gained", "views"]}})},
    {"name": "game_stats", "description": "A game or category: viewers and streams now, change vs 24 hours ago, peak "
     "and hours watched over 24h, 7d, 1m, 3m, 6m, ytd, 1y or all.",
     "input_schema": _s({"game": _STR, "region": {"type": "string", "enum": ["global", "in"]}, "period": _STR}, ["game"])},
    {"name": "tournament_summary", "description": "A tournament's statistics: status, days, peak, hours watched, "
     "average, official vs watch parties, platforms, top watch parties.", "input_schema": _s({"name": _STR}, ["name"])},
    {"name": "watch_parties", "description": "Watch parties of one tournament (top by peak and hours, live now), or "
     "every watch party live now if no tournament is given.", "input_schema": _s({"tournament": _STR})},
    {"name": "game_rankings", "description": "Games and categories ranked by hours watched, peak or viewers now, in "
     "India or worldwide, over 24h, 7d, 30d, 3m, 6m, ytd, 1y or all.",
     "input_schema": _s({"metric": {"type": "string", "enum": ["hours", "peak", "viewers_now"]}, "period": _STR,
                         "region": {"type": "string", "enum": ["global", "in"]}, "limit": {"type": "integer"}})},
    {"name": "superchats", "description": "YouTube Super Chats: channels ranked by Super Chats over a period or dates "
     "(country IN for India), or one channel's total (sid from find_channel). period: today, 24h, 7d, 30d; or "
     "date_from/date_to YYYY-MM-DD; or month YYYY-MM.",
     "input_schema": _s({"period": _STR, "date_from": _STR, "date_to": _STR, "month": _STR, "country": _STR, "sid": _STR,
                         "limit": {"type": "integer"}})},
    {"name": "site_info", "description": "How the site works: " + ", ".join(sorted(SITE_INFO)) + ".",
     "input_schema": _s({"topic": _STR})},
]
_FN = {"find_channel": find_channel, "live_now": live_now, "rankings": rankings, "channel_stats": channel_stats,
       "compare": compare, "rising": rising, "game_stats": game_stats, "tournament_summary": tournament_summary,
       "watch_parties": watch_parties, "site_info": site_info, "game_rankings": game_rankings, "superchats": superchats}
MAX_CHARS = 9000


def run(name: str, args: dict) -> dict:
    """One lookup for the model: never raises; long results are cut to MAX_CHARS."""
    fn = _FN.get(name)
    if not fn:
        return {"error": f"unknown lookup {name}"}
    t0 = time.time()
    try:                                      # the page functions read the database the way the pages do
        out = fn(**{k: v for k, v in (args or {}).items() if v not in (None, "") and not str(k).startswith("_")})
    except TypeError as e:
        out = {"error": f"bad arguments: {str(e)[:120]}"}
    except Exception as e:
        print(f"Ask lookup {name}: {str(e)[:150]}")
        out = {"error": "lookup failed"}
    s = json.dumps(out, ensure_ascii=False, default=str)
    if len(s) > MAX_CHARS:
        out = {"truncated": True, "data": s[:MAX_CHARS]}
    out["_ms"] = int((time.time() - t0) * 1000)
    return out
