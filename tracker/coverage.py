"""Nothing missed (owner, 24 Dec: "i want nothing to be missed. my site should be the go to stats for india! be it any
category").

1. Title history (sc_titles): every title every Indian live stream had, per channel and day (YouTube, Kick, Twitch,
   TikTok), with the stream id, game, first and last time seen and the peak under that title. Written by the scan
   (scene._store -> add(), flushed every TITLE_FLUSH s). Until now only the channel's last title was kept, so a Kick
   watch party could not be checked once it ended (GPA: s8ul_sid's 11K Free Fire watch party was found by hand).
2. Known streamers, checked directly. YouTube's searches and Live page miss mid-size streams; the scan's watch list
   (scene.yt_watch_once) read the feeds of the top 400 Indian channels only. Here, on its own thread: every Indian
   YouTube channel live in the last 30 days beyond those, by rank (YT_TIERS: next 2,600 every 15 min, the rest every
   hour, up to YT_ALL_N), through its feed (free); new videos are asked once with the API (1 unit per 50) and live
   ones join the next scan. Kick: every Indian Kick channel live in the last 30 days, 50 per call, every KICK_SEC.
   Both back off when the platform refuses.
3. Audit (audit(key)): every stored title in a tracked event's days that names the event (its title_rx / words) but
   is not one of the tracker's streams. Nightly for active and recent events; kv "cov_audit:<key>", /api/health
   coverage, /api/coverage/audit?key=<event>. GPA: ROBIN SA's 9.7K "GPA GRAND FINAL" watch party would have shown up here.
"""
import os
import re
import threading
import time
from datetime import datetime, timedelta

from tracker import store

TITLE_FLUSH = int(os.getenv("TITLE_FLUSH", "300"))
YT_ALL_N = int(os.getenv("COV_YT_N", "15000"))
YT_TIERS = ((3000, 15 * 60), (YT_ALL_N, 60 * 60))   # (up to rank, every s); ranks under scene.WATCH_N: the scan's own list
KICK_SEC = int(os.getenv("COV_KICK_SEC", "300"))
KICK_N = int(os.getenv("COV_KICK_N", "5000"))
RSS_PAR = int(os.getenv("COV_RSS_PAR", "6"))
ROUND_MAX = int(os.getenv("COV_ROUND_MAX", "450"))  # feeds a 60 s round: ~7 a second, the steady rate of both tiers
FOUND_TTL = 900                                     # a stream no scan has taken after 15 minutes is dropped
_TBUF = {}                                          # (sid, day, title) -> [vid, game, platform, first, last, peak]
_TL = threading.Lock()
_FLUSHED = [0.0, ""]
_YT = {}                                            # vid -> (found at, stream dict for scene._yt_add)
_KK = {}                                            # kick sid -> (found at, row dict like platforms._kick_row)
_NEXT = {}                                          # channel id -> next feed check
_SEEN = {}                                          # vid -> (state, ts): asked already
STATE = {"yt_checked": 0, "yt_found": 0, "kick_checked": 0, "kick_found": 0, "yt_pool": 0, "kick_pool": 0, "errors": {},
         "yt_pause_until": 0, "kick_pause_until": 0, "last_yt": 0, "last_kick": 0, "titles_rows": 0}


def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS sc_titles (sid TEXT, day TEXT, title TEXT, vid TEXT, game TEXT, platform TEXT,
        first_ts INTEGER, last_ts INTEGER, peak INTEGER, PRIMARY KEY (sid, day, title));
    CREATE INDEX IF NOT EXISTS sc_titles_day ON sc_titles(day);
    """)


# ---------- 1. title history ----------

def add(rows, now: float, day: str):
    """Every Indian live stream of a scan: its current title (called by scene._store, rows as stored)."""
    with _TL:
        for x in rows:
            if not x.get("india", True):
                continue
            t = (x.get("title") or "").strip()[:200]
            if not t:
                continue
            st = x.get("streams") or {}
            vid = next(iter(st)) if len(st) == 1 else ""
            k = (x["sid"], day, t)
            e = _TBUF.get(k)
            v = int(x.get("viewers") or 0)
            if e is None:
                _TBUF[k] = [vid, x.get("game") or "", x.get("platform") or x["sid"].split(":")[0], int(now), int(now), v]
            else:
                e[4] = int(now)
                e[5] = max(e[5], v)
                e[0] = e[0] or vid
                e[1] = x.get("game") or e[1]


def flush(c, now: float, day: str, force=False):
    """Inside the scan's write (store._lock held by the caller)."""
    if not force and now - _FLUSHED[0] < TITLE_FLUSH and _FLUSHED[1] in ("", day):
        return 0
    with _TL:
        buf = dict(_TBUF)
        _TBUF.clear()
    _FLUSHED[0], _FLUSHED[1] = now, day
    if not buf:
        return 0
    schema(c)
    c.executemany("""INSERT INTO sc_titles VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(sid, day, title) DO UPDATE SET
                     vid=CASE WHEN excluded.vid!='' THEN excluded.vid ELSE sc_titles.vid END, game=excluded.game,
                     last_ts=MAX(sc_titles.last_ts, excluded.last_ts), peak=MAX(sc_titles.peak, excluded.peak)""",
                  [(k[0], k[1], k[2], v[0], v[1], v[2], v[3], v[4], v[5]) for k, v in buf.items()])
    STATE["titles_rows"] += len(buf)
    return len(buf)


def titles(q: str = "", d0: str = "", d1: str = "", limit: int = 500) -> list:
    """Stored titles (full access): /api/titles?q=google play arena&from=2026-12-15&to=2026-12-20"""
    from tracker import scene
    q = (q or "").strip().lower()[:80]
    d1 = d1 or datetime.now(scene.events.REPORT_TZ).strftime("%Y-%m-%d")
    d0 = d0 or d1
    with store.reading():
        c = scene._db()
        try:
            rows = c.execute("""SELECT t.sid, t.day, t.title, t.vid, t.game, t.platform, t.first_ts, t.last_ts, t.peak, ch.name
                            FROM sc_titles t LEFT JOIN sc_channels ch ON ch.sid=t.sid
                            WHERE t.day>=? AND t.day<=? AND (?='' OR LOWER(t.title) LIKE ?) ORDER BY t.peak DESC LIMIT ?""",
                         (d0, d1, q, f"%{q}%", max(1, min(int(limit), 5000)))).fetchall()
        except Exception:
            rows = []                               # no titles stored yet
    return [{"sid": r[0], "day": r[1], "title": r[2], "vid": r[3], "game": r[4], "platform": r[5], "first": r[6],
             "last": r[7], "peak": r[8], "name": r[9]} for r in rows]


# ---------- 2. known streamers, checked directly ----------

_POOL = {"yt": (0, []), "kick": (0, []), "top": (0, set())}
POOL_TTL = 1800                                     # the channel lists are re-read every 30 minutes (sc_daily is big)


def _cached(name, fn):
    t, v = _POOL[name]
    if time.time() - t > POOL_TTL or not v:
        v = fn()
        _POOL[name] = (time.time(), v)
    return v


def _rss(cid: str):
    """A channel's newest videos from its feed; None when YouTube refuses (so the rounds can back off)."""
    from tracker import scene, events
    try:
        r = events._http.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", timeout=8,
                             headers={"User-Agent": events._UA})
        if r.status_code in (403, 429) or r.status_code >= 500:
            return None
        if r.status_code != 200:
            return []
        out = []
        for e in re.findall(r"<entry>(.*?)</entry>", r.text, re.S)[:4]:
            v = re.search(r"<yt:videoId>([\w-]{11})</yt:videoId>", e)
            pub = re.search(r"<published>([^<]+)</published>", e)
            name = re.search(r"<name>([^<]+)</name>", e)
            if v and pub:
                ts = datetime.fromisoformat(pub.group(1).replace("Z", "+00:00")).timestamp()
                import html as _h
                out.append((v.group(1), ts, _h.unescape(name.group(1)) if name else ""))
        return out
    except Exception:
        return []


def _yt_pool() -> list:
    """Indian YouTube channels live in the last 30 days, biggest (30-day hours) first."""
    from tracker import scene
    d30 = (datetime.now(scene.events.REPORT_TZ).date() - timedelta(days=30)).strftime("%Y-%m-%d")
    with store.reading():
        c = scene._db()
        return [r[0][3:] for r in c.execute(
            """SELECT c.sid FROM sc_channels c LEFT JOIN (SELECT sid, SUM(hw) hw FROM sc_daily WHERE day>=? AND sid LIKE 'yt:%' GROUP BY sid) d
               ON d.sid=c.sid WHERE c.platform='youtube' AND COALESCE(c.india,0)=1 AND c.last_live>?
               ORDER BY COALESCE(d.hw,0) DESC LIMIT ?""", (d30, time.time() - 30 * 86400, YT_ALL_N))]


def _kick_pool() -> list:
    from tracker import scene
    with store.reading():
        c = scene._db()
        return [r[0][5:] for r in c.execute(
            """SELECT sid FROM sc_channels WHERE platform='kick' AND COALESCE(india,0)=1 AND last_live>?
               ORDER BY last_live DESC LIMIT ?""", (time.time() - 30 * 86400, KICK_N))]


def yt_round(now: float = None) -> int:
    """One round: the channels due now (by tier), their feeds, the new videos asked once. Live ones go to _YT."""
    from tracker import scene, events
    now = now or time.time()
    if now < STATE["yt_pause_until"]:
        return 0
    pool = _cached("yt", _yt_pool)
    STATE["yt_pool"] = len(pool)
    top = _cached("top", lambda: set(scene.watch_list()))   # read by the scan itself every 4 minutes
    due = []
    for rank, cid in enumerate(pool):
        if cid in top:
            continue
        every = next((s for lim, s in YT_TIERS if rank < lim), None)
        if every is None:
            break
        if _NEXT.get(cid, 0) <= now and len(due) < ROUND_MAX:
            due.append(cid)
            _NEXT[cid] = now + every
    if len(_NEXT) > 3 * YT_ALL_N:
        _NEXT.clear()
    if not due:
        return 0
    from concurrent.futures import ThreadPoolExecutor
    cand, refused = {}, 0
    with ThreadPoolExecutor(max_workers=RSS_PAR) as ex:
        for cid, items in zip(due, ex.map(_rss, due)):
            if items is None:
                refused += 1
            for vid, ts, name in items or []:
                if now - ts < 2 * 86400 and vid not in _SEEN and vid not in scene._WSEEN:
                    cand[vid] = (cid, name)
    STATE["yt_checked"] += len(due)
    STATE["last_yt"] = int(now)
    for v in [v for v, (st, t) in _SEEN.items() if now - t > 3 * 86400]:
        _SEEN.pop(v, None)
    key = os.getenv("YOUTUBE_API_KEY") if events.yt_quota_left(.9) else None
    n, vids = 0, list(cand)
    for i in range(0, len(vids), 50):
        part = vids[i:i + 50]
        if key:
            try:
                j = events._http.get("https://www.googleapis.com/youtube/v3/videos", timeout=10,
                                     params={"part": "snippet,liveStreamingDetails", "id": ",".join(part), "key": key}).json()
            except Exception as e:
                STATE["errors"]["youtube"] = str(e)[:100]
                continue
            got = {it["id"]: it for it in j.get("items") or []}
            for vid in part:
                it = got.get(vid) or {}
                ls, sn = it.get("liveStreamingDetails") or {}, it.get("snippet") or {}
                if ls.get("actualStartTime") and not ls.get("actualEndTime"):
                    v = int(ls.get("concurrentViewers") or 0)
                    if v < scene.MIN_VIEWERS:            # just started: the scan would drop it, so it is asked again next time
                        continue
                    _SEEN[vid] = ("live", now)
                    _YT[vid] = (now, {"vid": vid, "channel": sn.get("channelTitle") or cand[vid][1], "channel_id": cand[vid][0],
                                      "title": sn.get("title") or "", "viewers": v})
                    n += 1
                elif not ls or ls.get("actualEndTime"):
                    _SEEN[vid] = ("done", now)
        else:
            for vid in part[:20]:
                c_ = scene._safe_count(vid)
                if c_ and c_ != "err":
                    _YT[vid] = (now, {"vid": vid, "channel": cand[vid][1], "channel_id": cand[vid][0], "title": "", "viewers": c_})
                    n += 1
                elif c_ is None or c_ == 0:
                    _SEEN[vid] = ("done", now)
    if refused > len(due) // 2 and len(due) >= 20:     # most feeds refused: YouTube is pushing back
        STATE["yt_pause_until"] = now + 600
        STATE["errors"]["youtube"] = f"{refused} of {len(due)} feeds refused: paused 10 minutes"
    STATE["yt_found"] += n
    return n


def kick_round(now: float = None) -> int:
    from tracker import platforms
    now = now or time.time()
    if now < STATE["kick_pause_until"] or not platforms._keys("kick"):
        return 0
    slugs = _cached("kick", _kick_pool)
    STATE["kick_pool"] = len(slugs)
    n = 0
    for i in range(0, len(slugs), 50):
        try:
            rows = platforms._kick_api_slugs(slugs[i:i + 50])
        except Exception as e:
            STATE["errors"]["kick"] = str(e)[:100]
            if "429" in str(e):
                STATE["kick_pause_until"] = now + 600
                break
            continue
        live = {r["vid"] for r in rows}
        for s in slugs[i:i + 50]:              # answered and not live any more: out at once
            if f"kick:{s}" not in live:
                _KK.pop(f"kick:{s}", None)
        for r in rows:
            _KK[r["vid"]] = (now, r)
            n += 1
        time.sleep(0.3)
    STATE["kick_checked"] += len(slugs)
    STATE["kick_found"] = n
    STATE["last_kick"] = int(now)
    return n


def yt_found() -> list:
    """Streams found here for the scan to add (scene.cycle), each handed over once: from then on the scan re-counts it
    itself. Handing it over again would bring an ended stream back with its old number."""
    now, out = time.time(), []
    for v in list(_YT):
        t, s = _YT.pop(v)
        if now - t <= FOUND_TTL:
            out.append(s)
    return out


def kick_rows() -> list:
    now = time.time()
    return [r for t, r in list(_KK.values()) if now - t <= KICK_SEC + 120]


def loop():
    from tracker import scene
    time.sleep(int(os.getenv("COV_DELAY", "300")))
    last_k = 0
    while True:
        t0 = time.time()
        if scene.overloaded():                 # the scan and visitors' pages first
            STATE["waits"] = STATE.get("waits", 0) + 1
            time.sleep(60)
            continue
        try:
            yt_round()
        except Exception as e:
            STATE["errors"]["youtube round"] = str(e)[:120]
        if time.time() - last_k >= KICK_SEC:
            last_k = time.time()
            try:
                kick_round()
            except Exception as e:
                STATE["errors"]["kick round"] = str(e)[:120]
        try:
            audit_due()
        except Exception as e:
            STATE["errors"]["audit"] = str(e)[:120]
        time.sleep(max(20, 60 - (time.time() - t0)))


# ---------- 3. audit ----------

def _event_days(key: str) -> list:
    from tracker import events
    with store.reading():
        c = events._db()
        r = c.execute("SELECT MIN(ts), MAX(ts) FROM ev_ticks WHERE event=?", (key,)).fetchone()
    if not r or not r[0]:
        return []
    d, end = datetime.fromtimestamp(r[0], events.REPORT_TZ).date(), datetime.fromtimestamp(r[1], events.REPORT_TZ).date()
    out = []
    while d <= end:
        out.append(d.strftime("%Y-%m-%d"))
        d += timedelta(days=1)
    return out[-40:]


def _matcher(key: str):
    from tracker import events
    pr = events.PRESETS.get(key, {})
    ev = events.get(key) or {}
    rx = pr.get("title_rx") or ev.get("title_rx")
    words = [w.lower() for w in (pr.get("match") or ev.get("match") or []) if w]
    if rx:
        cre = re.compile(rx, re.I)
        return lambda t: bool(cre.search(t or ""))
    if words:
        return lambda t: any(w in (t or "").lower() for w in words)
    return None


def audit(key: str) -> dict:
    """Stored titles in the event's days that name it, not among its streams: what the tracker may have missed."""
    from tracker import events, scene
    m = _matcher(key)
    days = _event_days(key)
    if not m or not days:
        res = {"key": key, "checked": 0, "missing": [], "days": days, "ts": int(time.time())}
        store.kv_set(f"cov_audit:{key}", res)          # nothing to check: not asked again every minute
        return res
    with store.reading():
        c = scene._db()
        have = {r[0] for r in c.execute("SELECT vid FROM ev_streams WHERE event=?", (key,))} | \
               {r[0] for r in c.execute("SELECT channel_id FROM ev_streams WHERE event=?", (key,)) if r[0]}
        try:
            # matched while reading: weeks of titles are never all in memory
            rows = [r for r in c.execute("""SELECT t.sid, t.day, t.title, t.vid, t.game, t.platform, t.peak, ch.name FROM sc_titles t
                                LEFT JOIN sc_channels ch ON ch.sid=t.sid WHERE t.day>=? AND t.day<=?""", (days[0], days[-1])) if m(r[2])]
        except Exception:
            rows = []
    ex = set(events.live_list(key).get("exclude") or [])
    own, card = events._game_words({"key": key})
    missing, other, n = [], [], 0
    for sid, day, title, vid, game, plat, peak, name in rows:
        n += 1
        cid = sid[3:] if sid.startswith("yt:") else sid
        if vid in have or sid in have or cid in have or vid in ex or cid in ex:
            continue
        row = {"sid": sid, "name": name, "day": day, "title": title, "vid": vid, "game": game, "platform": plat, "peak": peak}
        # another game of a multi-game event (GPA: BGMI here, Free Fire on gpaff) is that game's tracker's, not a miss here
        g_ = game or ""
        if events._other(events.OTHER_SHOW, title or "", own) or events._other(events.OTHER_SHOW, g_, own) or \
                (own is not None and re.search(r"pubg|battlegrounds|\bbgmi\b", g_, re.I)):
            other.append(row)
        else:
            missing.append(row)
    missing.sort(key=lambda x: -(x["peak"] or 0))
    other.sort(key=lambda x: -(x["peak"] or 0))
    res = {"key": key, "checked": n, "missing": missing[:200], "missing_n": len(missing),
           "missing_peak": sum(1 for x in missing if (x["peak"] or 0) >= 1000),
           "other_game": other[:100], "days": [days[0], days[-1]], "ts": int(time.time())}
    store.kv_set(f"cov_audit:{key}", res)
    return res


def audit_due():
    """Active events every hour; the others (ended, with readings in the last 40 days) once a day."""
    from tracker import events
    now = time.time()
    act = set(events.events())
    for key in act | set(events.PRESETS):
        last = (store.kv_get(f"cov_audit:{key}") or {}).get("ts") or 0
        if now - last >= (3600 if key in act else 86400):
            audit(key)


def health() -> dict:
    from tracker import events
    out = {k: v for k, v in STATE.items() if k != "errors"}
    out["errors"] = dict(list(STATE["errors"].items())[-5:])
    out["yt_live_now"] = len(_YT)
    out["kick_live_now"] = len(_KK)
    au = {}
    for key in sorted(set(events.events()) | set(events.PRESETS))[:30]:
        a = store.kv_get(f"cov_audit:{key}") or {}
        if a:
            au[key] = {"checked": a.get("checked"), "missing": a.get("missing_n"), "missing_1k": a.get("missing_peak"),
                       "top": [(x.get("name") or x["sid"], x.get("peak"), x["day"]) for x in (a.get("missing") or [])[:3]]}
    out["audit"] = au
    return out
