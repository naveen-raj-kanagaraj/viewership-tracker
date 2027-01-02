"""A page for every video (/global/v/<id>, /india/v/<id>) and the daily charts (/global/charts, /india/charts,
/.../charts/<YYYY-MM-DD>).

Video page: views / likes / comments since posting (yt_vhist: every check of ytextra.video_stats_once, every 3 h for a
post's first 2 days, then daily up to 60 days), the live viewer line for streams (yt_vcurve, saved from sc_samples when
a stream ends; sc_samples itself is kept 3 days), live peak / hours watched (sc_vstreams), its place among everything
posted the same day, against the channel's usual post, and the same creator elsewhere. A YouTube id the site has never
seen is read once from the API (1 unit, capped per day) and shown without being stored.

Daily charts: per IST day, region and platform: most-viewed posts of the day (and Shorts), live peaks and hours watched
(ranks.top_range: the rankings' own exclusions), channels gaining the most views and subscribers (sc_chstats, frozen
counters spread with ytextra.frozen_start). A day is frozen into kv charts1:<day>:<region>:<platform> two days after it
ends, so every date keeps its own page."""
import html
import json
import os
import re
import statistics
import threading
import time
from datetime import datetime, timedelta

from tracker import events, eventpage, store

VID_RX = re.compile(r"[A-Za-z0-9_-]{11}")
CURVE_STEP = 120                 # seconds per point on a stream's viewer line
HIST_KEEP_DAYS = int(os.getenv("VHIST_KEEP_DAYS", "120"))
API_PEEK_MAX = int(os.getenv("VID_API_PEEK_MAX", "3000"))   # unknown ids read from the API per day
_PEEK = {"day": "", "n": 0, "c": {}}
_MEMO = {}
_MLOCK = threading.Lock()


def _memo(key, ttl, fn):
    hit = _MEMO.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    v = fn()
    with _MLOCK:
        if len(_MEMO) > 1500:
            for k in sorted(_MEMO, key=lambda k: _MEMO[k][0])[:500]:
                _MEMO.pop(k, None)
        _MEMO[key] = (time.time(), v)
    return v


_SWR = {}
_SWL = {}


def _swr(key, ttl, fn):
    """Stale-while-revalidate, one build at a time per key: an expired copy is served while one thread rebuilds it."""
    hit = _SWR.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    lk = _SWL.setdefault(key, threading.Lock())
    if hit:
        if lk.acquire(blocking=False):
            def bg():
                try:
                    _SWR[key] = (time.time(), fn())
                except Exception as e:
                    print(f"Charts rebuild {key}: {str(e)[:120]}")
                finally:
                    lk.release()
            threading.Thread(target=bg, daemon=True).start()
        return hit[1]
    with lk:
        hit = _SWR.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        v = fn()
        _SWR[key] = (time.time(), v)
        if len(_SWR) > 400:
            for k in sorted(_SWR, key=lambda k: _SWR[k][0])[:100]:
                _SWR.pop(k, None)
        return v


def _db():
    from tracker import ytextra
    return ytextra._db()


def _day_of(ts) -> str:
    return datetime.fromtimestamp(ts, events.REPORT_TZ).strftime("%Y-%m-%d")


def _day_start(day: str) -> float:
    return datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp()


# ---------- stream viewer lines ----------

def _curve_from_samples(sid: str, t0: int, t1: int, vid: str = "") -> list:
    """The stream's viewer line: the esports trackers' 30-second readings when an event followed it (ev_samples),
    else the scan's readings of the channel (sc_samples, every few minutes, kept 3 days)."""
    from tracker import scene
    S = []
    if vid:
        with store.reading():
            c = scene._db()
            try:
                ev = c.execute("SELECT event, first_seen, last_seen FROM ev_streams WHERE vid=? ORDER BY last_seen-first_seen DESC LIMIT 1",
                               (vid,)).fetchone()
                if ev:
                    S = c.execute("SELECT ts, MAX(viewers) FROM ev_samples WHERE event=? AND ts BETWEEN ? AND ? AND vid=? GROUP BY ts ORDER BY ts",
                                  (ev[0], int(ev[1]) - 60, int(ev[2]) + 60, vid)).fetchall()
            except Exception:
                S = []
    if len(S) < 10:
        with store.reading():
            S = scene._db().execute("SELECT ts, MAX(viewers) FROM sc_samples WHERE sid=? AND ts>=? AND ts<=? GROUP BY ts ORDER BY ts",
                                    (sid, t0 - 60, t1 + 60)).fetchall()
    from tracker import livecurve
    fine = livecurve.points(sid, t0 - 60, t1 + 60)
    if len(fine) >= 10:                           # the 2-second counter's own line (from 2 Jan)
        return livecurve.merged([list(r) for r in S], fine)
    out = {}
    for ts, v in S:
        b = int(ts // CURVE_STEP * CURVE_STEP)
        if v is not None and v > out.get(b, -1):
            out[b] = v
    return [[b, out[b]] for b in sorted(out)]


def curve_once(limit: int = 300) -> int:
    """Save the viewer line of streams that ended in the last 2.5 days (the raw readings are kept 3 days)."""
    from tracker import scene
    now = time.time()
    with store.reading():
        todo = scene._db().execute(
            """SELECT s.vid, s.sid, s.first_ts, s.last_ts FROM sc_vstreams s LEFT JOIN yt_vcurve c ON c.vid=s.vid
               WHERE c.vid IS NULL AND s.last_ts BETWEEN ? AND ? AND COALESCE(s.peak,0) >= 50
               ORDER BY s.peak DESC LIMIT ?""", (now - 2.5 * 86400, now - 1800, limit)).fetchall()
    done = []
    for vid, sid, a, b in todo:
        try:
            pts = _curve_from_samples(sid, a, b, vid)
        except Exception:
            continue
        done.append((vid, sid, json.dumps(pts, separators=(",", ":"))))
    if done:
        with store._lock:
            c = _db()
            c.executemany("INSERT OR REPLACE INTO yt_vcurve VALUES (?,?,?)", done)
            c.commit()
    return len(done)


def prune_once(n: int = 2000) -> int:
    """Old view checks out. The old rows are found on a read connection and deleted in slices: one DELETE scanned the
    whole table inside the write lock (93 s, 26 Dec) and every scan and page waited."""
    cut, last, done = time.time() - HIST_KEEP_DAYS * 86400, ("", 0), 0
    while True:
        with store.reading():
            old = _db().execute("SELECT vid, ts FROM yt_vhist WHERE (vid, ts) > (?, ?) AND ts < ? ORDER BY vid, ts LIMIT ?",
                                (*last, cut, n)).fetchall()
        if old:
            with store._lock:
                c = _db()
                c.executemany("DELETE FROM yt_vhist WHERE vid=? AND ts=?", [tuple(r) for r in old])
                c.commit()
            last, done = tuple(old[-1]), done + len(old)
        if len(old) < n:
            return done
        time.sleep(0.2)


def run():
    """Background: stream lines every 10 minutes, old checks pruned daily, yesterday's charts frozen."""
    time.sleep(240)
    last_prune = store.kv_get("vhist_pruned_at") or 0        # kept over restarts
    while True:
        try:
            _db()
            while curve_once() >= 300:
                time.sleep(2)
            if time.time() - last_prune > 86400:
                prune_once()
                last_prune = time.time()
                store.kv_set("vhist_pruned_at", last_prune)
            warm_once()
            freeze_once()
        except Exception as e:
            print(f"Video pages: {str(e)[:150]}")
        time.sleep(600)


def start():
    from tracker import livecurve
    livecurve.start()
    threading.Thread(target=run, daemon=True).start()


# ---------- one video ----------

def _peek_api(vid: str):
    """A YouTube video the site has never stored: read once (1 unit), kept in memory 6 h, not stored."""
    d = _day_of(time.time())
    if _PEEK["day"] != d:
        _PEEK.update(day=d, n=0, c={})
    hit = _PEEK["c"].get(vid)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1]
    key = os.getenv("YOUTUBE_API_KEY")
    if not key or _PEEK["n"] >= API_PEEK_MAX or not events.yt_quota_left(.9):
        return None
    _PEEK["n"] += 1
    try:
        r = events._http.get("https://www.googleapis.com/youtube/v3/videos", timeout=12,
                             params={"part": "snippet,statistics,contentDetails,liveStreamingDetails", "id": vid, "key": key})
        it = (r.json().get("items") or [None])[0] if r.status_code < 400 else None
    except Exception:
        it = None
    out = None
    if it:
        from tracker import ytextra
        sn, st, ls = it.get("snippet") or {}, it.get("statistics") or {}, it.get("liveStreamingDetails") or {}
        pub = ls.get("actualStartTime") or sn.get("publishedAt")
        out = {"vid": vid, "sid": "yt:" + sn.get("channelId", ""), "title": sn.get("title", ""), "name": sn.get("channelTitle", ""),
               "ts": int(datetime.fromisoformat(pub.replace("Z", "+00:00")).timestamp()) if pub else None,
               "views": int(st["viewCount"]) if "viewCount" in st else None,
               "likes": int(st["likeCount"]) if "likeCount" in st else None, "comments": int(st.get("commentCount") or 0),
               "secs": ytextra._iso_dur((it.get("contentDetails") or {}).get("duration")), "live": 1 if ls.get("actualStartTime") else 0,
               "now_live": bool(ls.get("actualStartTime") and not ls.get("actualEndTime")),
               "concurrent": int(ls["concurrentViewers"]) if ls.get("concurrentViewers") else None,
               "short": 0, "url": f"https://www.youtube.com/watch?v={vid}", "platform": "youtube", "tracked": False}
    _PEEK["c"][vid] = (time.time(), out)
    return out


def _interp(hist: list, t: float):
    """Views at time t from the checks (linear between two checks; None outside them)."""
    prev = None
    for ts, v in hist:
        if ts >= t:
            if prev is None:
                return v if ts - t < 3 * 3600 else None
            a, b = prev
            return round(b + (v - b) * (t - a) / max(1, ts - a))
        prev = (ts, v)
    return None


def video(vid: str) -> dict:
    if not (VID_RX.fullmatch(vid) or re.fullmatch(r"(twitch|kick):[\w.-]{1,80}", vid)):
        return {}
    from tracker import ytextra, scene
    with store.reading():
        c = _db()
        r = c.execute("""SELECT v.vid, v.sid, v.ts, v.title, v.views, v.likes, v.comments, v.secs, v.live, v.approx, v.updated,
                                v.short, v.url, v.game, v.cat, ch.name, ch.logo, ch.platform, COALESCE(ch.india,0) india, ch.country
                         FROM yt_videos v LEFT JOIN sc_channels ch ON ch.sid=v.sid WHERE v.vid=?""", (vid,)).fetchone()
        r = dict(r) if r else None
        if r:
            hist = [list(x) for x in c.execute("SELECT ts, views, likes, comments FROM yt_vhist WHERE vid=? ORDER BY ts", (vid,))]
            vs = c.execute("SELECT first_ts, last_ts, peak, peak_at, hw, n FROM sc_vstreams WHERE vid=?", (vid,)).fetchone()
            cv = c.execute("SELECT pts FROM yt_vcurve WHERE vid=?", (vid,)).fetchone()
    if not r:
        p = _peek_api(vid) if VID_RX.fullmatch(vid) else None
        if not p:
            return {}
        with store.reading():
            ch = _db().execute("SELECT name, logo, COALESCE(india,0), country FROM sc_channels WHERE sid=?", (p["sid"],)).fetchone()
        if ch:
            p.update(name=ch[0] or p["name"], logo=ch[1], india=ch[2], country=ch[3], channel_tracked=True)
        p["hist"] = [[int(time.time()), p["views"], p["likes"], p["comments"]]] if p.get("views") is not None else []
        return p
    r["tracked"] = True
    r["hist"] = hist
    if r["ts"] and r["views"] is not None and (not hist or hist[-1][1] != r["views"]):
        r["hist"].append([r["updated"] or int(time.time()), r["views"], r["likes"], r["comments"]])
    H = [(h[0], h[1]) for h in r["hist"] if h[1] is not None]
    if r["ts"] and H and H[0][0] - r["ts"] < 6 * 3600:
        H = [(r["ts"], 0)] + H                       # views start at 0 when it's posted (first check within 6 h)
    r["at"] = {k: _interp(H, r["ts"] + s) for k, s in (("h24", 86400), ("d7", 7 * 86400), ("d30", 30 * 86400))} if r["ts"] else {}
    # live
    if vs:
        r["stream"] = {"start": vs[0], "end": vs[1], "peak": vs[2], "peak_at": vs[3], "hw": round(vs[4] or 0),
                       "avg": round((vs[4] or 0) * 3600 / max(60, vs[1] - vs[0])) if vs[1] and vs[0] else None,
                       "live_now": time.time() - (vs[1] or 0) < 300}
        if cv:
            r["curve"] = json.loads(cv[0])
        else:
            r["curve"] = _memo("curve:" + vid, 60, lambda: _curve_from_samples(r["sid"], vs[0], vs[1] or int(time.time()), vid))
    # against the channel's usual post (same kind: Short / stream / upload) in the 30 days before it
    with store.reading():
        c = _db()
        same = [x[0] for x in c.execute(
            """SELECT views FROM yt_videos WHERE sid=? AND vid<>? AND ts BETWEEN ? AND ? AND COALESCE(short,0)=? AND COALESCE(live,0)=?
               AND views IS NOT NULL AND approx=0""",
            (r["sid"], vid, (r["ts"] or 0) - 30 * 86400, (r["ts"] or 0) + 86400, r["short"] or 0, r["live"] or 0))]
        if r["ts"]:
            d0 = _day_start(_day_of(r["ts"]))
            q = """SELECT COUNT(*), SUM(CASE WHEN v.views > ? THEN 1 ELSE 0 END) FROM yt_videos v {j}
                   WHERE v.ts BETWEEN ? AND ? AND COALESCE(v.short,0)=? AND v.views IS NOT NULL {w}"""
            a = (r["views"] or 0, d0, d0 + 86399, r["short"] or 0)
            tot, above = c.execute(q.format(j="", w=""), a).fetchone()
            r["day_rank"] = {"world": [(above or 0) + 1, tot]}
            if r["india"]:
                tot, above = c.execute(q.format(j="JOIN sc_channels ch ON ch.sid=v.sid", w="AND COALESCE(ch.india,0)=1"), a).fetchone()
                r["day_rank"]["india"] = [(above or 0) + 1, tot]
    if len(same) >= 3:
        med = statistics.median(same)
        r["usual"] = {"median": round(med), "n": len(same), "x": round((r["views"] or 0) / med, 1) if med else None}
    try:
        r["linked"] = ytextra.linked(r["sid"])
    except Exception:
        r["linked"] = []
    r["day"] = _day_of(r["ts"]) if r["ts"] else None
    return r


# ---------- daily charts ----------

def _region_ok(row, region):
    return region != "in" or row.get("india")


def _live_lists(day: str, region: str, plat: str, n: int = 50):
    """The day's live peaks and hours watched lists, from the rankings (their exclusions, as they stand now)."""
    from tracker import ranks
    ctry = "IN" if region == "in" else ""
    peaks, hours = [], []
    try:
        keep = ("sid", "platform", "name", "logo", "game", "category", "country", "peak_range", "avg_range", "live_range")
        peaks = [{k: x.get(k) for k in keep} for x in ranks.top_range(plat, "peak", ctry, "", day, day, limit=n)["rows"]]
        hours = [{k: x.get(k) for k in keep} for x in ranks.top_range(plat, "live", ctry, "", day, day, limit=n)["rows"]]
        if not peaks and hours:                  # the day still going: its peaks only count once the rankings refresh
            hrs = [{k: x.get(k) for k in keep} for x in ranks.top_range(plat, "live", ctry, "", day, day, limit=n * 4)["rows"]]
            peaks = sorted((x for x in hrs if x.get("peak_range")), key=lambda x: -x["peak_range"])[:n]
    except Exception as e:
        print(f"Charts live: {str(e)[:120]}")
    return peaks, hours


def charts(day: str, region: str = "in", plat: str = "all", n: int = 50) -> dict:
    from tracker import ranks, ytextra
    region = "in" if region == "in" else "global"
    plat = plat if plat in ("all", "youtube", "twitch", "kick") else "all"
    frozen = store.kv_get(f"charts1:{day}:{region}:{plat}")
    if frozen:
        # posts' views stay as frozen (they keep growing), but the live peaks / hours lists follow the rankings as they
        # stand now: a channel wrongly left out and put back shows on its past days too (owner, 14 Dec: JioBLAST's
        # 43,063 on 10 Dec missing from the peak chart)
        peaks, hours = _live_lists(day, region, plat, n)
        return {**frozen, "frozen": True, **({"peaks": peaks, "hours": hours} if peaks or hours else {})}
    d0 = _day_start(day)
    t0_, tm = time.time(), {}
    pf = {"all": "", "youtube": "yt:%", "twitch": "twitch:%", "kick": "kick:%"}[plat]
    with store.reading():
        c = _db()
        q = """SELECT v.vid, v.sid, v.ts, v.title, v.views, v.likes, v.comments, v.secs, v.live, v.short, v.url, v.game,
                      ch.name, ch.logo, ch.platform, COALESCE(ch.india,0) india
               FROM yt_videos v JOIN sc_channels ch ON ch.sid=v.sid
               WHERE v.ts BETWEEN ? AND ? AND v.views IS NOT NULL AND COALESCE(v.short,0)=? {w} ORDER BY v.views DESC LIMIT ?"""
        w = (" AND COALESCE(ch.india,0)=1" if region == "in" else "") + (" AND v.sid LIKE ?" if pf else "")
        cols = ["vid", "sid", "ts", "title", "views", "likes", "comments", "secs", "live", "short", "url", "game", "name", "logo", "platform", "india"]
        vids = [dict(zip(cols, x)) for x in c.execute(q.format(w=w), (d0, d0 + 86399, 0, *([pf] if pf else []), n))]
        shorts = [dict(zip(cols, x)) for x in c.execute(q.format(w=w), (d0, d0 + 86399, 1, *([pf] if pf else []), n))]
    tm["videos"] = round(time.time() - t0_, 2)
    peaks, hours = _live_lists(day, region, plat, n)
    tm["live"] = round(time.time() - t0_, 2)
    growth, subs = [], []
    if plat in ("all", "youtube"):
        growth, subs = _gains(day, region, n)
    tm["gains"] = round(time.time() - t0_, 2)
    return {"day": day, "region": region, "platform": plat, "updated": int(time.time()), "videos": vids, "shorts": shorts,
            "peaks": peaks, "hours": hours, "growth": growth, "subs": subs, "timing": tm}


def charts_cached(day: str, region: str, plat: str) -> dict:
    today = datetime.now(events.REPORT_TZ).strftime("%Y-%m-%d")
    from tracker import ranks
    at = int(ranks._R.get("at") or 0) if day != today else 0     # a rankings update (a channel put back) shows at once
    return _swr(f"c:{day}:{region}:{plat}:{at}", 600 if day == today else 6 * 3600, lambda: charts(day, region, plat))


def _gains(day: str, region: str, n: int):
    """YouTube channels by views and subscribers gained on `day` (the snapshot that day against the one before it, a
    frozen counter's catch-up spread over the frozen days)."""
    from tracker import ytextra
    today = datetime.now(events.REPORT_TZ).strftime("%Y-%m-%d")
    g = _swr("gains:" + day, 900 if day >= today else 6 * 3600, lambda: _gains_all(day))
    topv = sorted((s for s in g if g[s][0]), key=lambda s: -g[s][0])[:n * 4]
    tops = sorted((s for s in g if g[s][1] and g[s][1] > 0), key=lambda s: -g[s][1])[:n * 4]
    info = ytextra._chan_rows(list(dict.fromkeys(topv + tops)))

    def mk(sids):
        out = []
        for s in sids:
            ch = info.get(s)
            if not ch or (region == "in" and not ch["india"]):
                continue
            out.append({"sid": s, "name": ch["name"], "logo": ch["logo"], "topic": ch["topic"], "india": ch["india"],
                        "views_day": g[s][0], "subs_day": g[s][1], "spread_days": g[s][2], "subs": g[s][3]})
            if len(out) >= n:
                break
        return out
    return mk(topv), mk(tops)


def _gains_all(day: str) -> dict:
    """{sid: (views per day, subs gained, frozen days or None, subs)} for every YouTube channel read on `day`."""
    from tracker import ytextra
    out = {}
    today = datetime.now(events.REPORT_TZ).strftime("%Y-%m-%d")
    rows = ytextra.gain_rows(today, latest=True) if day == today else ytextra.gain_rows(day)   # today: the hub's pass
    for sid, t in rows.items():
        if t[0] == day:
            v, sg, sp = ytextra.gain_of(t)
            out[sid] = (v, sg, sp, t[1])
    return out


def freeze_once():
    """Days that ended 2+ days ago (IST) get their charts stored for good: the last 7 such days, once each."""
    today = datetime.now(events.REPORT_TZ).date()
    budget = [4]                                 # a few per run (every 10 min): never a burst of builds
    for k in range(2, 9):
        day = (today - timedelta(days=k)).strftime("%Y-%m-%d")
        for region in ("in", "global"):
            for plat in ("all", "youtube", "twitch", "kick"):
                key = f"charts1:{day}:{region}:{plat}"
                if store.kv_get(key):
                    continue
                if budget[0] <= 0:
                    return
                budget[0] -= 1
                d = charts(day, region, plat)
                if d.get("videos") or d.get("peaks") or d.get("growth"):
                    store.kv_set(key, {**d, "frozen_at": int(time.time())})
                time.sleep(5)


def warm_once():
    """Today's charts ready before anyone asks (India and worldwide, every platform tab)."""
    today = datetime.now(events.REPORT_TZ).strftime("%Y-%m-%d")
    for region in ("in", "global"):
        for plat in ("all", "youtube", "twitch", "kick"):
            charts_cached(today, region, plat)
            time.sleep(2)


# ---------- pages ----------

_HEAD = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>__TITLE__</title>
<meta name="description" content="__DESC__"><meta property="og:title" content="__TITLE__"><meta property="og:description" content="__DESC__">
__OGIMG__<meta name="theme-color" content="#0b0b12">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600;700&display=swap" rel="stylesheet">
<style>
:root{color-scheme:dark;--bg:#0b0b12;--card:#13131c;--card2:#1a1a26;--ink:#eeeef5;--muted:#8d8ca3;--line:#262636;--lime:#b6f23a;--purple:#a58bff;--red:#ff4d5e;--kick:#53fc18;--tw:#a970ff}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 "Barlow",system-ui,sans-serif;font-variant-numeric:tabular-nums}
body{background:radial-gradient(900px 420px at 85% -15%,rgba(124,92,255,.13),transparent 60%),var(--bg);min-height:100vh}a{color:inherit}
.top{position:sticky;top:0;z-index:30;background:rgba(11,11,18,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.top .in{max-width:1100px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:14px}
.brand{color:var(--lime);font:700 18px "Barlow Condensed",sans-serif;text-transform:uppercase;text-decoration:none;letter-spacing:.04em;white-space:nowrap}
.beta{font:700 10px "Barlow Condensed",sans-serif;color:#0b0b12;background:var(--lime);padding:2px 6px;letter-spacing:.08em;margin-left:-6px}
.rg{display:inline-flex;border:1px solid var(--line);font:12px "Barlow Condensed",sans-serif;letter-spacing:.04em}.rg a{padding:4px 10px;text-decoration:none;color:var(--muted)}.rg a.on{background:var(--lime);color:#0b0b12}
.nav{margin-left:auto;display:flex;gap:12px;font:13px "Barlow Condensed",sans-serif;letter-spacing:.04em}.nav a{text-decoration:none;color:var(--muted)}.nav a:hover,.nav a.on{color:var(--lime)}
.wrap{max-width:1100px;margin:0 auto;padding:0 16px 32px}
.crumb{font:12px "Barlow Condensed",sans-serif;color:var(--muted);margin-top:18px;letter-spacing:.04em}.crumb a{text-decoration:none}
h1{font:700 34px/1.08 "Barlow Condensed",sans-serif;margin:6px 0 6px;text-transform:uppercase}
.muted{color:var(--muted)}.note{color:var(--muted);font-size:12px;line-height:1.6;margin-top:16px}
.card{background:var(--card);border:1px solid var(--line);padding:14px;min-width:0}
.card h2{font:700 17px/1.25 "Barlow",system-ui,sans-serif;color:var(--ink);margin:0 0 8px;display:flex;gap:8px;align-items:center}
.card h2 .r{margin-left:auto;color:var(--muted);font:500 12px "Barlow",sans-serif}
.kpis{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
.k{background:var(--card);border:1px solid var(--line);padding:10px 12px}.k b{display:block;font:700 24px/1.15 "Barlow",system-ui,sans-serif}.k span{font-size:12px;color:var(--muted)}
.k small{display:block;font-size:11px;color:var(--muted)}
.chart{position:relative;height:200px}.chart svg{width:100%;height:100%;display:block;overflow:visible}
.chart .tip{position:absolute;pointer-events:none;background:#000d;border:1px solid var(--line);padding:4px 8px;font-size:12px;white-space:nowrap;display:none;z-index:2}
.ax{display:flex;justify-content:space-between;color:var(--muted);font-size:11px;margin-top:4px}
.row{display:grid;grid-template-columns:24px 40px minmax(0,1fr) auto;gap:10px;align-items:center;padding:9px 0;border-top:1px solid var(--line);text-decoration:none}
.row:first-child{border-top:0}.row:hover .t{color:var(--lime)}
.rk{color:var(--muted);font:700 15px "Barlow",system-ui,sans-serif;text-align:right}.rk.r1{color:#ffd24a}.rk.r2{color:#d6d6e2}.rk.r3{color:#f0a35e}
.av{width:40px;height:40px;border-radius:50%;object-fit:cover;background:var(--card2);display:grid;place-items:center;font:700 13px "Barlow";color:var(--muted);overflow:hidden}
.th{width:72px;height:40px;border-radius:4px;object-fit:cover;background:var(--card2)}
.row.v{grid-template-columns:24px 72px minmax(0,1fr) auto}
.t{font-weight:600;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.s{font-size:12px;color:var(--muted);display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}
.vv{text-align:right;font:600 15px "Barlow",system-ui,sans-serif;white-space:nowrap}.vv small{display:block;font:500 11px "Barlow",sans-serif;color:var(--muted)}
.tag{display:inline-block;font:700 10px "Barlow",system-ui,sans-serif;letter-spacing:.04em;padding:1px 6px;margin-right:5px;vertical-align:1px;border-radius:3px}
.tag.live{background:var(--red);color:#fff}.tag.was{background:#ff4d5e26;color:#ff8a95}.tag.sh{background:#a58bff26;color:#c3b2ff}.tag.up{background:#ffffff14;color:var(--muted)}
.pf{font-size:11px;margin-left:6px;font-weight:600}.pf.youtube{color:#ff8a95}.pf.kick{color:var(--kick)}.pf.twitch{color:var(--tw)}
.warn{grid-column:1/-1;font-size:12px;background:#ffb02018;color:#ffc861;padding:6px 8px;margin-top:-2px}
.seg{display:inline-flex;flex-wrap:wrap;border:1px solid var(--line);background:var(--card)}.seg a,.seg button{background:none;border:0;color:var(--muted);font:600 13px "Barlow Condensed",sans-serif;letter-spacing:.04em;padding:7px 11px;cursor:pointer;text-decoration:none}.seg .on{background:var(--lime);color:#0b0b12}
.empty{color:var(--muted);padding:16px 0}
.more{display:block;width:calc(100% + 28px);margin:8px -14px -14px;background:var(--card2);border:0;border-top:1px solid var(--line);color:var(--ink);font:13px "Barlow",sans-serif;padding:11px;cursor:pointer}.more:hover{color:var(--lime)}
#grid .row .t{-webkit-line-clamp:1}#grid .row.v .t{-webkit-line-clamp:2}
.vtop{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:16px;margin-top:8px}@media(max-width:760px){.vtop{grid-template-columns:1fr}}
.pk{position:absolute;width:9px;height:9px;border-radius:50%;background:var(--lime);transform:translate(-50%,-50%);pointer-events:none}
.pk b{position:absolute;left:10px;top:-9px;white-space:nowrap;color:var(--lime);font:700 13px "Barlow",system-ui,sans-serif}.pk.rt b{left:auto;right:10px}
@media(max-width:640px){.top .in{padding:9px 12px;gap:10px}.brand{font-size:15px}.nav{display:none}.wrap{padding:0 12px 24px}h1{font-size:26px}.k b{font-size:22px}}
</style></head><body>
<div class="top"><div class="in"><a class="brand" href="__HOME__">__BRAND__</a><span class="beta">BETA</span><span class="rg"><a href="__GURL__" class="__GON__">GLOBAL</a><a href="__IURL__" class="__ION__">INDIA</a></span><span class="nav"><a href="__HOME__">DASHBOARD</a><a href="__RP__/charts" class="__CON__">CHARTS</a><a href="__RP__/rankings">RANKINGS</a><a href="__RP__/moments">MOMENTS</a></span></div></div>
<div class="wrap">"""

_JS_COMMON = r"""
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>{if(n==null)return '-';n=+n;const a=Math.abs(n);return a>=1e9?(n/1e9).toFixed(2)+'B':a>=1e7?(n/1e6).toFixed(1)+'M':a>=1e6?(n/1e6).toFixed(2)+'M':a>=1e5?Math.round(n/1e3)+'K':a>=1e4?(n/1e3).toFixed(1)+'K':Math.round(n).toLocaleString('en-IN')};
const full=n=>n==null?'-':Math.round(n).toLocaleString('en-IN');
const ini=s=>esc(String(s||'?').replace(/[^A-Za-z0-9]/g,'').slice(0,2).toUpperCase()||'?');
const av=(logo,name)=>logo?`<img class="av" src="${esc(logo)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.outerHTML='<span class=av>${ini(name)}</span>'">`:`<span class="av">${ini(name)}</span>`;
const ist=(ts,o)=>new Date(ts*1000).toLocaleString('en-IN',Object.assign({timeZone:'Asia/Kolkata'},o||{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'}));
const dur=s=>{s=+s||0;const h=Math.floor(s/3600),m=Math.floor(s%3600/60);return h?`${h}h ${m}m`:m?`${m}m ${s%60}s`:`${s}s`};
const PFN={youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok'};
function line(el,pts,o){o=o||{};if(!el)return;if(!pts||pts.length<2){el.innerHTML='<div class="empty">'+(o.empty||'Not enough readings yet.')+'</div>';return}
 const W=600,H=200,x0=pts[0][0],x1=pts[pts.length-1][0],ym=Math.max(...pts.map(p=>p[1]),o.mark?o.mark[1]:0)*1.12||1;
 const X=t=>(t-x0)/Math.max(1,x1-x0)*W,Y=v=>H-v/ym*H,d=pts.map((p,i)=>(i?'L':'M')+X(p[0]).toFixed(1)+','+Y(p[1]).toFixed(1)).join('');
 let mk='';if(o.mark){const p=o.mark,lx=X(p[0])/W*100;mk=`<div class="pk${lx>70?' rt':''}" style="left:${lx}%;top:${Y(p[1])/H*100}%"><b>PEAK ${full(p[1])}</b></div>`}
 el.innerHTML=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"><path d="${d}L${W},${H}L0,${H}Z" fill="${o.col}" opacity=".13"/><path d="${d}" fill="none" stroke="${o.col}" stroke-width="2" vector-effect="non-scaling-stroke"/><line class="cur" x1="0" x2="0" y1="0" y2="${H}" stroke="#fff3" display="none" vector-effect="non-scaling-stroke"/></svg>${mk}<div class="tip"></div>`;
 const sv=el.querySelector('svg'),tip=el.querySelector('.tip'),cur=el.querySelector('.cur');
 sv.onpointermove=e=>{const r=sv.getBoundingClientRect(),t=x0+(e.clientX-r.left)/r.width*(x1-x0);let b=pts[0];for(const p of pts)if(Math.abs(p[0]-t)<Math.abs(b[0]-t))b=p;
  const px=X(b[0])/W*r.width;cur.setAttribute('x1',X(b[0]));cur.setAttribute('x2',X(b[0]));cur.setAttribute('display','');tip.style.display='block';tip.style.left=Math.min(px+8,r.width-150)+'px';tip.style.top='4px';tip.innerHTML=(o.lab||ist)(b[0])+' · <b>'+full(b[1])+'</b>'};
 sv.onpointerleave=()=>{tip.style.display='none';cur.setAttribute('display','none')};
 if(o.axis){const ax=document.getElementById(o.axis);if(ax)ax.innerHTML=[x0,(x0+x1)/2,x1].map(t=>`<span>${(o.lab||ist)(t)}</span>`).join('')}}
"""

_VIDEO = r"""
<div class="crumb"><a href="__RP__">__WHERECAP__</a> / <a href="__RP__/charts">CHARTS</a> / VIDEO</div>
<div id="app"><div class="empty">Loading...</div></div>
<div class="note">Views, likes and comments are read from YouTube every 3 hours for a video's first 2 days, then once a day up to 60 days. Live viewers are this site's own readings during the stream. Times are IST.</div>
</div>
<script>
const VID=__VID__,RP=__RPJ__,D=__DATA__;
__JS__
function render(v){const A=document.getElementById('app');if(!v||!v.vid){A.innerHTML='<div class="empty">This video is not in our records, or it is private or removed.</div>';return}
 const isYt=v.platform==='youtube'||/^yt:/.test(v.sid||''),st=v.stream||null,kind=v.short?'<span class="tag sh">SHORT</span>':st&&st.live_now||v.now_live?'<span class="tag live">LIVE NOW</span>':v.live?'<span class="tag was">WAS LIVE</span>':'<span class="tag up">VIDEO</span>';
 const lr=v.likes!=null&&v.views?(100*v.likes/v.views):null,er=v.views?(100*((v.likes||0)+(v.comments||0))/v.views):null;
 const K=[[fmt(v.views),'views',v.at&&v.at.h24!=null?fmt(v.at.h24)+' in the first 24 h':''],
  st&&st.peak?[fmt(st.peak),'live peak',st.peak_at?'at '+ist(st.peak_at,{hour:'numeric',minute:'2-digit'}):'']:null,
  st&&st.avg?[fmt(st.avg),'average viewers','while live']:null, st&&st.hw?[fmt(st.hw),'hours watched live','']:null,
  v.concurrent?[fmt(v.concurrent),'watching now','']:null,
  [fmt(v.likes),'likes',lr!=null?lr.toFixed(1)+'% of views':''],v.comments||!v.live?[fmt(v.comments),'comments',er!=null?er.toFixed(2)+'% engagement':'']:null,
  v.secs?[dur(v.secs),v.live?'stream length':'length','']:null,
  v.at&&v.at.d7!=null?[fmt(v.at.d7),'views after 7 days','']:null, v.at&&v.at.d30!=null?[fmt(v.at.d30),'views after 30 days','']:null].filter(Boolean);
 const ranks=[];const dr=v.day_rank||{};
 if(dr.india&&dr.india[1]>1)ranks.push([`#${full(dr.india[0])}`,`of ${full(dr.india[1])} ${v.short?'Shorts':'videos and streams'} posted in India that day`,`by views · ${esc(v.day)}`]);
 if(dr.world&&dr.world[1]>1)ranks.push([`#${full(dr.world[0])}`,`of ${full(dr.world[1])} ${v.short?'Shorts':'videos and streams'} we track worldwide that day`,`by views · ${esc(v.day)}`]);
 if(v.usual&&v.usual.x!=null)ranks.push([`${v.usual.x}x`,`${esc(v.name)}'s usual ${v.short?'Short':v.live?'stream':'video'}`,`median of ${v.usual.n} in the 30 days before: ${fmt(v.usual.median)} views`]);
 const L=(v.linked||[]).map(x=>`<a class="row" href="${RP}/ch/${encodeURIComponent(x.sid)}">${av(x.logo,x.name)}<span></span><span><div class="t">${esc(x.name)}<span class="pf ${esc(x.platform)}">${PFN[x.platform]||''}</span></div><div class="s">Same creator</div></span><span></span></a>`).join('');
 const thumb=isYt?`https://i.ytimg.com/vi/${encodeURIComponent(v.vid)}/hqdefault.jpg`:'';
 A.innerHTML=`<div class="vtop">
  <div>${isYt?`<div style="position:relative;aspect-ratio:16/9;background:#000;border:1px solid var(--line)" id="pl"><img src="${thumb}" alt="" style="width:100%;height:100%;object-fit:cover;opacity:.9" referrerpolicy="no-referrer"><button id="play" aria-label="Play" style="position:absolute;inset:0;margin:auto;width:64px;height:64px;border-radius:50%;border:0;background:rgba(182,242,58,.92);cursor:pointer"></button></div>`:''}</div>
  <div><div>${kind}${v.game?`<span class="muted" style="font-size:12px">${esc(v.game)}</span>`:''}</div><h1 style="text-transform:none;font-size:28px">${esc(v.title)}</h1>
   <a class="row" style="border:0;grid-template-columns:40px minmax(0,1fr)" href="${RP}/ch/${encodeURIComponent(v.sid)}">${av(v.logo,v.name)}<span><div class="t">${esc(v.name)}<span class="pf ${isYt?'youtube':esc(v.platform)}">${PFN[v.platform]||'YouTube'}</span></div><div class="s">${v.ts?(v.live?'Went live ':'Posted ')+ist(v.ts)+' IST':''}</div></span></a>
   <div class="muted" style="font-size:12px">${v.url?`<a href="${esc(v.url)}" target="_blank" rel="noopener" style="color:var(--lime);text-decoration:none">Open on ${PFN[v.platform]||'YouTube'} &gt;</a>`:''}${v.tracked===false?' · read from YouTube just now; history starts once the channel is tracked':''}</div></div></div>
  <div class="kpis" style="margin-top:14px">${K.map(k=>`<div class="k"><b>${k[0]}</b><span>${k[1]}</span>${k[2]?`<small>${k[2]}</small>`:''}</div>`).join('')}</div>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;margin-top:12px">
   ${st?`<div class="card"><h2>Live viewers<span class="r">${st.start?ist(st.start)+' to '+ist(st.end||Date.now()/1000,{hour:'numeric',minute:'2-digit'}):''}</span></h2><div class="chart" id="c1"></div><div class="ax" id="a1"></div></div>`:''}
   <div class="card"><h2>Views since ${v.live?'it went live':'it was posted'}</h2><div class="chart" id="c2"></div><div class="ax" id="a2"></div></div>
   ${ranks.length?`<div class="card"><h2>Where it ranks</h2>${ranks.map(r=>`<div class="row" style="grid-template-columns:64px minmax(0,1fr)"><span class="vv" style="text-align:left;font-size:22px;font-weight:700">${r[0]}</span><span><div class="t">${r[1]}</div><div class="s">${r[2]}</div></span></div>`).join('')}</div>`:''}
   ${L?`<div class="card"><h2>Same creator on other platforms</h2>${L}</div>`:''}
  </div>`;
 const tm={hour:'numeric',minute:'2-digit'};
 if(st)line(document.getElementById('c1'),v.curve,{col:'var(--red)',axis:'a1',lab:t=>ist(t,tm),mark:st.peak_at&&st.peak?[Math.min(Math.max(st.peak_at,(v.curve||[[0]])[0][0]),((v.curve||[]).slice(-1)[0]||[st.peak_at])[0]),st.peak]:null,empty:'The viewer line is kept for streams from the last few days.'});
 let H=(v.hist||[]).filter(h=>h[1]!=null).map(h=>[h[0],h[1]]);if(v.ts&&H.length&&H[0][0]-v.ts<6*3600)H=[[v.ts,0],...H];
 const span=H.length?H[H.length-1][0]-H[0][0]:0;
 line(document.getElementById('c2'),H,{col:'var(--purple)',axis:'a2',lab:t=>span<3*86400?ist(t):ist(t,{day:'numeric',month:'short'}),empty:'The curve fills in from the next checks (every 3 hours in the first 2 days).'});
 const pb=document.getElementById('play');if(pb)pb.onclick=()=>{document.getElementById('pl').innerHTML=`<iframe src="https://www.youtube.com/embed/${encodeURIComponent(v.vid)}?autoplay=1&playsinline=1" style="position:absolute;inset:0;width:100%;height:100%;border:0" allow="autoplay; encrypted-media; fullscreen; picture-in-picture" allowfullscreen></iframe>`}}
render(D);
if(D&&(D.stream&&D.stream.live_now||D.now_live))setInterval(()=>fetch('/api/v/'+encodeURIComponent(VID)).then(r=>r.json()).then(render).catch(()=>{}),60000);
</script></body></html>"""

_CHARTS = r"""
<div class="crumb"><a href="__RP__">__WHERECAP__</a> / CHARTS</div>
<h1>Daily charts <span style="color:var(--purple)" id="dname"></span></h1>
<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0 12px">
 <div class="seg" id="plat"></div>
 <div class="seg"><a href="#" id="prev">&lt; DAY</a><input type="date" id="pick" style="background:var(--card);border:0;color:var(--ink);font:500 14px Barlow,system-ui,sans-serif;padding:6px;color-scheme:dark"><a href="#" id="next">DAY &gt;</a></div>
 <form id="go" style="display:flex;margin-left:auto;flex:1;min-width:220px;max-width:380px"><input id="url" placeholder="Paste any YouTube link for its page" style="flex:1;min-width:0;background:var(--card);border:1px solid var(--line);color:var(--ink);font:14px Barlow,system-ui,sans-serif;padding:7px 10px"><button class="seg" style="border:1px solid var(--line);background:var(--lime);color:#0b0b12;font:700 13px Barlow,system-ui,sans-serif;padding:0 14px;cursor:pointer">Open</button></form>
</div>
<div id="grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:12px;align-items:stretch"><div class="empty">Loading...</div></div>
<div class="note" id="note"></div>
</div>
<script>
const RP=__RPJ__,REGION=__REGIONJ__,TODAY=__TODAYJ__;let DAY=__DAYJ__,PLAT=new URLSearchParams(location.search).get('p')||'all',J=__DATA__;
__JS__
const OPEN={};
const card=(id,title,cap,rows,fn,empty)=>{const o=OPEN[id],show=o?rows:rows.slice(0,10);return `<div class="card" style="display:flex;flex-direction:column"><h2>${title}</h2><div class="s" style="margin:-6px 0 6px;-webkit-line-clamp:2;min-height:32px">${cap}</div><div style="flex:1">${rows.length?show.map(fn).join(''):`<div class="empty">${empty}</div>`}</div>${rows.length>10?`<button class="more" data-open="${id}">${o?'Show top 10':'See all '+rows.length}</button>`:''}</div>`};
const rk=i=>`<span class="rk${i<3?' r'+(i+1):''}">${i+1}</span>`;
function vrow(x,i){const k=x.short?'<span class="tag sh">SHORT</span>':x.live?'<span class="tag was">WAS LIVE</span>':'<span class="tag up">VIDEO</span>',yt=/^yt:/.test(x.sid);
 const th=yt?`<img class="th" src="https://i.ytimg.com/vi/${encodeURIComponent(x.vid)}/mqdefault.jpg" alt="" loading="lazy" referrerpolicy="no-referrer">`:av(x.logo,x.name);
 return `<a class="row v" href="${RP}/v/${encodeURIComponent(x.vid)}">${rk(i)}${th}<span><div class="t">${esc(x.title)}</div><div class="s">${k}${esc(x.name)}<span class="pf ${esc(x.platform)}">${PFN[x.platform]||''}</span></div></span><span class="vv">${fmt(x.views)}<small>views</small></span></a>`}
function crow(x,i,val,lab,sub){return `<a class="row" href="${RP}/ch/${encodeURIComponent(x.sid)}">${rk(i)}${av(x.logo,x.name)}<span><div class="t">${esc(x.name)}<span class="pf ${esc(x.platform||'youtube')}">${PFN[x.platform||'youtube']}</span></div><div class="s">${sub}</div></span><span class="vv">${val}<small>${lab}</small></span></a>${x.spread_days?`<div class="warn">YouTube held this channel's view count for ${x.spread_days} days and added it at once: shown per day.</div>`:''}`}
function render(){const g=document.getElementById('grid');
 const dn=new Date(DAY+'T00:00:00+05:30').toLocaleDateString('en-IN',{timeZone:'Asia/Kolkata',weekday:'short',day:'numeric',month:'short',year:'numeric'});
 document.getElementById('dname').textContent=dn;document.title='Daily charts '+dn+' | '+document.title.split('|').pop();
 document.getElementById('pick').value=DAY;document.getElementById('pick').max=TODAY;
 document.getElementById('plat').innerHTML=[['all','ALL'],['youtube','YOUTUBE'],['twitch','TWITCH'],['kick','KICK']].map(([v,l])=>`<a href="?p=${v}" data-p="${v}" class="${v===PLAT?'on':''}">${l}</a>`).join('');
 if(!J){g.innerHTML='<div class="empty">Loading '+dn+'...</div>';return}
 if(J.error||!J.day){g.innerHTML='<div class="empty">Still building this day\'s charts. Trying again in a few seconds...</div>';setTimeout(load,8000);return}
 const C=[card('v','Most viewed posted this day','Videos and streams first posted on '+dn+', by views now.',J.videos||[],vrow,'Nothing recorded for this day.'),
  card('p','Biggest live peaks','Most people watching one stream at once that day.',J.peaks||[],(x,i)=>crow(x,i,fmt(x.peak_range),'peak',esc(x.game||x.category||'')),'No live streams recorded.'),
  card('h','Most hours watched live','Hours watched across all of the channel\'s streams that day.',J.hours||[],(x,i)=>crow(x,i,fmt(x.live_range)+'h','watched',(x.avg_range?fmt(x.avg_range)+' average · ':'')+esc(x.game||'')),'No live streams recorded.')];
 if(PLAT==='all'||PLAT==='youtube'){C.push(card('g','YouTube channels gaining most views','Views gained on all their videos that day.',J.growth||[],(x,i)=>crow(x,i,'+'+fmt(x.views_day),'views',esc(x.topic||'YouTube')+(x.subs_day?' · '+(x.subs_day>0?'+':'')+fmt(x.subs_day)+' subs':'')),'Fills in after two daily readings.'),
  card('s','Most subscribers gained','YouTube rounds subscriber counts (to 3 digits), so big channels move in steps.',J.subs||[],(x,i)=>crow(x,i,'+'+fmt(x.subs_day),'subs',fmt(x.subs)+' subscribers'),'Fills in after two daily readings.'),
  card('sh','Most viewed Shorts','Shorts posted on '+dn+', by views now.',J.shorts||[],vrow,'No Shorts recorded for this day.'))}
 g.innerHTML=C.join('');
 document.getElementById('note').innerHTML=(J.frozen?'This day is final: stored '+ist(J.frozen_at||J.updated)+' IST. ':'Updating through the day. ')+'Views come from YouTube\'s API (every 3 hours for new posts), live numbers from this site\'s own readings of YouTube, Twitch and Kick. Each date keeps its own page: '+location.origin+RP+'/charts/'+DAY}
async function load(){J=null;render();history.replaceState(null,'',RP+'/charts'+(DAY===TODAY?'':'/'+DAY)+(PLAT==='all'?'':'?p='+PLAT));
 try{const r=await fetch('/api/charts?'+new URLSearchParams({day:DAY,region:REGION,p:PLAT}));J=r.ok?await r.json():{}}catch(e){J={}}render()}
const shift=n=>{const d=new Date(DAY+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);const s=d.toISOString().slice(0,10);if(s<=TODAY){DAY=s;load()}};
document.getElementById('prev').onclick=e=>{e.preventDefault();shift(-1)};document.getElementById('next').onclick=e=>{e.preventDefault();shift(1)};
document.getElementById('pick').onchange=e=>{if(e.target.value&&e.target.value<=TODAY){DAY=e.target.value;load()}};
document.getElementById('grid').onclick=e=>{const b=e.target.closest('[data-open]');if(b){OPEN[b.dataset.open]=!OPEN[b.dataset.open];render()}};
document.getElementById('plat').onclick=e=>{const a=e.target.closest('[data-p]');if(a){e.preventDefault();PLAT=a.dataset.p;load()}};
document.getElementById('go').onsubmit=e=>{e.preventDefault();const s=document.getElementById('url').value.trim(),m=s.match(/(?:v=|youtu\.be\/|shorts\/|live\/|embed\/)([A-Za-z0-9_-]{11})/)||s.match(/^([A-Za-z0-9_-]{11})$/);if(m)location.href=RP+'/v/'+m[1];else document.getElementById('url').value='Not a YouTube video link'};
if(J)render();else load();
</script></body></html>"""


def _page(region: str, title: str, desc: str, body: str, path: str, charts_on=False, og="") -> str:
    region = "in" if region == "in" else "global"
    rp = "/india" if region == "in" else "/global"
    return (_HEAD + body).replace("__TITLE__", html.escape(title)).replace("__DESC__", html.escape(desc)) \
        .replace("__OGIMG__", f'<meta property="og:image" content="{html.escape(og)}">' if og else "") \
        .replace("__BRAND__", html.escape(eventpage.BRAND)).replace("__HOME__", rp).replace("__RP__", rp) \
        .replace("__RPJ__", json.dumps(rp)).replace("__REGIONJ__", json.dumps(region)) \
        .replace("__GURL__", "/global" + path).replace("__IURL__", "/india" + path) \
        .replace("__GON__", "on" if region == "global" else "").replace("__ION__", "on" if region == "in" else "") \
        .replace("__CON__", "on" if charts_on else "").replace("__WHERECAP__", "INDIA" if region == "in" else "WORLDWIDE") \
        .replace("__JS__", _JS_COMMON)


def _safe_json(d) -> str:
    return json.dumps(d, separators=(",", ":"), default=str).replace("</", "<\\/")


def video_html(vid: str, region: str) -> tuple:
    d = video(vid)
    t = (d.get("title") or "Video") + (f" by {d['name']}" if d.get("name") else "")
    desc = (f"{d.get('views') or 0:,} views" + (f", live peak {d['stream']['peak']:,}" if (d.get("stream") or {}).get("peak") else "")
            + ". Views over time, where it ranks that day, and the creator's other platforms.") if d else "Video stats"
    og = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if VID_RX.fullmatch(vid) else ""
    page = _page(region, f"{t} | stats | {eventpage.BRAND}", desc, _VIDEO, f"/v/{vid}", og=og) \
        .replace("__VID__", json.dumps(vid)).replace("__DATA__", _safe_json(d or None))
    return page, bool(d)


def charts_html(day: str, region: str, plat: str) -> str:
    today = datetime.now(events.REPORT_TZ).strftime("%Y-%m-%d")
    hit = _SWR.get(f"c:{day}:{region}:{plat}")
    d = hit[1] if hit else None                 # ready data inline; else the page loads it (never waits on a build)
    return _page(region, f"Daily charts {day} {'India' if region == 'in' else 'worldwide'} | {eventpage.BRAND}",
                 "Most viewed videos, biggest live peaks, hours watched, and fastest-growing YouTube channels, every day, on YouTube, Twitch and Kick.",
                 _CHARTS, "/charts" + ("" if day == today else "/" + day), charts_on=True) \
        .replace("__DAYJ__", json.dumps(day)).replace("__TODAYJ__", json.dumps(today)).replace("__DATA__", _safe_json(d))
