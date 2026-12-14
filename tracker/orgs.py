"""Tournament organisers and official esports channels (owner, 14 Dec: "nodwin gaming, skyesports, upthrust esports,
jioblast are some of the main tournament organizers, along with official games esports channels ... they run multiple
games, multiple languages and multiple streams and i dont want anything to be left out. and dont show the detailed
data to everyone"). Owner only: /admin/tools/orgs.

- Each organiser = every channel whose name carries its words (any platform), plus channels the owner adds, minus the
  ones he removes (kv orgs). Refreshed every 15 minutes.
- Nothing left out: organiser YouTube channels go first on the scan's watch list (their feeds read every 4 minutes),
  and the spare YouTube quota (owner: "we have more than 5 lakh units unused per day") runs API searches for live
  streams of EVERY kind (all categories, worldwide and 30 countries in turn, plus organisers and tournaments by name),
  paced to use 75% of the day's quota; live ones join the scan (api_merge). Not only gaming: the site serves all.
- Language of every YouTube stream (all categories): the API's audio / default language (videos.list, 1 unit per 50) in yt_lang,
  else the title's script or words.
- Combined concurrent viewers of each organiser's streams, every scan (org_ticks): its real peak across languages.
- report(): every stream in a period (YouTube per stream; Kick / Twitch / TikTok per day), by channel, game,
  language, platform and tournament.
"""
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta

from tracker import store, events

DEFAULT = {
    "nodwin": {"name": "NODWIN Gaming", "words": ["nodwin"]},
    "skyesports": {"name": "Skyesports", "words": ["skyesports", "sky esports"]},
    "upthrust": {"name": "Upthrust Esports", "words": ["upthrust"]},
    "jioblast": {"name": "JioBLAST", "words": ["jioblast", "jio blast"]},
    "official": {"name": "Official game esports channels",
                 "words": ["bgmi esports", "battlegrounds mobile india", "krafton india esports", "pubg mobile esports",
                           "free fire india official", "free fire esports", "valorant esports"]},
}
KV = "orgs"
SEARCH_MIN_SEC = int(os.getenv("YT_SEARCH_MIN_SEC", "180"))   # API searches at most every 3 min ...
SEARCH_SHARE = float(os.getenv("ORG_SEARCH_SHARE", ".75"))    # ... paced so they use up to 75% of the day's quota by
                                                              # midnight Pacific (live counts stop at 80%: always room)
# Owner, 14 Dec: "this is for all youtube channels not just gaming and esports ... the site serves everyone, i want to
# check everything and every channel". Every sweep: the 150 most watched live streams worldwide and the 100 in India,
# any category; then the next ROT_N (category, country) pairs in turn (every YouTube category x 30 countries, all
# covered every few hours); then organisers and tournaments on now, by name.
FIXED = [("", {}, 3), ("", {"regionCode": "IN"}, 2)]
CATS = ["20", "17", "10", "24", "25", "22", "23", "27", "26", "28", "1", "2", "15", "19", "29"]   # every YouTube category
REGIONS = ["IN", "US", "BR", "ID", "PH", "MX", "GB", "PK", "BD", "TR", "VN", "TH", "KR", "JP", "SA", "EG", "DE", "FR",
           "RU", "ES", "AR", "NG", "IT", "CO", "MY", "CA", "AU", "NP", "PE", "CL"]
ROT = [(c, r) for r in REGIONS for c in CATS]
ROT_N = int(os.getenv("YT_SEARCH_ROT", "10"))
NAMED = ["NODWIN", "Skyesports", "Upthrust", "JioBLAST", "BGMI", "Free Fire"]
_CH = {"at": 0, "m": {}}           # org -> set of sids
_API = {}                          # vid -> {"vid","channel_id","channel","title","viewers","ts"} live from API search
_ST = {"search_at": 0, "search_n": 0, "search_units": 0, "lang_at": 0, "lang_n": 0, "err": ""}
_lock = threading.Lock()


def _db():
    c = store.main()
    if not getattr(_db, "ok", False):
        with store._lock:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS yt_lang (vid TEXT PRIMARY KEY, sid TEXT, lang TEXT, audio TEXT, ts INTEGER);
            CREATE TABLE IF NOT EXISTS org_ticks (org TEXT, ts INTEGER, viewers INTEGER, streams INTEGER, detail TEXT,
                PRIMARY KEY (org, ts));
            """)
            c.commit()
        _db.ok = True
    return c


# ---------------- organisers and their channels ----------------
def orgs() -> dict:
    """{key: {name, words, add, remove}}: the defaults with the owner's changes."""
    a = store.kv_get(KV) or {}
    out = {k: {**v, "add": [], "remove": []} for k, v in DEFAULT.items()}
    for k, v in a.items():
        if v.get("deleted"):
            out.pop(k, None)
            continue
        o = out.setdefault(k, {"name": v.get("name") or k, "words": [], "add": [], "remove": []})
        for f in ("name", "words", "add", "remove"):
            if v.get(f) is not None:
                o[f] = v[f]
    return out


def save(key: str, **kw) -> dict:
    a = store.kv_get(KV) or {}
    x = a.get(key) or {}
    x.update({k: v for k, v in kw.items() if v is not None})
    a[key] = x
    store.kv_set(KV, a)
    o = orgs().get(key)
    if o:                                       # adds / removes show at once; the name search runs behind
        _CH["m"][key] = (set(_CH["m"].get(key, set())) | set(o.get("add") or [])) - set(o.get("remove") or [])
    threading.Thread(target=refresh_channels, daemon=True).start()
    return x


def _find(words: list) -> set:
    if not words:
        return set()
    from tracker import scene
    q = " OR ".join("lower(name) LIKE ?" for _ in words)
    with store.reading():
        return {r[0] for r in scene._db().execute(f"SELECT sid FROM sc_channels WHERE {q}", [f"%{w.lower()}%" for w in words])}


def refresh_channels():
    """One pass over the channel names for every organiser's words (a full read of ~1M names: hourly, own thread)."""
    from tracker import scene
    os_ = orgs()
    words = sorted({w.lower() for o in os_.values() for w in o.get("words") or []})
    hits = {}
    if words:
        rx = re.compile("|".join(re.escape(w) for w in words))
        q = " OR ".join("lower(name) LIKE ?" for _ in words)
        with store.reading():
            for sid, name in scene._db().execute(f"SELECT sid, name FROM sc_channels WHERE {q}", [f"%{w}%" for w in words]):
                hits[sid] = (name or "").lower()
    m = {}
    for k, o in os_.items():
        ws = [w.lower() for w in o.get("words") or []]
        found = {sid for sid, n in hits.items() if any(w in n for w in ws)}
        m[k] = (found | set(o.get("add") or [])) - set(o.get("remove") or [])
    _CH.update(at=time.time(), m=m)
    _ST["channels_at"] = time.time()
    return m


def channels(key: str = None):
    if not _CH["m"] and not _CH["at"]:
        try:
            refresh_channels()
        except Exception as e:
            print(f"Orgs channels: {str(e)[:120]}")
    return _CH["m"].get(key, set()) if key else _CH["m"]


def yt_ids() -> list:
    """Organiser YouTube channel ids, for the front of the scan's watch list (what is known now: never a lookup)."""
    return [s[3:] for m in list(_CH["m"].values()) for s in m if s.startswith("yt:UC")]


# ---------------- language ----------------
_SCRIPTS = [("hi", r"[ऀ-ॿ]"), ("bn", r"[ঀ-৿]"), ("ta", r"[஀-௿]"), ("te", r"[ఀ-౿]"),
            ("kn", r"[ಀ-೿]"), ("ml", r"[ഀ-ൿ]"), ("gu", r"[઀-૿]"), ("pa", r"[਀-੿]"),
            ("ar", r"[؀-ۿ]"), ("th", r"[฀-๿]"), ("ko", r"[가-힯]"), ("ja", r"[぀-ヿ]"),
            ("zh", r"[一-鿿]"), ("ru", r"[Ѐ-ӿ]")]
_WORDS = [("hi", r"\bhindi\b"), ("en", r"\benglish\b|\beng\b"), ("ta", r"\btamil\b"), ("te", r"\btelugu\b"), ("bn", r"\bbangla\b|\bbengali\b"),
          ("mr", r"\bmarathi\b"), ("kn", r"\bkannada\b"), ("ml", r"\bmalayalam\b"), ("gu", r"\bgujarati\b"), ("pa", r"\bpunjabi\b"),
          ("ur", r"\burdu\b"), ("ne", r"\bnepali\b"), ("id", r"\bindonesia\b|\bbahasa\b"), ("tr", r"\bt[uü]rk[cç]e\b"), ("pt", r"\bportugu[eê]s\b"),
          ("es", r"\bespa[ñn]ol\b"), ("ar", r"\barabic\b"), ("th", r"\bthai\b"), ("vi", r"\bti[eế]ng vi[eệ]t\b|\bvietnam")]
NAMES = {"hi": "Hindi", "en": "English", "ta": "Tamil", "te": "Telugu", "bn": "Bengali", "mr": "Marathi", "kn": "Kannada",
         "ml": "Malayalam", "gu": "Gujarati", "pa": "Punjabi", "ur": "Urdu", "ne": "Nepali", "id": "Indonesian", "tr": "Turkish",
         "pt": "Portuguese", "es": "Spanish", "ar": "Arabic", "th": "Thai", "vi": "Vietnamese", "ko": "Korean", "ja": "Japanese",
         "zh": "Chinese", "ru": "Russian", "": "Unknown"}


def lang_of(title: str = "", api: str = "") -> str:
    """Two-letter language: the title's words or script first (organisers set one default language for every channel
    stream, but name the language in the title: 'Hindi', 'Tamil' ...), then YouTube's audio language."""
    t = title or ""
    for code, rx in _WORDS:
        if re.search(rx, t, re.I):
            return code
    for code, rx in _SCRIPTS:
        if re.search(rx, t):
            return code
    a = (api or "").split("-")[0].lower()
    return "" if a in ("zxx", "und", "") else a


def _store_lang(items: list):
    """videos.list items (snippet) -> yt_lang."""
    rows = []
    for it in items:
        sn = it.get("snippet") or {}
        api = sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or ""
        rows.append((it["id"], "yt:" + (sn.get("channelId") or ""), lang_of(sn.get("title") or "", api), api, int(time.time())))
    if rows:
        c = _db()
        with store._lock:
            c.executemany("INSERT OR REPLACE INTO yt_lang VALUES (?,?,?,?,?)", rows)
            c.commit()


def _videos(vids: list, parts="snippet,liveStreamingDetails") -> list:
    key = os.getenv("YOUTUBE_API_KEY")
    out = []
    for i in range(0, len(vids), 50):
        r = events._http.get("https://www.googleapis.com/youtube/v3/videos", timeout=12,
                             params={"part": parts, "id": ",".join(vids[i:i + 50]), "key": key})
        if r.status_code != 200:
            _ST["err"] = f"videos HTTP {r.status_code}"
            break
        out += r.json().get("items") or []
    return out


def lang_backfill(limit: int = 6000) -> int:
    """Languages for recent YouTube streams that have none yet (biggest first), then every organiser stream."""
    if not os.getenv("YOUTUBE_API_KEY") or not events.yt_quota_left(.9):
        return 0
    from tracker import scene
    _db()
    cut = int(time.time()) - 3 * 86400
    with store.reading():
        c = scene._db()
        vids = [r[0] for r in c.execute("""SELECT v.vid FROM sc_vstreams v LEFT JOIN yt_lang l ON l.vid=v.vid
                                           WHERE v.first_ts>? AND l.vid IS NULL ORDER BY v.peak DESC LIMIT ?""", (cut, limit))]
        osids = sorted(s for m in channels().values() for s in m if s.startswith("yt:"))
        for i in range(0, len(osids), 400):
            q = ",".join("?" * len(osids[i:i + 400]))
            vids += [r[0] for r in c.execute(f"""SELECT v.vid FROM sc_vstreams v LEFT JOIN yt_lang l ON l.vid=v.vid
                                                 WHERE v.sid IN ({q}) AND l.vid IS NULL LIMIT 2000""", osids[i:i + 400])]
    vids = list(dict.fromkeys(v for v in vids if len(v) == 11))
    if not vids:
        return 0
    items = _videos(vids, "snippet")
    _store_lang(items)
    _ST.update(lang_at=time.time(), lang_n=_ST["lang_n"] + len(items))
    return len(items)


# ---------------- finding every live stream with the spare quota ----------------
def _queries() -> list:
    qs = list(FIXED)
    i = _ST.get("rot", 0)
    for k in range(ROT_N):
        c, r = ROT[(i + k) % len(ROT)]
        qs.append(("", {"videoCategoryId": c, "regionCode": r}, 1))
    _ST["rot"] = (i + ROT_N) % len(ROT)
    names = list(NAMED)
    try:                                       # tournaments on now, any game, by name
        from tracker import liquipedia
        names += [t["name"] for t in liquipedia.active() if t.get("name")][:8]
    except Exception:
        pass
    k = _ST.get("named", 0)                    # a few names a sweep, in turn
    for j in range(4):
        if names:
            qs.append((names[(k + j) % len(names)], {}, 1))
    _ST["named"] = (k + 4) % max(len(names), 1)
    return qs


SEARCH_PER_DAY = int(os.getenv("YT_SEARCH_PER_DAY", "0"))   # Google's 'Search Queries per day' limit, when known


def _pt_midnight_s() -> float:
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    return (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1) - now).total_seconds()


def _next_wait(cost: int) -> float:
    """Seconds to the next sweep so the searches spread their share of the quota over what is left of the YouTube
    day (it resets at midnight Pacific)."""
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    left_s = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1) - now).total_seconds()
    d = now.strftime("%Y-%m-%d")
    used = events._YTQ["n"] if events._YTQ["day"] == d else (store.kv_get("ytq") or {}).get(d, 0)
    budget = SEARCH_SHARE * events.YT_QUOTA - used
    if budget <= cost:
        return max(SEARCH_MIN_SEC, left_s + 60)
    return max(SEARCH_MIN_SEC, min(1800, left_s / (budget / cost)))


def api_search_once() -> int:
    key = os.getenv("YOUTUBE_API_KEY")
    _ST["search_at"] = time.time()
    if not key or not events.yt_quota_left(SEARCH_SHARE):
        _ST["next_at"] = time.time() + 600
        return 0
    found, units = {}, 0
    qs = _queries()
    stop = False
    for q, extra, pages in qs:
        if stop:
            break
        tok = None
        for _ in range(pages):
            p = {"part": "snippet", "eventType": "live", "type": "video", "maxResults": 50, "order": "viewCount", "key": key, **extra}
            if q:
                p["q"] = q
            if tok:
                p["pageToken"] = tok
            try:
                r = events._http.get("https://www.googleapis.com/youtube/v3/search", params=p, timeout=12)
            except Exception as e:
                _ST["err"] = f"search: {str(e)[:80]}"
                break
            units += 100
            if r.status_code != 200:
                try:
                    msg = (r.json().get("error") or {}).get("message") or r.text
                except Exception:
                    msg = r.text
                _ST["err"] = f"search HTTP {r.status_code}: {re.sub(r'<[^>]+>', '', msg)[:300]}"
                if r.status_code in (403, 429):        # quota: stop this sweep and wait (a minute limit: 5 min; the
                    _ST["blocked_until"] = time.time() + (300 if "minute" in msg.lower() else   # daily search limit:
                                                          _pt_midnight_s() + 120 if "per day" in msg.lower() else 3600)   # the new day
                    _ST["blocks"] = _ST.get("blocks", 0) + 1
                    stop = True
                break
            j = r.json()
            for it in j.get("items") or []:
                vid = (it.get("id") or {}).get("videoId")
                sn = it.get("snippet") or {}
                if vid:
                    found[vid] = {"vid": vid, "channel_id": sn.get("channelId"), "channel": sn.get("channelTitle") or "",
                                  "title": sn.get("title") or ""}
            tok = j.get("nextPageToken")
            if not tok:
                break
    if found:
        items = _videos(list(found))
        _store_lang(items)
        now = time.time()
        with _lock:
            for it in items:
                ls = it.get("liveStreamingDetails") or {}
                if ls.get("actualStartTime") and not ls.get("actualEndTime"):
                    _API[it["id"]] = {**found.get(it["id"], {}), "viewers": int(ls.get("concurrentViewers") or 0), "ts": now}
            for v in [v for v, x in _API.items() if now - x["ts"] > 2400]:
                _API.pop(v, None)
    _ST.update(search_n=len(found), search_units=_ST["search_units"] + units, search_live=len(_API))
    _ST["next_at"] = max(time.time() + _next_wait(max(units, 100)), _ST.get("blocked_until", 0))
    return len(found)


def api_merge(found: dict, add) -> int:
    """Live streams the API searches found join the scan (scene passes its _yt_add)."""
    now, n = time.time(), 0
    with _lock:
        live = [dict(x) for x in _API.values() if now - x["ts"] < 2400 and x.get("channel_id")]
    for x in live:
        sid = "yt:" + x["channel_id"]
        if sid in found and x["vid"] in (found[sid].get("streams") or {}):
            continue
        add(found, x)
        n += 1
    return n


# ---------------- combined viewers per organiser, every scan ----------------
def tick(rows: list, now: float):
    m = dict(_CH["m"])                         # the scan never waits for a channel lookup
    if not m:
        return
    out = []
    for k, sids in m.items():
        rs = [x for x in rows if x["sid"] in sids]
        if not rs:
            continue
        det = {"g": {}, "p": {}}
        for x in rs:
            det["g"][x.get("game") or "Other"] = det["g"].get(x.get("game") or "Other", 0) + x["viewers"]
            det["p"][x["platform"]] = det["p"].get(x["platform"], 0) + x["viewers"]
        out.append((k, int(now), sum(x["viewers"] for x in rs), sum(len(x.get("streams") or {1: 1}) for x in rs),
                    json.dumps(det, separators=(",", ":"))))
    if out:
        c = _db()
        with store._lock:
            c.executemany("INSERT OR REPLACE INTO org_ticks VALUES (?,?,?,?,?)", out)
            c.commit()


# ---------------- report ----------------
def report(key: str, d0: str, d1: str) -> dict:
    """Every stream of the organiser's channels between IST days d0 and d1 (inclusive)."""
    from tracker import scene
    o = orgs().get(key)
    if not o:
        return {}
    _db()
    sids = sorted(channels(key))
    t0 = datetime.strptime(d0, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp()
    t1 = datetime.strptime(d1, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp() + 86400
    streams, chans = [], {}
    with store.reading():
        c = scene._db()
        for i in range(0, len(sids), 400):
            part = sids[i:i + 400]
            q = ",".join("?" * len(part))
            for r in c.execute(f"SELECT sid, name, platform, url, logo FROM sc_channels WHERE sid IN ({q})", part):
                chans[r[0]] = {"sid": r[0], "name": r[1] or r[0], "platform": r[2], "url": r[3], "logo": r[4]}
            ys = [s for s in part if s.startswith("yt:")]
            if ys:
                q = ",".join("?" * len(ys))
                for r in c.execute(f"""SELECT v.vid, v.sid, v.first_ts, v.last_ts, v.peak, v.hw, y.title, l.lang, l.audio, k.game
                                       FROM sc_vstreams v LEFT JOIN yt_videos y ON y.vid=v.vid LEFT JOIN yt_lang l ON l.vid=v.vid
                                       LEFT JOIN yt_card k ON k.vid=v.vid
                                       WHERE v.sid IN ({q}) AND v.first_ts>=? AND v.first_ts<?""", ys + [t0, t1]):
                    title = r[6] or ""
                    streams.append({"id": r[0], "sid": r[1], "platform": "youtube", "start": r[2], "end": r[3], "peak": r[4] or 0,
                                    "hours": round(r[5] or 0), "title": title, "lang": r[7] if r[7] is not None else lang_of(title, ""),
                                    "game": r[9] or "", "url": f"https://youtu.be/{r[0]}"})
            os_ = [s for s in part if not s.startswith("yt:")]
            if os_:
                q = ",".join("?" * len(os_))
                for r in c.execute(f"""SELECT day, sid, game, peak, peak_at, mins, hw FROM sc_daily WHERE sid IN ({q}) AND day>=? AND day<=?""",
                                   os_ + [d0, d1]):
                    st = datetime.strptime(r[0], "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp()
                    ch = chans.get(r[1]) or {}
                    streams.append({"id": f"{r[1]}@{r[0]}", "sid": r[1], "platform": ch.get("platform") or r[1].split(":")[0],
                                    "start": st, "end": st + (r[5] or 0) * 60, "peak": r[3] or 0, "hours": round(r[6] or 0),
                                    "title": "", "lang": "", "game": r[2] or "", "url": ch.get("url") or "", "per_day": True})
        for x in streams:
            if not x["game"]:
                g = c.execute("SELECT game FROM sc_daily WHERE sid=? AND day=? ORDER BY hw DESC LIMIT 1",
                              (x["sid"], datetime.fromtimestamp(x["start"], events.REPORT_TZ).strftime("%Y-%m-%d"))).fetchone()
                x["game"] = g[0] if g else ""
        ticks = [tuple(r) for r in c.execute("SELECT ts, viewers, streams FROM org_ticks WHERE org=? AND ts>=? AND ts<? ORDER BY ts", (key, t0, t1))]
    for x in streams:
        x["channel"] = (chans.get(x["sid"]) or {}).get("name") or x["sid"]
        x["mins"] = max(0, round((x["end"] - x["start"]) / 60))
        x["avg"] = round(x["hours"] * 60 / x["mins"]) if x["mins"] else 0
        x["tour"] = (scene.tournament(x["title"], x["game"]) or "") if x["title"] else ""
        x["day"] = datetime.fromtimestamp(x["start"], events.REPORT_TZ).strftime("%Y-%m-%d")
    streams.sort(key=lambda x: -x["start"])

    def group(f, name=lambda v: v or "Unknown"):
        g = {}
        for x in streams:
            k = x[f] or ""
            a = g.setdefault(k, {"name": name(k), "streams": 0, "hours": 0, "peak": 0, "mins": 0})
            a["streams"] += 1
            a["hours"] += x["hours"]
            a["mins"] += x["mins"]
            a["peak"] = max(a["peak"], x["peak"])
        for a in g.values():
            a["avg"] = round(a["hours"] * 60 / a["mins"]) if a["mins"] else 0
        return sorted(g.values(), key=lambda a: -a["hours"])
    hours, mins = sum(x["hours"] for x in streams), sum(x["mins"] for x in streams)
    comb = max(ticks, key=lambda t: t[1]) if ticks else None
    return {"key": key, "name": o["name"], "from": d0, "to": d1, "channels": [chans.get(s) or {"sid": s, "name": s} for s in sids],
            "n_streams": len(streams), "hours": hours, "airtime_h": round(mins / 60, 1), "avg": round(hours * 60 / mins) if mins else 0,
            "peak_single": max([x["peak"] for x in streams] or [0]),
            "peak_combined": comb[1] if comb else None, "peak_combined_at": comb[0] if comb else None,
            "combined_since": ticks[0][0] if ticks else None,
            "by_channel": group("channel"), "by_game": group("game"), "by_lang": group("lang", lambda v: NAMES.get(v, v.upper() if v else "Unknown")),
            "by_platform": group("platform", lambda v: (v or "other").title()), "by_tour": group("tour", lambda v: v or "No tournament named"),
            "by_day": sorted(group("day"), key=lambda a: a["name"]), "streams": streams}


def xlsx(r: dict) -> bytes:
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    for row in [("Organiser", r["name"]), ("From", r["from"]), ("To", r["to"]), ("Channels", len(r["channels"])),
                ("Streams", r["n_streams"]), ("Hours watched", r["hours"]), ("Airtime (h, all streams added)", r["airtime_h"]),
                ("Average viewers", r["avg"]), ("Biggest single stream peak", r["peak_single"]),
                ("Peak of all streams at once", r["peak_combined"] or "from 14 Dec 2026"), ("Source", "live.letsgrowesports.com")]:
        ws.append(list(row))

    def sheet(title, head, rows):
        s = wb.create_sheet(title)
        s.append(head)
        for c in s[1]:
            c.font = Font(bold=True)
        for x in rows:
            s.append(x)
    g = ["Name", "Streams", "Hours watched", "Peak", "Average viewers", "Airtime (min)"]
    for t, f in (("By channel", "by_channel"), ("By game", "by_game"), ("By language", "by_lang"), ("By platform", "by_platform"),
                 ("By tournament", "by_tour"), ("By day", "by_day")):
        sheet(t, g, [[a["name"], a["streams"], a["hours"], a["peak"], a["avg"], a["mins"]] for a in r[f]])
    sheet("Every stream", ["Day", "Start (IST)", "Channel", "Platform", "Title", "Game", "Language", "Tournament", "Peak", "Average",
                           "Hours watched", "Minutes", "Link"],
          [[x["day"], datetime.fromtimestamp(x["start"], events.REPORT_TZ).strftime("%H:%M") if not x.get("per_day") else "whole day",
            x["channel"], x["platform"], x["title"], x["game"], NAMES.get(x["lang"], x["lang"]), x["tour"], x["peak"], x["avg"],
            x["hours"], x["mins"], x["url"]] for x in r["streams"]])
    sheet("Channels", ["Channel", "Platform", "Link", "Id"], [[c.get("name"), c.get("platform"), c.get("url"), c.get("sid")] for c in r["channels"]])
    wb.properties.creator = "letsgrowesports"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def status() -> dict:
    return {**_ST, "orgs": {k: len(v) for k, v in _CH["m"].items()}, "api_live": len(_API)}


def health() -> dict:
    """Counts only (no channel names) for /api/health."""
    now = time.time()
    ago = lambda t: round((now - t) / 60, 1) if t else None
    return {"search_min_ago": ago(_ST["search_at"]), "next_search_min": round((_ST.get("next_at", now) - now) / 60, 1),
            "search_found": _ST["search_n"], "search_units": _ST["search_units"], "rotation": f'{_ST.get("rot", 0)}/{len(ROT)}', "quota_blocks": _ST.get("blocks", 0),
            "langs_read": _ST["lang_n"], "api_live": len(_API), "channels_min_ago": ago(_ST.get("channels_at")),
            "channels": {k: len(v) for k, v in _CH["m"].items()}, "error": _ST["err"]}


def run_forever():
    time.sleep(60)
    last = {"ch": 0, "lang": 0}
    while True:
        now = time.time()
        try:
            if now - last["ch"] > 3600 or _CH["at"] == 0:
                refresh_channels()
                last["ch"] = now
            if now >= _ST.get("next_at", 0):
                api_search_once()
            if now - last["lang"] > 600:
                lang_backfill()
                last["lang"] = now
        except Exception as e:
            _ST["err"] = str(e)[:150]
            print(f"Orgs: {str(e)[:150]}")
        time.sleep(30)


def start():
    threading.Thread(target=run_forever, daemon=True, name="orgs").start()
