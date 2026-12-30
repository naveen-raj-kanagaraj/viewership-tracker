"""Event dashboard (Esports-Charts style): one self-contained page that updates itself, plus a PNG chart for Telegram.

Only streams that are live right now are listed; ended streams only count toward the historical totals (peak, by day).
"""
import html
import io
import json
import re
import os
import threading
import time
from datetime import datetime

from tracker import events

REFRESH_SEC = 2
_cache = {}
_cache_lock = threading.Lock()


def _fmt_ts(ts):
    return datetime.fromtimestamp(ts, events.REPORT_TZ).strftime("%d %b %H:%M")


def _thin(rows, limit):
    step = max(1, len(rows) // limit)
    out = rows[::step]
    if rows and out[-1] is not rows[-1]:
        out.append(rows[-1])
    return out


BRAND = os.getenv("EVENT_BRAND", "letsgrowesports")
BRAND_URL = os.getenv("EVENT_BRAND_URL", "https://letsgrowesports.com")
SITE_URL = (os.getenv("EVENT_PUBLIC_URL") or "https://live.letsgrowesports.com").rstrip("/")   # the site's own address
SOCIAL = [("X", "https://x.com/letsgrowesports", "@letsgrowesports"),
          ("Instagram", "https://www.instagram.com/letsgrowesports.igc/", "@letsgrowesports.igc")]


HEAVY = ("series_all", "series_recent", "wp_series", "spark")


def live_data(key: str = None) -> dict:
    """What the page polls every few seconds: numbers + live streams + the last ~3 minutes of every graph (a few KB)."""
    d = data(key)
    out = {k: v for k, v in d.items() if k not in HEAVY}
    out["tail"] = (d.get("series_recent") or [])[-90:]
    ev = events.get(key)
    _overlay(out, ev)
    out["wp_tail"] = events.stream_tail(ev["key"], [w["vid"] for w in out.get("wp", [])]) if ev and out.get("official_live") else {}
    return out


def _overlay(out: dict, ev: dict, light: bool = False):
    """The full stats are rebuilt every few seconds from the database; the numbers that must move every 2 seconds
    (watching now, the split, each live stream, the last minutes of the graph, 'updated') come straight from the
    live counter's memory, so the page never shows DELAYED because a database read or write was slow."""
    if not ev:
        return
    k = ev["key"]
    mt = list(events._MEMT.get(k) or [])
    mr = events._MEMROWS.get(k)
    if not mt or time.time() - mt[-1][0] > 20:
        return
    last = mt[-1]
    newer = [[t[0], t[1], t[3], t[4], t[5]] for t in mt if not out["tail"] or t[0] > out["tail"][-1][0]]   # ts, total, official, watch, community
    out["tail"] = (out["tail"] + newer)[-90:]
    out["updated"] = last[0]
    out["official_live"] = True
    out["method"] = out.get("method") or events._FASTSTATE.get("method", "")
    if mr and time.time() - mr[0] < 20:
        t_end = time.time() + 1.0            # 13 Dec: looking up 190 new streams one by one (India check) took minutes
        cur = {r["vid"]: r["viewers"] for r in mr[1]}
        live = []
        for x in out.get("live") or []:
            if x["vid"] in cur and cur[x["vid"]] > 0:     # ended or nobody watching: not in the live list
                live.append({**x, "viewers": cur.pop(x["vid"])})
        for r in mr[1]:                          # streams the full stats haven't caught up with yet
            if r["vid"] in cur and r["viewers"] > 0:
                light = light or time.time() > t_end
                live.append({"vid": r["vid"], "channel": r.get("channel", ""), "title": r.get("title", ""), "kind": r["kind"],
                             "platform": events.platforms.platform_of(r["vid"]), "viewers": r["viewers"],
                             "url": events.yt_link(r["vid"]), "logo": "" if light else events.avatar(r.get("channel_id", "")),
                             "in": int(events.stream_india(r["vid"], r.get("channel_id", ""), r.get("title", ""), r.get("channel", ""), k))
                             if out.get("split_in") and not light else 0,
                             "who": (events.who_map(k).get(events.stream_sid(r["vid"], r.get("channel_id", ""))) or r["vid"])
                             if out.get("split_in") and not light else r["vid"]})
        out["live"] = sorted(live, key=lambda x: -x["viewers"])
        if out.get("wp"):
            out["wp"] = [{**w, "viewers": next((r["viewers"] for r in mr[1] if r["vid"] == w["vid"]), w["viewers"]),
                          "peak": max(w.get("peak", 0), next((r["viewers"] for r in mr[1] if r["vid"] == w["vid"]), 0))}
                         for w in out["wp"]]
    if last[1] > (out.get("peak") or 0):          # a new all-time peak shows at once, not at the next full rebuild
        out["peak"] = last[1]
        out["peak_when"] = events._when(last[0])
    out["peak_official"] = max(out.get("peak_official") or 0, last[3])
    out["peak_watch"] = max(out.get("peak_watch") or 0, last[4])


def light_live(payload: dict, key: str) -> dict:
    """The last full answer with the live numbers from the counter's memory only (no database, no lookups): served
    when the full answer is being made too slowly (13 Dec, PMGC final: the page's numbers stood 8 minutes old while
    the counter kept counting)."""
    ev = events.get(key)
    out = dict(payload)
    out["tail"] = list(out.get("tail") or [])
    _overlay(out, ev, light=True)
    if ev and out.get("official_live"):
        out["wp_tail"] = events.stream_tail(ev["key"], [w["vid"] for w in out.get("wp", [])])
    out["now"] = time.time()
    return out


def series_data(key: str = None) -> dict:
    d = data(key)
    return {k: d.get(k) for k in HEAVY}


def data(key: str = None) -> dict:
    """Everything the page shows, as JSON. Cached ~1.5s so many open tabs don't recompute stats."""
    ev = events.get(key)
    if not ev:
        return {"name": "No event", "ticks": 0, "now": time.time()}
    with _cache_lock:
        hit = _cache.get(ev["key"])
        on_air = bool(events._LIVE.get(ev["key"]))   # streams live now: never the 30-minute copy (11 Dec, finals day)
        new = bool(hit) and _has_new(ev["key"], hit)
        ttl = 6 if hit and (hit[1].get("official_live") or on_air) else (_still_ttl(hit[1]) if hit and hit[1].get("_still") and not new else 30)
        slow = 3 * _BUILD_S.get(ev["key"], 0)
        ttl = max(ttl, min(slow, NEW_MAX) if new else slow)   # 11 Dec: PMGC's full stats (10 days of readings) take long to
                                                         # build; rebuilding them back to back kept the server busy and
                                                         # the live numbers slow. Live numbers come from memory anyway.
        if hit and time.time() - hit[0] < ttl:   # live numbers come from memory (_overlay); an event with no new readings
                                                 # since the last build is rebuilt every 30 minutes, not every 30 s
            return _settled({**hit[1], "now": time.time()}, ev["key"])
        if hit:                                  # any copy, however old: answer now, rebuild in the background (26 Nov,
            if ev["key"] not in _REFRESHING:     # PMGC Day 1: a 5-minute-old copy made every request rebuild the stats
                _REFRESHING.add(ev["key"])       # itself, each one waiting on the database, and the site stopped loading)
                threading.Thread(target=_refresh, args=(ev["key"],), daemon=True).start()
            return _settled({**hit[1], "now": time.time()}, ev["key"])
        disk = _disk_load(ev["key"])             # after a restart: the copy saved on disk, while the first build runs
        if disk:                                 # (27 Nov: a cold build took minutes and the PMGC page was blank)
            _cache[ev["key"]] = (0, disk)
            if ev["key"] not in _REFRESHING:
                _REFRESHING.add(ev["key"])
                threading.Thread(target=_refresh, args=(ev["key"],), daemon=True).start()
            return _settled({**disk, "now": time.time()}, ev["key"])
    lk = _cold_lock(ev["key"])                   # nothing in memory or on disk: one request builds, the rest wait for it
    with lk:
        hit = _cache.get(ev["key"])
        if hit:
            return _settled({**hit[1], "now": time.time()}, ev["key"])
        return _build(ev)


def _cold_lock(key):
    with _cache_lock:
        return _COLD.setdefault(key, threading.Lock())


_COLD = {}
STILL_TTL = 1800
OLD_TTL = 3 * 3600                  # no reading for a day: a finished event's copy is only rebuilt every 3 hours
NEW_MAX = 180                       # an event with readings newer than its copy never waits longer than this
LIVE_SLOTS = threading.BoundedSemaphore(2)    # 27 Dec: rebuilds of finished events (PMGC, CEGC: many minutes each) held both
                                              # slots all evening and Skyesports Championship's page stood at 17,219 from
                                              # 5:28 PM while the counter reached 51,798: events with new readings have their own
REBUILD_MAX = threading.BoundedSemaphore(1)   # 9 Dec: 11 event pages rebuilt at once (each reads every sample of its event),
                                              # with bots walking the event pages: gigabytes held at the same time


def _still_ttl(d: dict) -> float:
    return OLD_TTL if time.time() - (d.get("updated") or 0) > 86400 else STILL_TTL


def _has_new(key: str, hit) -> bool:
    """Readings the copy (made at, stats) doesn't have yet: on air now, counted since, or a recent event's copy from
    the disk after a restart (the counter's memory is empty then)."""
    if not hit or events._LIVE.get(key):
        return True
    seen = hit[1].get("updated") or 0
    mt = events._MEMT.get(key)
    return bool(mt and mt[-1][0] > seen + 5) or (not hit[0] and time.time() - seen < 2 * 86400)


def _fixes(key: str) -> list:
    fx = events.PRESETS.get(key, {}).get("peak_fix")
    return [] if not fx else [fx] if isinstance(fx, dict) else list(fx)


def peak_fix(key: str, out: dict) -> dict:
    """Peaks set by the owner (preset "peak_fix": one or a list of {"peak", "date" YYYY-MM-DD, "src"}) where the
    tracker measured less: Esports Charts also reads Facebook, SOOP, VK and CHZZK, and more TikTok (11 Dec: PMGC 752K on
    27 Nov, tracker 594K; 12 Dec: 1,021,380 on 11 Dec, tracker 836K). Shown as that day's and the event's peak, with the
    date and the source (no time: the source gives the day). A higher live reading still wins. Also: hours watched /
    average / airtime from the same source (preset "totals_fix"), and each stream's peak from both readers."""
    for fx in _fixes(key):
        v = int(fx["peak"])
        dlabel = datetime.strptime(fx["date"], "%Y-%m-%d").strftime("%a %d %b")
        lab = dlabel                              # no source named on the site (owner, 12 Dec)
        if v >= (out.get("peak") or 0):
            out["peak"], out["peak_when"] = v, lab
        for d in out.get("days") or []:
            if d.get("date") == fx["date"]:
                if v > (d.get("peak") or 0):
                    d.update(peak=v, at="")
                if d.get("peak") == v:
                    _scale_split(d.get("split"), v, out)
        lb = out.get("last_broadcast")
        if lb and lb.get("start") and datetime.fromtimestamp(lb["start"], events.REPORT_TZ).strftime("%Y-%m-%d") == fx["date"] \
                and v >= (lb.get("peak") or 0) and (lb.get("peak") or 0) >= .2 * v:
            # only the broadcast the fix is about: 14 Dec, a stray late-night session (peak 891, from 11:51 PM on the
            # 13th) was shown as "16,44,359 across 26 streams, official 7.3K (0%)"
            lb["peak"], lb["peak_when"] = v, dlabel
            _scale_split(lb.get("split"), v, lb)
        sm = out.get("summary")
        if sm:
            if v >= (sm.get("peak") or 0):
                sm["peak"], sm["peak_when"] = v, lab
            for d in sm.get("day_rows") or []:
                if d.get("day") == dlabel and v > (d.get("peak") or 0):
                    d["peak"] = v
            if sm.get("best_day") is None or v > sm["best_day"].get("peak", 0):
                sm["best_day"] = {"day": dlabel, "peak": v}
    sm = out.get("summary")
    if sm and sm.get("_tfix") and sm.get("avg"):
        out["avg"] = sm["avg"]                       # one average on the page
    tf_ = events.PRESETS.get(key, {}).get("totals_fix")
    sm = out.get("summary")
    if sm:
        sm.pop("totals_src", None)
    if tf_ and sm and not sm.get("_tfix"):
        # their total as of their reading, plus what the tracker added since (the event keeps going)
        if tf_.get("abs"):                       # set in /admin/tools/numbers: the final totals as given
            h, a = int(tf_["hours"]), float(tf_.get("airtime_h") or sm.get("airtime_h") or 0)
        else:
            h = int(tf_["hours"]) + max(0, (sm.get("hours") or 0) - int(tf_.get("base_hours") or 0))
            a = float(tf_["airtime_h"]) + max(0.0, (sm.get("airtime_h") or 0) - float(tf_.get("base_airtime_h") or 0))
        if h > (sm.get("hours") or 0):
            sm.update(hours=h, airtime_h=round(a, 1), avg=round(h / max(a, 0.1)), _tfix=1)
    _stream_fix(out)
    return out


def _scale_split(sp: dict, v: int, host: dict = None):
    """Official / watch party / community at a corrected peak: the tracker's split at its own peak scaled to the
    corrected number, so the parts add up to the peak shown (12 Dec: peak 1,021,380, split 270,285 + 566,172 =
    836,457). The event's best official / watch-party peaks are raised to at least those parts."""
    if not sp:
        return
    ks = [k for k in ("official", "watch", "community") if sp.get(k)]
    tot = sum(sp[k] for k in ks)
    if not tot or tot >= v:
        return
    done = 0
    for k in ks[:-1]:
        sp[k] = round(sp[k] * v / tot)
        done += sp[k]
    sp[ks[-1]] = v - done
    if host is not None:
        for k, pk in (("official", "peak_official"), ("watch", "peak_watch")):
            if sp.get(k) and (host.get(pk) or 0) < sp[k]:
                host[pk] = sp[k]


_VSP = {}


def _vsp(vids) -> dict:
    """{vid: the scan's peak of that stream (sc_vstreams)}, cached 10 minutes."""
    vids = {v for v in vids if v}
    need = [v for v in vids if v not in _VSP or time.time() - _VSP[v][0] > 600]
    if need:
        try:
            from tracker import scene, store as _st
            got = {}
            with _st.reading():
                c = scene._db()
                for k in range(0, len(need), 500):
                    part = need[k:k + 500]
                    for vid, pk in c.execute(f"SELECT vid, peak FROM sc_vstreams WHERE vid IN ({','.join('?' * len(part))})", part):
                        got[vid] = pk or 0
            for v in need:
                _VSP[v] = (time.time(), got.get(v, 0))
        except Exception as e:
            print(f"Stream peaks: {str(e)[:100]}")
    return {v: (_VSP.get(v) or (0, 0))[1] for v in vids}


def _vid_of(x: dict) -> str:
    if x.get("vid"):
        return x["vid"]
    m = re.search(r"(?:youtu\.be/|[?&]v=)([A-Za-z0-9_-]{11})", x.get("url") or "")
    return m.group(1) if m else ""


def raise_peaks(items: list, f: str = "peak"):
    """Each stream's peak: the higher of the tracker's readings and the scan's (within 1.5x)."""
    sp = _vsp(_vid_of(x) for x in items)
    for x in items:
        cur, v = x.get(f) or 0, sp.get(_vid_of(x), 0)
        if cur and cur < v <= 1.5 * cur:
            x[f] = v


def _stream_fix(out: dict):
    """A stream's peak is the higher of the event tracker's 30-second readings and the scan's reading of the same video
    (sc_vstreams), when within 1.5x (12 Dec: Snax's Day 1 showed 375,464 here and 417,921 on his channel and video
    pages: YouTube showed 417,921 at 18:28 between the tracker's readings)."""
    sm = out.get("summary") or {}               # every time (cheap, cached): copies kept from before a fix get it too
    lists = [((out.get("last_broadcast") or {}).get("streams") or [], "viewers"), (out.get("streams_all") or [], "viewers"),
             (out.get("wp_all") or [], "peak"), (out.get("wp") or [], "peak"), (sm.get("top_peak") or [], "peak"),
             (sm.get("top_hours") or [], "peak"), (sm.get("channels") or [], "peak")]
    if not out.get("live"):
        lists.append((out.get("wp") or [], "viewers"))
    for L, f in lists:
        raise_peaks(L, f)
    for L, f in lists:
        if L is not sm.get("top_hours"):
            L.sort(key=lambda x: -(x.get(f) or 0))
    out["_sfix"] = 1


def now_total(key: str) -> dict:
    """Watching now (live counter's memory) and the event's peak, for small widgets (the home banner)."""
    mt = events._MEMT.get(key) or []
    on = bool(mt) and time.time() - mt[-1][0] < 30
    d = (_cache.get(key) or (0, {}))[1]
    return {"now": int(mt[-1][1]) if on else 0, "on": on, "peak": events.peak_floor(key, d.get("peak") or 0)}


def _safe_fix(key: str, d: dict):
    """Corrections never take a page down (12 Dec: a bug in them gave CEGC's page a 500 for 50 minutes, live)."""
    try:
        peak_fix(key, d)
    except Exception as e:
        print(f"Peak corrections {key}: {type(e).__name__}: {str(e)[:120]}")


def _settled(d: dict, key: str) -> dict:
    _safe_fix(key, d)                         # copies kept from before a correction get it too
    try:
        return _settled_live(d, key)
    except Exception as e:
        print(f"Settled {key}: {type(e).__name__}: {str(e)[:120]}")
        return d


def _settled_live(d: dict, key: str) -> dict:
    """A copy built while the broadcast was on, served after it ended because its rebuild is slow or keeps failing,
    never shows the broadcast as live (28 Nov: the FFWS page showed 12 streams 'live' with the same numbers for two
    hours after the final, while the rebuild was cut off every 2 minutes). Live means readings in the last 10 minutes,
    or the live counter's memory now."""
    if not d.get("official_live") or time.time() - (d.get("updated") or 0) < 600:
        return d
    mt = events._MEMT.get(key)
    if mt and time.time() - mt[-1][0] < 20:
        return d
    return {**d, "official_live": False, "live": [], "wp_tail": {}}


_REFRESHING = set()
DISK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "evcache")
DISK_MAX_AGE = 6 * 3600
DISK_ENDED = 90 * 86400
_DISK_AT = {}


def _disk_path(key: str) -> str:
    return os.path.join(DISK, re.sub(r"[^A-Za-z0-9_-]", "_", key) + ".json")


def _disk_load(key: str):
    p = _disk_path(key)
    try:
        # a finished event's numbers don't change: its copy is good at any age while the rebuild runs (29 Dec: after a
        # restart PGC's page answered nobody for minutes, and crawlers give up long before that)
        if time.time() - os.path.getmtime(p) > (DISK_ENDED if _ended(key) else DISK_MAX_AGE):
            return None
        with open(p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _disk_save(key: str, out: dict):
    """At most once a minute per event, written to a temp file and renamed (never a half-written copy)."""
    now = time.time()
    if now - _DISK_AT.get(key, 0) < 60:
        return
    _DISK_AT[key] = now
    if not out.get("ticks"):
        old = _disk_load(key)                    # an empty build never replaces a copy with readings (12 Dec)
        if old and old.get("ticks"):
            return
    try:
        os.makedirs(DISK, exist_ok=True)
        p = _disk_path(key)
        with open(p + ".tmp", "w") as f:
            json.dump(out, f, default=str, separators=(",", ":"))
        os.replace(p + ".tmp", p)
    except Exception as e:
        print(f"Event page disk copy {key}: {str(e)[:120]}")


def _refresh(key):
    slot = LIVE_SLOTS if _has_new(key, _cache.get(key)) else REBUILD_MAX
    if not slot.acquire(blocking=False):         # no slot free: keep serving the copy, the next request tries again
        _REFRESHING.discard(key)
        return
    try:
        ev = events.get(key)
        if ev:
            _build(ev)
    except Exception as e:
        print(f"Event page data {key}: {str(e)[:120]}")
    finally:
        slot.release()
        _REFRESHING.discard(key)


_BUILD_S = {}


def _build(ev: dict) -> dict:
    t0 = time.time()
    try:
        return _build_inner(ev)
    finally:
        _BUILD_S[ev["key"]] = time.time() - t0


def _build_inner(ev: dict) -> dict:
    st = events.stats(ev["key"])
    try:
        raise_peaks(st.get("channels") or [])                # every list made from these gets the same peak
        raise_peaks((st.get("last_broadcast") or {}).get("streams") or [])
    except Exception as e:
        print(f"Stream peaks {ev['key']}: {str(e)[:120]}")
    out = {"key": ev["key"], "name": ev["name"], "ticks": st.get("ticks", 0), "now": time.time(), "every": events.FAST_SEC,
           "next_start": events.next_start(ev["key"]),
           "links": {k: v for k, v in (ev.get("links") or {}).items()            # no links to other stats sites:
                     if not any(d in v for d in ("liquipedia.", "escharts.", "esportscharts.", "streamscharts."))}}   # people stay here
    split = bool(events.PRESETS.get(ev["key"], {}).get("scene_world"))   # a worldwide event: India / outside India
    inn = (lambda x: int(events.stream_india(x["vid"], x.get("channel_id", ""), x.get("title", ""), x.get("channel", ""), ev["key"]))) if split else (lambda x: 0)
    wm = events.who_map(ev["key"]) if split else {}
    who = lambda x: wm.get(events.stream_sid(x["vid"], x.get("channel_id", ""))) or x["vid"]   # same streamer on YouTube + Kick
    out["split_in"] = split
    if st.get("ticks"):
        live = [{"vid": s["vid"], "channel": s.get("channel", ""), "title": s.get("title", ""), "kind": s["kind"],
                 "platform": events.platforms.platform_of(s["vid"]), "viewers": s["viewers"], "url": events.yt_link(s["vid"]), "logo": events.avatar(s.get("channel_id", "")),
                 "in": inn(s), "who": who(s)}
                for s in st["live_now"]]
        series = [list(t) for t in st["series"]]
        recent = [t for t in series if t[0] >= series[-1][0] - 6 * 3600]
        out.update(
            live=live, method=st.get("method", ""), updated=st["last"]["ts"],
            platforms=[{"platform": x["platform"], "name": x["name"], "peak": x["peak"], "hw": round(x["hw"])}
                       for x in st.get("platforms", [])],
            platform_names=st.get("platform_names") or ["YouTube"],
            peak=st["peak"], peak_when=events._when(st["peak_at"]), avg=round(st["avg_broadcast"]),
            peak_official=st["peak_official"], peak_watch=st["peak_watch"],
            days=[{"day": d["day"], "peak": d["peak"], "avg": round(d["avg_broadcast"]),
                   "at": datetime.fromtimestamp(d["peak_at"], events.REPORT_TZ).strftime("%I:%M %p") if d.get("peak_at") else "",
                   "peak_ts": d.get("peak_at"), "split": d.get("split", {}),
                   "date": datetime.fromtimestamp(d["peak_at"], events.REPORT_TZ).strftime("%Y-%m-%d") if d.get("peak_at") else ""}
                  for d in st["days"]],
            series_all=_thin(series, 1500),
            series_recent=_thin([t for t in recent if t[0] < series[-1][0] - 200], 2400) + [t for t in recent if t[0] >= series[-1][0] - 200], official_live=st.get("official_live", False))
        # every watch party of the whole event, best day each (owner, 30 Nov: Day 1's s8ul_sid was only under 'By day')
        if len(st.get("days") or []) > 1:
            out["wp_all"] = [{"vid": c.get("vid", ""), "channel": c["channel"], "platform": c["platform"], "peak": c["peak"],
                              "avg": round(c.get("avg") or 0), "url": c.get("url", ""),
                              "day": datetime.fromtimestamp(c["peak_at"], events.REPORT_TZ).strftime("%a %d %b") if c.get("peak_at") else "",
                              "logo": events.avatar(c.get("channel_id") or (c.get("vid", "") if events.platforms.is_other(c.get("vid", "")) else ""))}
                             for c in sorted(st.get("channels") or [], key=lambda c: -c["peak"])
                             if c["kind"] != "official" and c["peak"] > 0][:40]
            # every stream of the whole event at its best (owner, 1 Dec: "i dont see sid in this": the streams table
            # showed the last day only)
            out["streams_all"] = [{"vid": c.get("vid", ""), "channel": c["channel"], "kind": c["kind"], "platform": c["platform"],
                                   "viewers": c["peak"], "title": c.get("ptitle") or c.get("title") or "", "url": c.get("url", ""),
                                   "at": datetime.fromtimestamp(c["peak_at"], events.REPORT_TZ).strftime("%a %d %b, %I:%M %p") if c.get("peak_at") else "",
                                   "logo": events.avatar(c.get("channel_id") or (c.get("vid", "") if events.platforms.is_other(c.get("vid", "")) else ""))}
                                  for c in sorted(st.get("channels") or [], key=lambda c: -c["peak"]) if c["peak"] > 0][:100]
        out["summary"] = _summary(ev, st)
        lb = st.get("last_broadcast")
        if lb:
            tf = lambda ts: datetime.fromtimestamp(ts, events.REPORT_TZ)
            today = datetime.now(events.REPORT_TZ).date()
            dd = (today - tf(lb["end"]).date()).days
            dayw = "Today" if dd == 0 else "Yesterday" if dd == 1 else tf(lb["start"]).strftime("%a %d %b")
            out["last_broadcast"] = {
                "day": dayw, "date": tf(lb["start"]).strftime("%a %d %b").upper(),
                "when": f"{dayw}, {tf(lb['start']).strftime('%I:%M %p')} to {tf(lb['end']).strftime('%I:%M %p')} IST",
                "start": lb["start"], "end": lb["end"],
                "peak": lb["peak"], "peak_when": tf(lb["peak_at"]).strftime("%I:%M %p IST"),
                "split": lb["split"], "avg": round(lb.get("avg", 0)),
                "peak_official": lb.get("peak_official", 0), "peak_watch": lb.get("peak_watch", 0),
                "streams": [{"vid": x["vid"], "channel": x["channel"], "title": x["title"], "kind": x["kind"],
                             "platform": x.get("platform", "youtube"),
                             "logo": events.avatar(x.get("channel_id", "")), "avg": x.get("avg", 0),
                             "viewers": x["peak"], "at": tf(x["peak_at"]).strftime("%I:%M %p"), "url": events.yt_link(x["vid"]),
                             "in": inn(x), "who": who(x)}
                            for x in lb["streams"][:300]]}
    if out.get("ticks"):
        if out.get("official_live"):
            pool = [x for x in out["live"] if x["kind"] == "watch party"] or [x for x in out["live"] if x["kind"] != "official"]
            t1 = time.time() + 5
            t0 = datetime.now(events.REPORT_TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()  # today (IST)
        elif out.get("last_broadcast"):
            lb = out["last_broadcast"]
            pool = [x for x in lb["streams"] if x["kind"] == "watch party"] or [x for x in lb["streams"] if x["kind"] != "official"]
            t0, t1 = lb["start"] - 60, lb["end"] + 60
        else:
            pool, t0, t1 = [], 0, 0
        wp = sorted(pool, key=lambda x: -x["viewers"])[:8]
        ser = events.stream_series(ev["key"], [w["vid"] for w in wp], t0, t1)
        peaks = {v: max(p[1] for p in pts) for v, pts in ser.items()}
        out["wp"] = [{"vid": w["vid"], "channel": w["channel"], "viewers": w["viewers"], "url": w["url"], "logo": w.get("logo", ""),
                      "peak": max(peaks.get(w["vid"], 0), w["viewers"])} for w in wp]
        out["wp_series"] = ser
        # small viewer lines for the streams share card: the top 15 streams of every region (owner: a spike graph,
        # average and peak time instead of the blue bar; 15 rows in a story)
        src = out["live"] if out.get("official_live") else (out.get("last_broadcast") or {}).get("streams") or []
        top = sorted(src, key=lambda x: -x["viewers"])
        sv = [x["vid"] for x in top[:15]]
        if out.get("split_in"):
            sv += [x["vid"] for x in top if x.get("in")][:15] + [x["vid"] for x in top if not x.get("in")][:15]
        out["spark"] = events.stream_series(ev["key"], list(dict.fromkeys(sv)), t0, t1, limit=60)
    if events.PRESETS.get(ev["key"], {}).get("roster"):
        out["roster"] = _roster(out)
    _safe_fix(ev["key"], out)
    with _cache_lock:
        prev = _cache.get(ev["key"])
        out["_still"] = bool(prev and prev[1].get("ticks") == out.get("ticks") and not out.get("official_live"))
        _cache[ev["key"]] = (time.time(), out)
    _disk_save(ev["key"], out)
    return out


def _summary(ev: dict, st: dict) -> dict:
    """The whole tournament at a glance, final or still on air (owner, 1 Dec: "if i select a tournament i want the
    complete stats like streamed hours, peak, watch party, who was peak in watch party, viewership share official vs
    watch party ... see how esports charts shows"): peak and when, hours watched, average viewers, airtime, broadcast
    days; official vs watch parties (share of hours watched, each one's own peak); platforms; the top co-streamers by
    peak and by hours watched; the official channels."""
    key = ev["key"]
    ser = st.get("series") or []
    cap = events.POLL_SEC * 3
    kh = {"official": 0.0, "watch": 0.0, "community": 0.0}
    for i, t in enumerate(ser):
        dt = min((ser[i + 1][0] - t[0]) if i + 1 < len(ser) else events.POLL_SEC, cap)
        kh["official"] += (t[2] or 0) * dt / 3600
        kh["watch"] += (t[3] or 0) * dt / 3600
        kh["community"] += (t[4] or 0) * dt / 3600
    hours = st.get("hours_watched") or sum(kh.values())
    ksum = sum(kh.values()) or 1
    tf = lambda ts: datetime.fromtimestamp(ts, events.REPORT_TZ)
    logo = lambda c: events.avatar(c.get("channel_id") or (c.get("vid", "") if events.platforms.is_other(c.get("vid", "")) else ""))
    chans = [c for c in (st.get("channels") or []) if c.get("peak", 0) > 0 and not events.taken_off(key, c)]
    co = [c for c in chans if c["kind"] != "official"]
    wps = [c for c in co if c["kind"] == "watch party"]          # the co-streamer lists: watch parties (not players' POVs)

    def row(c):
        return {"vid": c.get("vid", ""), "channel": c["channel"], "platform": c["platform"], "kind": c["kind"], "logo": logo(c), "url": c.get("url", ""),
                "peak": c["peak"], "hours": round(c.get("hw") or 0), "avg": round(c.get("avg") or 0),
                "day": tf(c["peak_at"]).strftime("%a %d %b") if c.get("peak_at") else ""}
    days = st.get("days") or []
    best = max(days, key=lambda d: d["peak"]) if days else None
    plat_h = sum(p["hw"] for p in st.get("platforms") or []) or 1
    pr = events.PRESETS.get(key, {})
    return {
        "status": "final" if pr.get("ended") else "live" if st.get("official_live") else "ongoing",
        "first": days[0]["day"] if days else "", "last": days[-1]["day"] if days else "", "days": len(days),
        "peak": st.get("peak", 0), "peak_when": tf(st["peak_at"]).strftime("%a %d %b, %I:%M %p IST") if st.get("peak_at") else "",
        "hours": round(hours), "avg": round(st.get("avg") or 0), "airtime_h": round(st.get("airtime_h") or 0, 1),
        "official": {"peak": st.get("peak_official", 0), "hours": round(hours * kh["official"] / ksum),
                     "pct": round(100 * kh["official"] / ksum, 1), "channels": sum(1 for c in chans if c["kind"] == "official")},
        "watch": {"peak": st.get("peak_watch", 0), "hours": round(hours * kh["watch"] / ksum),
                  "pct": round(100 * kh["watch"] / ksum, 1), "channels": sum(1 for c in co if c["kind"] == "watch party")},
        "community": {"hours": round(hours * kh["community"] / ksum), "pct": round(100 * kh["community"] / ksum, 1),
                      "channels": sum(1 for c in co if c["kind"] == "community")},
        "platforms": [{"platform": p["platform"], "name": p["name"], "peak": p["peak"], "hours": round(p["hw"]),
                       "pct": round(100 * p["hw"] / plat_h, 1)} for p in st.get("platforms") or [] if p["hw"] > 0],
        "top_peak": [row(c) for c in sorted(wps, key=lambda c: -c["peak"])[:10]],
        "top_hours": [row(c) for c in sorted(wps, key=lambda c: -(c.get("hw") or 0))[:10]],
        "officials": [row(c) for c in sorted((c for c in chans if c["kind"] == "official"), key=lambda c: -(c.get("hw") or 0))[:8]],
        "channels": [dict(row(c), sid=events.stream_sid(c.get("vid", ""), c.get("channel_id", "")) or c.get("vid", ""),
                          title=c.get("ptitle") or c.get("title") or "")
                     for c in sorted(chans, key=lambda c: -c["peak"])[:200]],
        "best_day": {"day": best["day"], "peak": best["peak"]} if best else None,
        "day_rows": [{"day": d["day"], "peak": d["peak"], "hours": round(d.get("hw") or 0), "avg": round(d.get("avg_broadcast") or d.get("avg") or 0)}
                     for d in days]}


def _roster(out: dict) -> list:
    """Every permitted watch-party streamer: live now / ended (peak this broadcast) / yet to start."""
    n = events._norm
    countdown = bool(out.get("next_start")) and not out.get("official_live")
    live = [x for x in out.get("live", []) if x["kind"] != "official"]
    lb = out.get("last_broadcast") or {}
    done = [] if countdown else [x for x in lb.get("streams", []) if x["kind"] != "official"]
    rows = []
    for token, name, handle in events.roster(out.get("key", "")):
        card = events.channel_card(handle)
        if card.get("name") and token not in n(card["name"]) and n(name)[:5] not in n(card["name"]):
            card = {}
        lv = [x for x in live if token in n(x["channel"])]
        pk = [x for x in done if token in n(x["channel"])]
        logo = card.get("logo") or next((x.get("logo") for x in lv + pk if x.get("logo")), "")
        url = (lv or pk)[0]["url"] if (lv or pk) else (f"https://www.youtube.com/channel/{handle}" if handle and handle.startswith("UC")
                                                        else f"https://www.youtube.com/{handle}" if handle else "")
        r = {"name": name, "logo": logo, "url": url, "vid": (lv or pk or [{}])[0].get("vid", "")}
        if lv:
            r.update(status="live", viewers=sum(x["viewers"] for x in lv), peak=max(x["viewers"] for x in pk) if pk else 0)
            r["peak"] = max(r["peak"], r["viewers"])
        elif pk:
            r.update(status="ended", viewers=0, peak=max(x["viewers"] for x in pk))
        else:
            r.update(status="upcoming", viewers=0, peak=0)
        rows.append(r)
    order = {"live": 0, "ended": 1, "upcoming": 2}
    rows.sort(key=lambda r: (order[r["status"]], -r["viewers"], -r["peak"], r["name"].lower()))
    return rows


PWR = """<link rel="prefetch" href="/predict"><a class="pwb" href="/predict" onclick="return pwGo(event,this.href)"><span class="pwt">// PREDICT &amp; WIN · RESULTS ARE OUT</span><b>SEE WHO WON</b><span class="pws">The top 5 players, every correct answer and how the community voted.</span><i>RESULTS &rarr;</i></a>"""
PWB = """<link rel="prefetch" href="/predict"><a class="pwb" href="/predict" onclick="return pwGo(event,this.href)"><span class="pwt">// NEW · FREE TO PLAY</span><b>PREDICT &amp; WIN</b><span class="pws">Call the BMIC 2026 champion, the PMGC qualifiers, MVP and more. Win free UC, gift cards, vouchers and coupons.</span><i>PLAY NOW &rarr;</i></a>"""


PWC = """<a class="pwb" href="/predict"><span class="pwt">// PREDICT &amp; WIN · PICKS CLOSED</span><b>WHAT THE COMMUNITY PICKED</b><span class="pws">Champion, PMGC qualifiers, top 3, MVP and more. Winners after the finals on Sun 1 Nov.</span><i>SEE RESULTS &rarr;</i></a>"""


HIDE_AT_JS = ("<script>document.querySelectorAll('[data-until]').forEach(e=>{const t=+e.dataset.until*1000,"
              "f=()=>{if(Date.now()>=t)e.remove()};f();setInterval(f,15000)})</script>")


def _pmgc_banner(key) -> str:
    """PMGC 2026 Grand Finals Predict & Win (tracker/pmgcf.py) on the PMGC event page, until the picks lock (owner,
    11 Dec: off the site by itself at 5:30 PM IST; the page itself stays with what everyone predicted). The page copy
    is cached, so the banner also removes itself in the browser at the lock time."""
    if key != "pmgc":
        return ""
    try:
        from tracker import pmgcf
        g = pmgcf.G
        if g.closed():
            return ""
        lock = float(g.settings()["lock"])
    except Exception:
        return ""
    return (f'<a class="pwb" href="/predict/pmgc" data-until="{int(lock)}"><span class="pwt">// FREE TO PLAY · PMGC GRAND FINALS</span>'
            '<b>PREDICT &amp; WIN</b><span class="pws">Call the champion, the top 3, Team SouL\'s finish and chicken dinners, the most '
            f'finishes and the peak. Picks lock {html.escape(g.fmt_ist(lock))}.</span><i>PLAY NOW &rarr;</i></a>' + HIDE_AT_JS)


_WCACHE = [0.0, ""]


def _winners(key) -> str:
    """BMIC Predict & Win winners on the event page, once the owner shows the leaderboard (cached a minute)."""
    from tracker import predict, crowd
    if key == "bmsd":                          # BMSD 2026: from the results saved when BMIC began
        snap = events.store.kv_get("pw_bmsd_crowd") or {}
        try:
            top = (snap.get("winners") or [])[:10] or predict.bmsd_winners(10)
        except Exception as e:
            print(f"BMSD winners: {str(e)[:100]}")
            top = []
        return _winners_html("BMSD 2026", top, "/predict/bmsd")
    if key == "pmgc":
        return _pmgc_winners()
    if key != predict.EVENT_KEY or not predict.game_closed():
        return ""
    if time.time() - _WCACHE[0] < 60:
        return _WCACHE[1]
    out = ""
    try:
        out = _winners_html("BMIC 2026", crowd.winners(10), "/predict")
    except Exception as e:
        print(f"Winners block: {str(e)[:100]}")
    _WCACHE[0], _WCACHE[1] = time.time(), out
    return out


_PWCACHE = [0.0, ""]


def _pmgc_winners() -> str:
    """Both PMGC 2026 Predict & Win games' winners on the PMGC event page: Grand Finals first, then the Gauntlet
    (owner, 14 Dec). Each shows once all its answers are in; cached a minute."""
    if time.time() - _PWCACHE[0] < 60:
        return _PWCACHE[1]
    out = ""
    for mod, name, link in (("pmgcf", "PMGC 2026 Grand Finals", "/predict/pmgc"), ("pmgc", "PMGC 2026 Gauntlet", "/predict/pmgc-gauntlet")):
        try:
            m = __import__("tracker." + mod, fromlist=["x"])
            g = getattr(m, "G", m)
            top = [{**r, "correct": r["right"]} for r in g.winners(10)]
            out += _winners_html(name, top, link)
        except Exception as e:
            print(f"PMGC winners {mod}: {str(e)[:100]}")
    _PWCACHE[0], _PWCACHE[1] = time.time(), out
    return out


def _winners_html(name, top, link) -> str:
    out = ""
    if True:
        if top:
            pod = "".join(f'<div class="wp p{r["rank"]}"><i>#{r["rank"]}</i><a href="https://www.instagram.com/{html.escape(r["handle"])}/" target="_blank" rel="noopener">@{html.escape(r["handle"])}</a><span>{r["pts"]:,} pts · {r["correct"]} right</span></div>' for r in top[:3])
            rest = "".join(f'<div class="wr"><i>#{r["rank"]}</i><a href="https://www.instagram.com/{html.escape(r["handle"])}/" target="_blank" rel="noopener">@{html.escape(r["handle"])}</a><span>{r["pts"]:,} pts</span></div>' for r in top[3:])
            out = (WIN_CSS + f'<div class="pwwin"><div class="lbl">// Predict &amp; Win · results</div><h2>{name} winners</h2>'
                   f'<div class="wps">{pod}</div><div class="wrs">{rest}</div>'
                   f'<a class="wl" href="{link}">Leaderboard &rarr;</a></div>')
    return out


WIN_CSS = """<style>.pwwin{margin-top:12px;border:1px solid rgba(245,196,81,.5);background:linear-gradient(135deg,rgba(245,196,81,.12),rgba(124,92,255,.08));padding:16px}
.pwwin .lbl{font:12px "Barlow Condensed",sans-serif;color:#ff4d5e;letter-spacing:.08em}.pwwin h2{margin:4px 0 12px;font:700 24px "Barlow Condensed",sans-serif;text-transform:uppercase;color:#f5c451}
.wps{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.wp{background:rgba(11,11,18,.6);border:1px solid #262636;padding:12px;display:flex;flex-direction:column;gap:2px;min-width:0}
.wp i{font:700 28px "Barlow Condensed",sans-serif;font-style:normal;color:#f5c451}.wp.p2 i{color:#d7d7e4}.wp.p3 i{color:#e0a46b}
.wp a,.wr a{color:#eeeef5;font-weight:700;text-decoration:none;overflow:hidden;overflow-wrap:anywhere;min-width:0}.wp span,.wr span{color:#8d8ca3;font-size:13px}
.wrs{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:6px 14px;margin-top:10px}.wr{display:grid;grid-template-columns:34px 1fr auto;gap:6px;align-items:center;padding:5px 0;border-bottom:1px solid #262636}
.wr i{font-style:normal;color:#8d8ca3;font:600 15px "Barlow Condensed",sans-serif}
.was{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}.wa{border:1px solid #262636;padding:5px 9px;font-size:13px}.wa span{color:#8d8ca3;font:11px "Barlow Condensed",sans-serif;letter-spacing:.06em;margin-right:6px}.wa b{color:#b6f23a}
.pwwin .wl{display:inline-block;margin-top:12px;color:#b6f23a;font-weight:600;text-decoration:none}
@media(max-width:600px){.wps{grid-template-columns:1fr}.wp{flex-direction:row;align-items:center;gap:10px}.wp i{font-size:22px}.wp span{margin-left:auto;white-space:nowrap}}</style>"""


def _pw_closed() -> bool:
    from tracker import predict
    return predict.game_closed()


# BGMI esports peak concurrent viewers in thousands, [series, 2-digit year, peak K]: the history chart. Events this
# site tracked are added (or raised) from its own numbers by event_peaks().
HIST_BASE = [["LAUNCH", "21", 540], ["BGIS", "21", 460], ["BMPS", "22", 305], ["BMSD", "22", 315], ["BGIS", "23", 235],
             ["BMPS", "23", 201], ["INKR", "23", 178], ["BGIS", "24", 275], ["BMPS", "24", 495], ["BGIS", "25", 485],
             ["BMPS", "25", 320], ["BMSD", "25", 380], ["BMIC", "25", 372], ["BGIS", "26", 578], ["BMPS", "26", 730],
             ["BMSD", "26", 653]]
HIST_NAMES = {"LAUNCH": "BGMI Launch Party", "BGIS": "BGIS", "BMPS": "BMPS", "BMSD": "BMSD", "INKR": "INKR Invitational", "BMIC": "BMIC"}


def bgmi_history() -> list:
    """The history chart's events, newest first: [{series, name, year, peak}] (peak = concurrent viewers)."""
    h = [list(x) for x in HIST_BASE]
    for sr, y, v in event_peaks():
        e = next((x for x in h if x[0] == sr and x[1] == y), None)
        if e:
            e[2] = max(e[2], v)
        else:
            h.append([sr, y, v])
    order = {k: i for i, k in enumerate(x[0] + x[1] for x in HIST_BASE)}
    h.sort(key=lambda x: (-int(x[1]), -order.get(x[0] + x[1], 99)))
    return [{"series": sr, "name": f"{HIST_NAMES.get(sr, sr)} 20{y}", "year": "20" + y, "peak": v * 1000} for sr, y, v in h]


def channel_events(sid: str) -> dict:
    """Tournaments a channel broadcast officially (it's in the preset's official channels), BGMI first, newest first,
    with the peak (official + watch parties) and the split at that moment; plus BGMI's history for BGMI organisers."""
    plat, _, ident = (sid or "").partition(":")
    out = []
    with events.store.reading():
        c = events._db()
        for key, pr in events.PRESETS.items():
            offs = [x.lower() for x in pr.get("official_channels", [])] if plat == "yt" else \
                   [x.lower() for x in ((pr.get(plat) or {}).get("official") or [])]
            if ident.lower() not in offs:
                continue
            r = c.execute("SELECT ts, total, official, watch FROM ev_ticks WHERE event=? ORDER BY total DESC LIMIT 1", (key,)).fetchone()
            span = c.execute("SELECT MIN(ts), MAX(ts), MAX(official), MAX(watch) FROM ev_ticks WHERE event=?", (key,)).fetchone()
            wp = c.execute("SELECT channel, MAX(peak) FROM ev_streams WHERE event=? AND kind='watch party' GROUP BY channel "
                           "ORDER BY 2 DESC LIMIT 3", (key,)).fetchall()
            out.append({"key": key, "name": pr.get("name") or key.upper(), "game": pr.get("game") or "",
                        "ended": bool(pr.get("ended")), "peak": r[1] if r else 0, "peak_at": r[0] if r else None,
                        "official_at_peak": r[2] if r else None, "watch_at_peak": r[3] if r else None,
                        "official_max": span[2] if span else None, "watch_max": span[3] if span else None,
                        "start": span[0] if span else None, "end": span[1] if span else None,
                        "watch_parties": [{"channel": a, "peak": b} for a, b in wp], "url": f"/e/{key}/"})
    out.sort(key=lambda e: (e["game"] != "BGMI", e["start"] is None, -(e["start"] or 0)))
    hist = bgmi_history() if any(e["game"] == "BGMI" for e in out) else []
    return {"events": out, "bgmi_history": hist}


def day_event(sid: str, day: str) -> dict:
    """If the channel was the official broadcaster of a tracked tournament that day (IST): the tournament's numbers
    for the day, official streams plus watch parties, for the live-day share card."""
    from datetime import datetime
    d0 = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp()
    for e in channel_events(sid)["events"]:
        with events.store.reading():
            c = events._db()
            r = c.execute("SELECT ts, total, official, watch FROM ev_ticks WHERE event=? AND ts>=? AND ts<? ORDER BY total DESC LIMIT 1",
                          (e["key"], d0, d0 + 86400)).fetchone()
            if not r or not r[1]:
                continue
            ser = c.execute("SELECT ts, total, official, watch FROM ev_ticks WHERE event=? AND ts>=? AND ts<? ORDER BY ts",
                            (e["key"], d0, d0 + 86400)).fetchall()
            wp = c.execute("""SELECT s.channel, MAX(x.viewers) FROM ev_samples x JOIN ev_streams s ON s.event=x.event AND s.vid=x.vid
                              WHERE x.event=? AND x.ts>=? AND x.ts<? AND s.kind='watch party' GROUP BY s.channel ORDER BY 2 DESC LIMIT 3""",
                           (e["key"], d0, d0 + 86400)).fetchall()
        step = max(1, len(ser) // 400)
        return {"key": e["key"], "name": e["name"], "peak": r[1], "peak_at": r[0], "official": r[2], "watch": r[3],
                "series": [[a, b, o, w] for a, b, o, w in ser[::step]], "watch_parties": [{"channel": a, "peak": b} for a, b in wp]}
    return {}


def event_peaks() -> list:
    """[series, 2-digit year, peak in thousands] of every tracked event with a place in the history chart, measured
    by this site (so a finished event joins the chart by itself)."""
    out = []
    try:
        with events.store.reading():
            c = events._db()
            for key, pr in events.PRESETS.items():
                h = pr.get("hist")
                if not h:
                    continue
                pk = events.peak_floor(key, c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (key,)).fetchone()[0] or 0)
                if pk >= 1000:
                    out.append([h[0], h[1], round(pk / 1000)])
    except Exception:
        pass
    return out


def predict_open() -> bool:
    """The game for the current event (predict.EVENT_KEY) is open unless PREDICT_OPEN_<EVENT>=0."""
    from tracker import predict
    return os.getenv(f"PREDICT_OPEN_{predict.EVENT_KEY.upper()}", "1") == "1"


def _hero(key) -> str:
    """The event's key art with its logo on top (presets with "hero": "<file stem in static/eventlogos>")."""
    h = _preset(key).get("hero")
    if not h:
        return ""
    name = html.escape(_preset(key).get("name", ""))
    return (f'<div class="ehero"><img class="eh-bg" src="/elogo/{h}HERO.webp" alt="{name} key art" width="1600" height="900" fetchpriority="high">'
            f'<img class="eh-lg" src="/elogo/{h}.webp" alt="{name} logo" width="360" height="396"></div>')


EHERO_CSS = """<style>.ehero{position:relative;margin-top:12px;overflow:hidden;border:1px solid var(--line);aspect-ratio:16/7;max-height:380px;width:100%;background:#0b0f3a}
.ehero .eh-bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center 40%}
.ehero .eh-lg{position:absolute;left:16px;bottom:14px;height:36%;width:auto;filter:drop-shadow(0 4px 14px rgba(0,0,0,.6))}
@media(max-width:600px){.ehero{aspect-ratio:16/9}.ehero .eh-lg{height:38%;left:10px;bottom:10px}}</style>"""


def _social() -> str:
    return "".join(f'<a class="soc" href="{html.escape(u, quote=True)}" target="_blank" rel="noopener">'
                   f'<b>{html.escape(n.upper())}</b><span>{html.escape(h)}</span></a>' for n, u, h in SOCIAL)


def build_demo_html(style: str = "v1", logos: dict = None, key: str = "bmsd") -> str:
    """Self-contained page with generated data (no server), for testing the layout and graphs.
    logos: {channel handle: base64 webp} embedded so the demo shows real channel logos offline."""
    R = events.roster(key) or events.ROSTER
    names = {h: n for _, n, h in R if h}
    dl = {names[h]: "data:image/webp;base64," + b for h, b in (logos or {}).items() if h in names}
    if (logos or {}).get("@KRAFTON"):
        dl["KRAFTON INDIA ESPORTS"] = "data:image/jpeg;base64," + logos["@KRAFTON"]
    name = events.PRESETS.get(key, {}).get("name", "BMSD 2026")
    html_ = build_html(key, live=False, style=style).replace("const DEMO=false, DLOGO={}", "const DEMO=true, DLOGO=" + json.dumps(dl))
    return re.sub(r"TITLE='[^']*'", f"TITLE='{name}'", html_, count=1).replace("No event", name)


ELOGO_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "eventlogos")


def _elogos(embed: bool = False) -> dict:
    """Event logos for the history section: served files on the live site, embedded for snapshots and demos."""
    import base64
    out = {}
    for f in sorted(os.listdir(ELOGO_DIR)) if os.path.isdir(ELOGO_DIR) else []:
        k = f.rsplit(".", 1)[0]
        if embed:
            out[k] = "data:image/webp;base64," + base64.b64encode(open(os.path.join(ELOGO_DIR, f), "rb").read()).decode()
        else:
            out[k] = f"elogo/{f}"
    return out


def _preset(key) -> dict:
    """The event's preset with any settings stored on the event itself (track.py new ...) on top."""
    ev = events.get(key)
    if not ev:
        return {}
    return {**events.PRESETS.get(ev["key"], {}), **{f: ev[f] for f in events.SETTINGS if f in ev}}


def _ended(key) -> bool:
    ev = events.get(key)
    return bool(ev and events.PRESETS.get(ev["key"], {}).get("ended"))


def build_html(key: str = None, live: bool = False, style: str = None) -> str:
    """live=True: the page re-reads ./data every REFRESH_SEC seconds. Otherwise a snapshot (e.g. a file sent on Telegram)."""
    d = data(key)
    payload = json.dumps({"name": d.get("name"), "ticks": d.get("ticks", 0), "now": d.get("now")} if live else d).replace("</", "<\\/")
    return (PAGE.replace("__TITLE__", html.escape(d.get("name", "Event")))
                .replace("__DATA__", payload)
                .replace("__LIVE__", "true" if live else "false")
                .replace("__ELOGO__", json.dumps(_elogos(embed=not live)))
                .replace("__CUR__", json.dumps(_preset(key).get("hist") or []))
                .replace("__EVPEAKS__", json.dumps(event_peaks())).replace("__HISTBASE__", json.dumps(HIST_BASE))
                .replace("__GAME__", json.dumps(_preset(key).get("game") or ""))
                .replace("__NEEDOFF__", "false" if _preset(key).get("need_official") is False else "true")
                .replace("__ENDED__", "true" if _ended(key) else "false")
                .replace("__V2__", "true" if (style or os.getenv("EVENT_STYLE", "v1")) == "v2" else "false")
                .replace("__ROSTERN__", json.dumps([n for _, n, _ in (events.roster(key or "") or events.ROSTER)])).replace("__DNAME__", json.dumps(d.get("name") or "Event")).replace("__DSTART__", json.dumps(events.next_start(key) if key else None))
                .replace("__REFRESH__", str(REFRESH_SEC))
                .replace("__SOCIAL__", _social())
                .replace("__PASTEV__", __import__("tracker.pastpage", fromlist=["x"]).widget(_preset(key).get("game") or "BGMI", "in", key))
                .replace("__GAMESLUG__", __import__("tracker.scene", fromlist=["x"]).slug(_preset(key).get("game") or "BGMI"))
                .replace("__GAMENAME__", html.escape(_preset(key).get("game") or "BGMI"))
                .replace("__PWB__", _hero(key) + _pmgc_banner(key) + _winners(key) + ("" if (_ended(key) or not _preset(key).get("predict")) else (PWC if _pw_closed() else PWB) if predict_open() else (PWR if os.getenv("PREDICT_SPLIT", "1") == "1" else "")))
                .replace("__EHCSS__", EHERO_CSS if _preset(key).get("hero") else "")
                .replace("__BRAND__", html.escape(BRAND)).replace("__BRANDURL__", html.escape(BRAND_URL, quote=True))
                .replace("__SITEURL__", SITE_URL).replace("__SK__", __import__("tracker.sharekit", fromlist=["x"]).TAG)
                .replace("__PAGECODE__", json.dumps(_page_code())))

def _page_code() -> str:
    try:
        return __import__("tracker.web", fromlist=["x"])._code()
    except Exception:
        return ""


CROWD = r"""<style>
.cw{margin-top:12px}.cw .sub{color:var(--muted);font-size:12px;margin-top:2px}
.cwg{display:grid;grid-template-columns:repeat(12,1fr);gap:12px;margin-top:12px}.cwq{grid-column:span 4}.cwq.pl{grid-column:span 3}
@media(max-width:1000px){.cwq,.cwq.pl{grid-column:span 6}}@media(max-width:640px){.cwq,.cwq.pl{grid-column:1/-1}}
.cwq{background:var(--card2);border:1px solid var(--line);padding:12px 14px}
.cwq .t{font:12px "Barlow Condensed",sans-serif;color:var(--red);letter-spacing:.04em}
.cwq h3{margin:2px 0 10px;font:700 15px "Barlow",sans-serif}
.cwr{display:grid;grid-template-columns:22px 1fr auto;align-items:center;gap:4px 8px;margin:7px 0}
.cwr .lg{width:22px;height:22px;border-radius:50%;background:var(--card);border:1px solid var(--line);object-fit:cover;display:grid;place-items:center;font:700 9px "Barlow",sans-serif;color:var(--muted)}
.cwr .n{font-weight:600;font-size:14px;overflow:hidden;overflow-wrap:anywhere;min-width:0}
.cwr .p{font:15px "Barlow Condensed",sans-serif;text-align:right}
.cwr .b{grid-column:2/4;height:4px;background:var(--line);position:relative;overflow:hidden}
.cwr .b i{position:absolute;inset:0 auto 0 0;background:var(--muted);transform-origin:left;animation:cwg .9s cubic-bezier(.2,.8,.2,1) both}
.cwr.top .n,.cwr.top .p{color:var(--lime)}.cwr.top .b i{background:var(--lime);box-shadow:0 0 10px rgba(182,242,58,.6)}
.cwr.oth .n,.cwr.oth .p{color:var(--muted);font-weight:400}.cwr.oth .b i{background:#3a3a4e}
.cwr.ok .n:after{content:" \2713";color:var(--lime)}
.cwq .ft{font:11px "Barlow Condensed",sans-serif;color:var(--muted);margin-top:8px}
.cwpk{display:flex;align-items:flex-end;gap:5px;height:120px;margin-top:8px}
.cwpk div{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%;gap:4px}
.cwpk i{width:100%;background:var(--muted);opacity:.55;animation:cwh .9s cubic-bezier(.2,.8,.2,1) both;transform-origin:bottom}
.cwpk .top i{background:var(--lime);opacity:1;box-shadow:0 0 12px rgba(182,242,58,.55)}
.cwpk span{font:11px "Barlow Condensed",sans-serif;color:var(--muted)}.cwpk .top span{color:var(--lime)}
.cwpk b{font:10px "Barlow Condensed",sans-serif;color:var(--muted);font-weight:400;white-space:nowrap}
@keyframes cwg{from{transform:scaleX(0)}}@keyframes cwh{from{transform:scaleY(0)}}
.cwq.wide{grid-column:1/-1!important}
.cwpr{display:none}@media(max-width:640px){.cwpk{display:none}.cwpr{display:block}}
</style>
<div class="wrap" style="padding-top:0;padding-bottom:0"><div class="card cw" id="crowd"></div></div>
<script>(function(){const C=__CROWDDATA__;const el=document.getElementById('crowd');if(!C||!C.questions||!C.questions.length){el.parentNode.remove();return}
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const key=s=>String(s).toUpperCase().replace(/[^A-Z0-9]/g,'');
const pc=v=>(v>=10?Math.round(v):v.toFixed(1)).toString().replace(/\.0$/,'')+'%';
const qb=q=>{const ans=(q.answer||[]).map(a=>a.toLowerCase());
 if(q.kind==='peak'){const mx=Math.max(...q.rows.map(r=>r.pct))||1;
  return `<div class="cwq wide"><div class="t">// ${esc(q.tag)}</div><h3>${esc(q.title)}</h3><div class="cwpk">${q.rows.map(r=>`<div class="${r.pct===mx?'top':''}"><span>${pc(r.pct)}</span><i style="height:${Math.max(3,r.pct/mx*84)}%"></i><b>${esc(r.label.replace('Under ','<'))}</b></div>`).join('')}</div><div class="cwpr">${q.rows.map(r=>`<div class="cwr ${r.pct===mx?'top':''}"><span class="lg">\u25B2</span><span class="n">${esc(r.label)}</span><span class="p">${pc(r.pct)}</span><span class="b"><i style="width:${r.pct/mx*100}%"></i></span></div>`).join('')}</div><div class="ft">${esc(q.note)}</div></div>`}
 const mx=Math.max(...q.rows.filter(r=>!r.other).map(r=>r.pct))||1,scale=q.kind==='multi'?100:mx;
 return `<div class="cwq${q.kind==='text'?' pl':''}"><div class="t">// ${esc(q.tag)}</div><h3>${esc(q.title)}</h3>${q.rows.map((r,i)=>{
  const lg=r.team?`<img class="lg" src="tlogo/${key(r.label)}.webp" alt="" onerror="this.outerHTML='<span class=lg>${esc(r.label.slice(0,2).toUpperCase())}</span>'">`:`<span class="lg">${r.other?'+':esc(r.label.slice(0,2).toUpperCase())}</span>`;
  const cls=[i===0&&!r.other?'top':'',r.other?'oth':'',ans.includes(r.label.toLowerCase())?'ok':''].join(' ');
  return `<div class="cwr ${cls}">${lg}<span class="n">${esc(r.label)}</span><span class="p">${pc(r.pct)}</span><span class="b"><i style="width:${Math.min(100,r.pct/scale*100)}%;animation-delay:${i*60}ms"></i></span></div>`}).join('')}<div class="ft">${esc(q.note)}</div></div>`};
el.innerHTML=`<div class="head"><div><div class="lbl">// Predict &amp; Win</div><h2 style="font-size:22px;margin-top:4px">What the community predicted</h2><div class="sub">Predictions closed 4 PM IST, 16 Oct. Results after the grand finals.</div></div></div><div class="cwg">${C.questions.map(qb).join('')}</div>`;
// sit just above the page footer, inside the live layout (the layout is rebuilt when the broadcast state changes)
const app=document.getElementById('app'),wr=el.parentNode,place=()=>{const f=document.getElementById('foot');if(f&&el.nextElementSibling!==f){f.parentNode.insertBefore(el,f);wr.remove()}};
if(app){new MutationObserver(place).observe(app,{childList:true,subtree:true});place()}})();</script>
"""


def _crowd_block() -> str:
    if os.getenv("PREDICT_SPLIT", "1") != "1":
        return ""
    try:
        from tracker import crowd
        data = crowd.split()
    except Exception:
        return ""
    return CROWD.replace("__CROWDDATA__", json.dumps(data).replace("</", "<\\/"))


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>__TITLE__ live viewership | __BRAND__</title>
<meta name="description" content="Track __TITLE__ viewership live, anywhere, anytime. Official stream and every watch party, peak and average viewers, watch party battles and full stats, updated every 2 seconds.">
<meta property="og:title" content="__TITLE__ Live Viewership Tracker | letsgrowesports"><meta property="og:description" content="Track __TITLE__ viewership live, anywhere, anytime. Official stream and every watch party, peak and average viewers, watch party battles and full stats, updated every 2 seconds."><meta name="twitter:description" content="Track __TITLE__ viewership live, anywhere, anytime. Official stream and every watch party, peak and average viewers, watch party battles and full stats, updated every 2 seconds.">
<meta name="theme-color" content="#07051a">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600;700&display=swap" rel="stylesheet">
<script src="/brand/strap.js?v=1"></script>
<style>
:root{color-scheme:dark;--bg:#0b0b12;--bg2:#121219;--card:#13131c;--card2:#1a1a26;--ink:#eeeef5;--muted:#8d8ca3;--line:#262636;
--lime:#b6f23a;--purple:#7c5cff;--cyan:#4cc9f0;--orange:#ff8a3d;--red:#ff4d5e;--up:#b6f23a;--down:#ff4d5e}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 "Barlow",system-ui,sans-serif}
body{background:radial-gradient(800px 380px at 80% -15%,rgba(124,92,255,.12),transparent 60%),var(--bg);min-height:100vh}
body:before{content:"";position:fixed;inset:0;pointer-events:none;z-index:50;background:repeating-linear-gradient(0deg,rgba(255,255,255,.012) 0 1px,transparent 1px 3px)}
a{color:var(--cyan);text-decoration:none}a:hover{text-decoration:underline}
.mono{font-family:"Barlow Condensed",sans-serif,monospace}
.wrap{max-width:1180px;margin:0 auto;padding:0 16px 40px}
.bar{position:sticky;top:0;z-index:20;background:rgba(11,11,18,.9);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.bar .in{max-width:1180px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.title{margin-right:auto;line-height:1.1}
.brand{display:block;font-family:"Barlow Condensed",sans-serif;font-size:12px;color:var(--lime);letter-spacing:.04em;text-decoration:none}
.snav{border-bottom:1px solid var(--line);background:rgba(11,11,18,.6)}.snav .in{max-width:1180px;margin:0 auto;padding:8px 16px;display:flex;gap:6px;overflow-x:auto;scrollbar-width:none}.snav .in::-webkit-scrollbar{display:none}
.snav a{flex:none;color:var(--ink);text-decoration:none;font:600 13px "Barlow",sans-serif;padding:6px 12px;border:1px solid var(--line);border-radius:999px;white-space:nowrap}.snav a:hover{border-color:var(--lime);color:var(--lime)}.snav a:first-child{color:var(--lime)}
.title h1{margin:2px 0 0;font-size:19px;font-weight:700;text-transform:uppercase;letter-spacing:.02em}
.title h1 span{color:var(--muted);font-weight:600}
.pill{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border:1px solid var(--line);background:var(--card);font:12px "Barlow Condensed",sans-serif;white-space:nowrap;clip-path:polygon(6px 0,100% 0,100% calc(100% - 6px),calc(100% - 6px) 100%,0 100%,0 6px)}
.dot{width:8px;height:8px;border-radius:50%;background:var(--red);animation:pulse 1.4s infinite}
.pill.off .dot{background:var(--muted);animation:none}.pill.warn{color:var(--orange)}.pill.warn .dot{background:var(--orange)}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(255,77,94,.7)}70%{box-shadow:0 0 0 8px rgba(255,77,94,0)}100%{box-shadow:0 0 0 0 rgba(255,77,94,0)}}
.ring{width:14px;height:14px}.ring circle{fill:none;stroke:var(--line);stroke-width:3}.ring .p{stroke:var(--lime);stroke-linecap:round;transform:rotate(-90deg);transform-origin:50% 50%}
.follow{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:12px;font:12px "Barlow Condensed",sans-serif;color:var(--muted)}.follow>span{margin-right:auto}
.pwb{display:grid;grid-template-columns:1fr auto;grid-template-areas:"t i" "b i" "s i";gap:0 12px;align-items:center;margin-top:12px;padding:12px 14px;border:1px solid rgba(245,196,81,.55);background:linear-gradient(90deg,rgba(245,196,81,.18),rgba(245,196,81,.03));color:var(--ink)}
.pwb:hover{text-decoration:none;border-color:#f5c451}
.wpwait{margin-top:12px}.wpw{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.wpc{display:inline-flex;align-items:center;gap:6px;padding:4px 9px 4px 4px;border:1px solid var(--line);background:var(--card2);color:var(--muted);font-size:12px}
.wpc img{width:20px;height:20px;border-radius:50%;opacity:.7}.wpc:hover{text-decoration:none;color:var(--ink);border-color:var(--muted)}
@view-transition{navigation:auto}
.pwx{position:fixed;inset:0;z-index:999;pointer-events:none;background:#0b0b12;clip-path:circle(0 at var(--x,50%) var(--y,50%));transition:clip-path .45s cubic-bezier(.7,0,.3,1)}
.pwx.on{clip-path:circle(150% at var(--x,50%) var(--y,50%))}
.pwx b{position:absolute;inset:0;display:grid;place-items:center;font:700 22px "Barlow",sans-serif;letter-spacing:.2em;color:#f5c451;opacity:0;transition:opacity .2s .25s}.pwx.on b{opacity:1}.pwt{grid-area:t;font:11px "Barlow Condensed",sans-serif;color:#ff4d5e;letter-spacing:.08em}
.pwb b{grid-area:b;font:700 20px "Barlow",sans-serif;color:#f5c451;letter-spacing:.02em}.pws{grid-area:s;font-size:13px;color:var(--muted)}
.pwb i{grid-area:i;font:700 13px "Barlow",sans-serif;font-style:normal;background:#f5c451;color:#0a0a14;padding:9px 12px;white-space:nowrap;clip-path:polygon(8px 0,100% 0,100% calc(100% - 8px),calc(100% - 8px) 100%,0 100%,0 8px)}
@media(max-width:600px){.pwb{padding:10px 12px;margin-top:8px}.pwb b{font-size:17px}.pws{font-size:12px}.pwb i{padding:8px 10px;font-size:12px}}
.soc{display:inline-flex;gap:6px;padding:5px 11px;border:1px solid var(--line);background:var(--card);color:var(--ink);font:12px "Barlow Condensed",sans-serif}
.soc b{color:var(--lime);font-weight:400}.soc span{color:var(--muted)}.soc:hover{border-color:var(--lime);text-decoration:none}
@media(max-width:600px){.follow>span{width:100%}.soc span{display:none}}
.card{position:relative;background:var(--card);border:1px solid var(--line);padding:14px;min-width:0;backdrop-filter:blur(4px)}
.card:before,.card:after{content:"";position:absolute;width:12px;height:12px;border:2px solid var(--lime);pointer-events:none}
.card:before{top:-1px;left:-1px;border-right:0;border-bottom:0}.card:after{bottom:-1px;right:-1px;border-left:0;border-top:0}
.lbl{font:12px "Barlow Condensed",sans-serif;color:var(--red);letter-spacing:.08em;text-transform:uppercase}
.hero{display:grid;grid-template-columns:1.35fr 1fr;gap:12px;margin:12px 0}
@media(max-width:780px){.hero{grid-template-columns:1fr}}
.big .v{font:700 58px/1 "Barlow",sans-serif;letter-spacing:-.01em;margin:8px 0 6px;font-variant-numeric:tabular-nums;text-shadow:0 0 18px rgba(124,92,255,.3)}
@media(max-width:600px){.big .v{font-size:44px}}
.delta{font:13px "Barlow Condensed",sans-serif}.delta.up{color:var(--up)}.delta.down{color:var(--down)}.delta.flat{color:var(--muted)}
.split{display:flex;height:10px;overflow:hidden;background:var(--line);margin:14px 0 8px}.split div{transition:width .6s}
.legend{display:flex;gap:14px;flex-wrap:wrap;font:12px "Barlow Condensed",sans-serif;color:var(--muted)}.legend b{color:var(--ink);font-weight:400}
.sw{display:inline-block;width:9px;height:9px;margin-right:5px;vertical-align:-1px}
.kpis{display:grid;grid-template-columns:1fr 1fr;gap:10px}.kpi.tpk{grid-column:1/-1;border-color:rgba(182,242,58,.45);background:linear-gradient(90deg,rgba(182,242,58,.12),rgba(182,242,58,.02))}.kpi.tpk .v{color:var(--lime);text-shadow:0 0 18px rgba(182,242,58,.35)}
.kpi .v{font:700 24px "Barlow",sans-serif;margin-top:4px;font-variant-numeric:tabular-nums}.kpi .s{color:var(--muted);font-size:12px}
.head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px}.head>div:first-child{margin-right:auto}.rfw{flex-basis:100%}.alt{display:block;font-size:11px;font-weight:600;white-space:nowrap;margin-top:2px}
h2{font:700 15px "Barlow",sans-serif;text-transform:uppercase;letter-spacing:.04em;margin:0}
.tabs{display:flex;gap:0;margin-bottom:12px;border-bottom:1px solid var(--line);overflow-x:auto}
.tabs button{all:unset;cursor:pointer;padding:9px 14px;font:700 13px "Barlow",sans-serif;text-transform:uppercase;color:var(--muted);border-bottom:3px solid transparent;white-space:nowrap}
.tabs button.on{color:var(--ink);border-color:var(--lime);background:linear-gradient(0deg,rgba(182,242,58,.10),transparent)}
.seg{display:inline-flex;border:1px solid var(--line)}
.seg button{all:unset;cursor:pointer;padding:5px 11px;font:12px "Barlow Condensed",sans-serif;color:var(--muted)}
.seg button.on{background:var(--lime);color:#0a0a14}.seg button:disabled{opacity:.35;cursor:default}
.cv{font:700 28px "Barlow",sans-serif;font-variant-numeric:tabular-nums;margin-top:2px}.cv small{font:12px "Barlow Condensed",sans-serif;color:var(--muted);margin-left:8px}
.chart{position:relative;height:320px}.chart canvas{width:100%;height:100%;display:block;touch-action:pan-y}
@media(max-width:600px){.chart{height:240px}}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.chip{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:6px;padding:4px 9px;border:1px solid var(--line);font:12px "Barlow Condensed",sans-serif;background:var(--card2)}
.chip.offc{opacity:.35}.chip i{width:10px;height:3px;display:inline-block}
.btn{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:6px;padding:7px 14px;font:700 12px "Barlow",sans-serif;text-transform:uppercase;letter-spacing:.04em;background:var(--lime);color:#0a0a14;clip-path:polygon(8px 0,100% 0,100% calc(100% - 8px),calc(100% - 8px) 100%,0 100%,0 8px)}
.btn.ghost{background:transparent;color:var(--ink);border:1px solid var(--line);clip-path:none}.btn.sm{padding:4px 9px;font-size:11px}
table{width:100%;border-collapse:separate;border-spacing:0 5px}
th{font:12px "Barlow Condensed",sans-serif;color:#0a0a14;background:var(--lime);text-transform:uppercase;padding:7px 8px;text-align:left;letter-spacing:.04em}
th.num,td.num{text-align:right}
td{padding:8px;background:var(--card2);border-top:1px solid var(--line);border-bottom:1px solid var(--line);white-space:nowrap}
td.t{white-space:normal;min-width:0}td.t .ch{overflow-wrap:anywhere}.lg{width:22px;height:22px;border-radius:50%;vertical-align:-6px;margin-right:7px;background:var(--line);object-fit:cover}td.num{font:700 15px "Barlow",sans-serif;font-variant-numeric:tabular-nums}
.rk{font:700 14px "Barlow",sans-serif;color:#0a0a14;text-align:center;width:34px}
.rk.official{background:var(--orange)}.rk.watch{background:var(--cyan)}.rk.community{background:var(--purple);color:#fff}
.ch{font-weight:700;text-transform:uppercase;letter-spacing:.02em}.st{color:var(--muted);font-size:12px;display:block;overflow:hidden;max-width:520px;overflow-wrap:anywhere;min-width:0}
.lv{display:inline-flex;align-items:center;gap:5px;margin-left:8px;padding:1px 7px;font:700 11px "Barlow Condensed",sans-serif;color:#fff;background:rgba(255,77,94,.15);border:1px solid #ff4d5e;box-shadow:0 0 10px rgba(255,77,94,.55);animation:lvb 1.2s ease-in-out infinite;vertical-align:2px}
.lv i{width:7px;height:7px;border-radius:50%;background:#ff4d5e;box-shadow:0 0 8px #ff4d5e}
@keyframes lvb{50%{box-shadow:0 0 2px rgba(255,77,94,.2);opacity:.65}}
.tag{font:11px "Barlow Condensed",sans-serif;padding:1px 6px;margin-left:6px;border:1px solid currentColor}
.pf{font:10px "Barlow Condensed",sans-serif;padding:0 5px;margin-left:6px;border:1px solid currentColor;vertical-align:1px}
.pf.kick{color:#53fc18}.pf.twitch{color:#a970ff}.pf.tiktok{color:#ff2a6d}.pf.soop{color:#4f7cff}.pf.chzzk{color:#00ffa3}
.tag.official{color:var(--orange)}.tag.watch{color:var(--cyan)}.tag.community{color:#a78bfa}
.mini{height:3px;background:linear-gradient(90deg,var(--purple),var(--lime));margin-top:5px;transition:width .6s}
tr.fu td.num{animation:fu 1.2s}tr.fd td.num{animation:fd 1.2s}@keyframes fu{0%{color:var(--up)}}@keyframes fd{0%{color:var(--down)}}
.q{background:var(--card2);border:1px solid var(--line);padding:6px 10px;color:var(--ink);font:12px "Barlow Condensed",sans-serif;width:180px;max-width:100%}
.more{all:unset;cursor:pointer;display:block;margin:8px auto 0;padding:6px 14px;border:1px solid var(--line);font:12px "Barlow Condensed",sans-serif;color:var(--muted)}
.grid2{display:grid;grid-template-columns:1fr;gap:12px;margin-top:12px}
.muted{color:var(--muted)}.scroll{overflow-x:auto}
.cd{text-align:center;border-color:#ff4d5e}.cdv{font:700 54px "Barlow",sans-serif;letter-spacing:.04em;color:#fff;text-shadow:0 0 18px rgba(255,77,94,.5);margin:6px 0}
@media(max-width:600px){.cdv{font-size:38px}}
.hgrid{display:grid;grid-template-columns:1.6fr 1fr;gap:12px;margin:8px 0}.hgrid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:8px}.tiles.t2{grid-template-columns:1fr 1fr}
.hchart{position:relative;height:340px;margin-top:12px}.hchart canvas{width:100%;height:100%;display:block}
.rank{display:grid;grid-template-columns:1fr 1fr;gap:4px 18px}.rrow{display:flex;align-items:center;gap:10px;padding:6px 0;border-bottom:1px solid var(--line)}
.rrow .rk{width:28px;height:26px;display:inline-flex;align-items:center;justify-content:center;background:var(--card2);color:var(--ink)}.rrow .rk.r1{background:var(--lime);color:#0a0a14}.rrow .rk.r2{background:var(--cyan);color:#0a0a14}.rrow .rk.r3{background:var(--orange);color:#0a0a14}
.rrow .rn{flex:1;font-weight:700;text-transform:uppercase;min-width:0}.rrow b{font:700 16px "Barlow",sans-serif}
.tagx{font:11px "Barlow Condensed",sans-serif;padding:1px 6px;border:1px solid currentColor;margin-left:6px;white-space:nowrap}.tagx.lime{color:var(--lime)}.tagx.red{color:var(--red)}
@media(max-width:700px){.hgrid,.hgrid2,.rank{grid-template-columns:1fr}.hchart{height:300px}.tiles{grid-template-columns:repeat(2,1fr)}}
.demo{position:fixed;left:0;right:0;bottom:0;z-index:70;display:flex;gap:8px;align-items:center;justify-content:center;padding:8px max(16px,env(safe-area-inset-right,0px)) calc(8px + env(safe-area-inset-bottom,0px)) max(16px,env(safe-area-inset-left,0px));background:#ff4d5e;color:#fff;font:12px "Barlow Condensed",sans-serif}
.demo button{all:unset;cursor:pointer;padding:3px 10px;border:1px solid #fff}.demo button.on{background:#fff;color:#ff4d5e}
.race{position:relative;margin-top:4px;transition:height .4s}.rr{position:absolute;left:0;right:0;top:0;display:flex;align-items:center;gap:8px;transition:transform .7s cubic-bezier(.2,.8,.2,1)}
.rr .rp{width:22px;text-align:center;font:700 14px "Barlow",sans-serif;color:var(--muted)}.rr .lg{width:28px;height:28px;margin:0;flex:none}.rr .lg.ini{display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:700}
.rr .rb{flex:1;height:100%;min-width:0}.rr .rbf{height:100%;display:flex;align-items:center;padding:0 10px;transition:width .7s cubic-bezier(.2,.8,.2,1);clip-path:polygon(0 0,100% 0,calc(100% - 8px) 100%,0 100%)}
.rr .rnm{font:700 13px "Barlow",sans-serif;text-transform:uppercase;color:#fff;overflow:hidden;text-shadow:0 1px 2px rgba(0,0,0,.6);overflow-wrap:anywhere;min-width:0}
.rr .rv{width:84px;text-align:right;font:700 16px "Barlow",sans-serif;font-variant-numeric:tabular-nums}.rr .rv.bump{animation:bump .5s}@keyframes bump{30%{color:var(--lime)}}
@media(max-width:600px){.rr .rv{width:64px;font-size:13px}.rr .lg{width:22px;height:22px}.rr .rnm{font-size:11px}}
@media(prefers-reduced-motion:reduce){.rr,.rr .rbf{transition:none}}
.ts .tst{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:6px 0 14px}@media(max-width:780px){.ts .tst{grid-template-columns:1fr 1fr}}
.ts .tt{border:1px solid var(--line);background:var(--card2);padding:12px 14px}.ts .tt .k{font:12px "Barlow Condensed",sans-serif;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.ts .tt .v{font:700 28px "Barlow",sans-serif;font-variant-numeric:tabular-nums;margin-top:2px}.ts .tt .w{font-size:11px;color:var(--muted)}.ts .tt.pk .v{color:var(--lime)}
.tsst{font:700 11px "Barlow Condensed",sans-serif;letter-spacing:.06em;padding:2px 7px;margin-right:6px;border:1px solid var(--line)}.tsst.on{color:var(--red);border-color:var(--red)}.tsst.fin{color:#0a0a14;background:var(--lime);border-color:var(--lime)}.tsst.og{color:var(--orange);border-color:var(--orange)}
.ts .sh{margin:4px 0 14px}.ts .sh .bar{display:flex;height:12px;overflow:hidden;background:var(--line)}.ts .sh .bar div{height:100%}
.ts .sh .lg2{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:7px;font-size:12px;color:var(--muted)}.ts .sh .lg2 b{color:var(--ink)}.ts .sh .lg2 i{display:inline-block;width:9px;height:9px;margin-right:5px;vertical-align:0}
.ts .g2{display:grid;grid-template-columns:1fr 1fr;gap:14px}@media(max-width:780px){.ts .g2{grid-template-columns:1fr}}
.ts h3{font:700 15px "Barlow",sans-serif;margin:6px 0 8px}.ts .tl{display:flex;align-items:center;gap:8px;position:relative;padding:6px 8px;margin-bottom:4px;font-size:13px}
.ts .tl .bg{position:absolute;left:0;top:0;bottom:0;background:rgba(182,242,58,.10);border-left:2px solid var(--lime);z-index:0}.ts .tl.h .bg{background:rgba(76,201,240,.10);border-left-color:var(--cyan)}
.ts .tl>*{position:relative;z-index:1}.ts .tl .r{width:18px;color:var(--muted);font:700 12px "Barlow",sans-serif}.ts .tl .n{flex:1;min-width:0;overflow:hidden;overflow-wrap:anywhere;min-width:0}
.ts .tl .n small{color:var(--muted);margin-left:6px}.ts .tl .x{font:700 14px "Barlow",sans-serif;font-variant-numeric:tabular-nums}.ts .tl .lg{margin-right:0}
.foot{font-size:12px;color:var(--muted);margin-top:14px}.disc{font-size:11px;border-top:1px solid var(--line);margin-top:10px;padding-top:10px}
@media(max-width:600px){.hide-m{display:none}.st{max-width:52vw;font-size:11px}td{padding:6px 5px}th{padding:5px}.title h1{font-size:15px}
 .bar .in{gap:5px;padding:7px 12px}.title{width:100%}.pill{font-size:11px;padding:3px 7px}#nx{display:none!important}
 .wrap{padding:0 10px 30px}.follow{margin-top:8px;gap:6px}.follow>span{display:none}.soc{padding:4px 9px}
 .card{padding:10px}.hero{gap:8px;margin:8px 0}.kpis{gap:8px}.kpi .v{font-size:19px}.kpi .s{display:none}.lbl{font-size:11px}
 .big .v{font-size:40px;margin:4px 0}.split{margin:10px 0 6px}.legend{gap:8px;font-size:11px}
 .tabs button{padding:8px 9px;font-size:12px}.tabs{margin-bottom:8px}.cv{font-size:22px}.head{gap:6px;margin-bottom:6px}
 .seg button{padding:4px 8px;font-size:11px}.btn.sm{padding:4px 8px}.chips{gap:4px}.chip{font-size:11px;padding:3px 7px}
 td.num{font-size:14px}.rk{width:26px;font-size:13px}.lg{width:18px;height:18px;margin-right:5px}.ch{font-size:13px}.tag{display:none}
 .grid2{gap:8px;margin-top:8px}.q{width:100%}.foot{font-size:11px}}
.modal{position:fixed;inset:0;z-index:60;background:rgba(3,2,12,.82);display:none;align-items:center;justify-content:center;padding:16px}
.modal.on{display:flex}.mbox{background:var(--bg2);border:1px solid var(--line);padding:14px;max-width:440px;width:100%;max-height:94vh;overflow:auto}
.mbox img{width:100%;display:block;border:1px solid var(--line);margin:10px 0}.mrow{display:flex;gap:8px;flex-wrap:wrap}#mimg{max-height:62vh;object-fit:contain}
.dayr{cursor:pointer}.dayr:hover td{background:rgba(182,242,58,.05)}.dayr .car{display:inline-block;width:14px;color:var(--lime);transition:transform .2s}.dayr.open .car{transform:rotate(90deg)}.dayr.open td{background:rgba(182,242,58,.07)}
.dayx>td{padding:0!important;background:var(--bg2)}.dxin{padding:10px 12px;display:grid;grid-template-columns:1fr 1fr;gap:14px}@media(max-width:780px){.dxin{grid-template-columns:1fr}}
.dxt table{width:100%}.dxt .lbl{margin-bottom:4px}.dxs{display:flex;align-items:center;gap:8px;color:var(--ink)}.dxs img{width:22px;height:22px;border-radius:50%}.dxs span{overflow:hidden;max-width:180px;overflow-wrap:anywhere;min-width:0}
.lock{position:relative;margin-top:12px;overflow:hidden;padding:0!important;min-height:420px;display:grid;place-items:center}
.lkbg{position:absolute;inset:0;padding:22px;filter:blur(7px);opacity:.45;pointer-events:none;user-select:none}
.lkbg svg{width:100%;height:150px;display:block}.lkbg .r{display:grid;grid-template-columns:26px 1fr 90px;gap:12px;align-items:center;margin:12px 0}
.lkbg .r i{height:26px;border-radius:50%;background:#2b2b3d}.lkbg .r b{height:10px;background:linear-gradient(90deg,#3a3a52,#262636);border-radius:4px}.lkbg .r s{height:10px;background:var(--lime);opacity:.5;border-radius:4px}
.lock:after{content:"";position:absolute;inset:0;background:radial-gradient(520px 260px at 50% 50%,rgba(11,11,18,.55),rgba(11,11,18,.92));pointer-events:none}
.lkc{position:relative;z-index:1;max-width:820px;padding:34px 22px;text-align:center}
.lkic{width:52px;height:52px;margin:0 auto 14px;display:grid;place-items:center;border:1px solid rgba(182,242,58,.45);background:rgba(182,242,58,.08);color:var(--lime);border-radius:14px;box-shadow:0 0 30px rgba(182,242,58,.15)}
.lklbl{font:600 13px "Barlow Condensed",sans-serif;letter-spacing:.14em;color:var(--red);text-transform:uppercase}
.lkc h2{font:800 30px/1.15 "Barlow",sans-serif;margin:8px 0 10px;letter-spacing:-.01em}.lkc h2 em{font-style:normal;color:var(--lime)}
.lkc p{color:#b9b8c9;margin:0 auto 22px;max-width:560px;font-size:15px}
.lkt{display:flex;flex-wrap:wrap;justify-content:center;gap:6px;margin:-8px 0 24px}.lkt span{font:600 12px "Barlow",sans-serif;color:#cfcfe0;border:1px solid var(--line);background:var(--card2);padding:5px 10px;border-radius:999px}
.lkb{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.lkb a{display:flex;align-items:center;gap:12px;text-align:left;padding:12px 14px;border-radius:14px;border:1px solid var(--line);background:#101019;color:var(--ink);text-decoration:none;transition:transform .15s,border-color .15s,box-shadow .15s}
.lkb a:hover{text-decoration:none;transform:translateY(-2px);border-color:#3a3a52;box-shadow:0 10px 26px rgba(0,0,0,.45)}
.lkb .ic{flex:none;width:42px;height:42px;border-radius:12px;display:grid;place-items:center}
.lkb .lx .ic{background:#000;border:1px solid #333;color:#fff}.lkb .lig .ic{background:radial-gradient(circle at 30% 107%,#fdf497 0%,#fdf497 5%,#fd5949 45%,#d6249f 60%,#285AEB 90%);color:#fff}
.lkb .lm .ic{background:var(--lime);color:#0b0b12}
.lkb b{display:block;font:700 15px "Barlow",sans-serif}.lkb i{display:block;font-style:normal;color:var(--muted);font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.lkb span{min-width:0}
.lkin{margin-top:18px;color:var(--muted);font-size:13px}.lkin a{color:var(--lime)}
@media(max-width:780px){.lkb{grid-template-columns:1fr}.lkc h2{font-size:24px}.lkc{padding:28px 16px}.lock{min-height:0}}
</style>__EHCSS__</head><body>
<div class="bar"><div class="in">
 <div class="title"><a class="brand" href="/india">__BRAND__</a><h1>__TITLE__ <span>live viewership</span></h1></div>
 <span id="st" class="pill"><span class="dot"></span><span id="stt">Live</span></span>
 <span class="pill" title="Time since the newest reading">UPDATED <span id="ago">-</span></span>
 <span class="pill" id="nx"><svg class="ring" viewBox="0 0 20 20"><circle cx="10" cy="10" r="7"/><circle class="p" id="rp" cx="10" cy="10" r="7" stroke-dasharray="44" stroke-dashoffset="0"/></svg>NEXT <span id="nxt">-</span></span>
</div></div>
<nav class="snav" aria-label="Site"><div class="in"><a href="/india">India overview</a><a href="/india/c/__GAMESLUG__">__GAMENAME__ live</a><a href="#past">Past events</a><a href="/india/rankings">Rankings</a><a href="/map">World map</a><a href="/">Worldwide</a></div></nav>
<div class="wrap" style="padding-bottom:0">__PWB__
<div class="follow"><span>// FOLLOW FOR LIVE ESPORTS NUMBERS</span><a class="soc" href="/india"><b>INDIA LIVE</b><span>every channel, ranked &rarr;</span></a>__SOCIAL__</div></div>
<div class="wrap" id="app"></div>
<div class="wrap">__PASTEV__</div>
<script>function pwGo(e,u){if(e.metaKey||e.ctrlKey||e.shiftKey||matchMedia('(prefers-reduced-motion: reduce)').matches)return true;
 const o=document.createElement('div');o.className='pwx';o.innerHTML='<b>PREDICT &amp; WIN</b>';o.style.setProperty('--x',e.clientX+'px');o.style.setProperty('--y',e.clientY+'px');
 document.body.appendChild(o);requestAnimationFrame(()=>requestAnimationFrame(()=>o.classList.add('on')));setTimeout(()=>{location.href=u},480);return false}</script>
<div class="modal" id="modal"><div class="mbox"><div class="head"><div><h2 id="mt">Share</h2></div><button class="btn ghost sm" id="mclose">Close</button></div>
 <div class="seg" id="mfmt" style="margin:0 0 10px"><button data-f="post" class="on">POST 4:5</button><button data-f="story">STORY 9:16</button></div>
 <img id="mimg" alt="Share card"><div class="mrow"><button class="btn" id="mig">Instagram</button><button class="btn" id="mxb">X</button><button class="btn ghost" id="mdl">Download</button></div>
 <p class="muted" id="mhint" style="font-size:12px;margin:10px 0 0">On your phone, Instagram and X open the share menu with the image attached: pick Instagram (Story or Post) or X.</p></div></div>
<script>
const EVPEAKS=__EVPEAKS__;
const ENDED=__ENDED__, CUR=__CUR__, GAME=__GAME__, NEEDOFF=__NEEDOFF__;
const PLATS=()=>((typeof D!=='undefined'&&D&&D.platform_names)||['YouTube']).join(' + ');
const DISC=()=>GAME==='BGMI'?'Not affiliated with or endorsed by KRAFTON.':'Not affiliated with or endorsed by the organisers or the platforms.';
const PB=s=>s&&s.platform&&s.platform!=='youtube'?`<span class="pf ${esc(s.platform)}">${esc(s.platform.toUpperCase())}</span>`:'';
const DEMO=false, DLOGO={}, ELOGO=__ELOGO__, V2=__V2__, ROSTERN=__ROSTERN__, DNAME=__DNAME__;
const DSTART=__DSTART__||(Date.now()/1000+5*3600),DDAY=new Date(DSTART*1000).toLocaleDateString('en-IN',{timeZone:'Asia/Kolkata',weekday:'short',day:'numeric',month:'short'});
const LIVE=__LIVE__||DEMO, EVERY=__REFRESH__*1000, URLX='__SITEURL__', BRAND='__BRAND__', TITLE='__TITLE__';
const PAGECODE=__PAGECODE__;   // the code this page was made by: after a deploy an open page reloads itself (owner, 30 Nov: a phone
                               // kept the old page and its old share cards after the fix was live)
let AQ='', ME={}, D=__DATA__, prev={}, prevTotal=null, view='total', range='full', wpAll=false, kind='all', reg='all', q='', skew=0, lastFetch=Date.now(), failing=false, mode=null, showAll=false, hover=null, hidden={};
const PAL=['#b6f23a','#4cc9f0','#ff8a3d','#ff5fa2','#a78bfa','#ffd23f','#2dd4bf','#ff6b6b'];
const fmt=n=>{n=+n||0;return n>=1e7?(n/1e7).toFixed(2)+' Cr':n>=1e5?(n/1e5).toFixed(2)+' L':n>=1e3?(n/1e3).toFixed(1)+'K':Math.round(n)+''};
const full=n=>Math.round(+n||0).toLocaleString('en-IN');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const K={official:'official','watch party':'watch',community:'community'};
const css=v=>getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const nowS=()=>Date.now()/1000-skew;
function tween(el,to){const from=+el.dataset.v||0;el.dataset.v=to;if(from===to){el.textContent=full(to);return}
 const t0=performance.now();const st=t=>{const k=Math.min(1,(t-t0)/600);el.textContent=full(from+(to-from)*(1-Math.pow(1-k,3)));if(k<1)requestAnimationFrame(st)};requestAnimationFrame(st)}
// The locked part of a tracked event page (tracker/access.py; owner, 17 Dec): everyone sees the top, the rest asks to message LGE
const XSVG='<svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/></svg>';
const IGSVG='<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4.2"/><circle cx="17.4" cy="6.6" r="1.1" fill="currentColor" stroke="none"/></svg>';
const MSVG='<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="m4 7 8 6 8-6"/></svg>';
const LKSVG='<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="4.5" y="10.5" width="15" height="10" rx="2.2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/><circle cx="12" cy="15.5" r="1.3" fill="currentColor"/></svg>';
function LOCKH(){
 const sub=encodeURIComponent('Access request: '+DNAME),body=encodeURIComponent('Hi LGE,\n\nI would like access to the full viewership data for '+DNAME+'.\n\nName:\nCompany:\nGoogle email for access:\n\n'+location.href);
 const nx=encodeURIComponent(location.pathname),fake=[92,74,61,55,47,40,33].map(w=>`<div class="r"><i></i><b style="width:${w}%"></b><s style="width:${w*.8}%"></s></div>`).join('');
 const who=window.LGE_AUTH&&LGE_AUTH.in?(ME.email?`Signed in as ${esc(ME.email)}. This account doesn't have access yet: message us and we'll add it.`:`This account doesn't have access yet: message us and we'll add it.`)
  :`Already have access? <a href="/signin?next=${nx}">Sign in with Google</a>`;
 return `<div class="card lock" id="lockCard"><div class="lkbg" aria-hidden="true"><svg viewBox="0 0 600 150" preserveAspectRatio="none"><path d="M0 130 C60 120 90 70 150 82 S240 40 300 52 S400 18 460 30 S560 10 600 22" fill="none" stroke="#b6f23a" stroke-width="4"/><path d="M0 140 C80 132 120 110 180 112 S300 90 360 96 S480 80 600 84" fill="none" stroke="#4cc9f0" stroke-width="3"/></svg>${fake}</div>
  <div class="lkc"><div class="lkic">${LKSVG}</div><div class="lklbl">// Full tournament data</div>
  <h2>Every stream, every watch party, <em>every minute</em></h2>
  <p>The full ${esc(DNAME)} numbers are available on request: minute by minute charts, the watch party leaderboard, every live stream, day by day peaks and the complete tournament report.</p>
  <div class="lkt"><span>Viewers over time</span><span>Watch party leaderboard</span><span>Every stream</span><span>Day by day</span><span>Platforms</span><span>Tournament report</span></div>
  <div class="lkb"><a class="lx" href="https://x.com/letsgrowesports" target="_blank" rel="noopener"><span class="ic">${XSVG}</span><span><b>Message on X</b><i>@letsgrowesports</i></span></a>
   <a class="lig" href="https://ig.me/m/letsgrowesports.igc" target="_blank" rel="noopener"><span class="ic">${IGSVG}</span><span><b>DM on Instagram</b><i>@letsgrowesports.igc</i></span></a>
   <a class="lm" href="mailto:mail2lge@gmail.com?subject=${sub}&body=${body}"><span class="ic">${MSVG}</span><span><b>Email us</b><i>mail2lge@gmail.com</i></span></a></div>
  <div class="lkin">${who}</div></div></div>`}
function footHTML(){const f=document.getElementById('foot');if(f)f.innerHTML=`<div class="follow"><span>FOLLOW __BRAND__</span>__SOCIAL__</div><div class="disc">Unofficial viewership tracker by __BRAND__. ${DISC()}</div>`}
function isOff(){return !D.official_live&&D.last_broadcast}
const HIST=__HISTBASE__;
const HNAME={LAUNCH:'BGMI Launch Party',BGIS:'BGIS',BMPS:'BMPS',BMSD:'BMSD',INKR:'INKR Invitational',BMIC:'BMIC'};
function hist(){const h=HIST.map(x=>x.slice());EVPEAKS.forEach(([s,y,v])=>{const e=h.find(x=>x[0]===s&&x[1]===y);if(e){if(v>e[2])e[2]=v}else h.push([s,y,v])});if(!CUR.length)return h;const cur=Math.round((D.peak||0)/1000);let e=h.find(x=>x[0]===CUR[0]&&x[1]===CUR[1]);
 if(!e&&cur>0){e=[CUR[0],CUR[1],0];h.push(e)}if(e&&cur>e[2])e[2]=cur;return h}
const ISCUR=x=>!ENDED&&CUR.length&&x[0]===CUR[0]&&x[1]===CUR[1];
const EIMG={};function elogo(k){const u=ELOGO[k];if(!u)return null;let im=EIMG[k];if(!im){im=EIMG[k]=new Image();im.onload=()=>{drawHistCanvas()};im.src=u}return im.complete&&im.naturalWidth?im:null}
const ekey=x=>x[0]+x[1];
function drawHist(ctx,W,H,fs){fs=fs||1;const h=hist(),n=h.length,pl=34*fs,pr=34*fs,LS=Math.min(54*fs,(W-68*fs)/(n-1)*.86),pt=46*fs,pb=LS+30*fs,cw=W-pl-pr,ch=H-pt-pb,max=820;
 const X=i=>pl+i*cw/(n-1),Y=v=>pt+ch-v/max*ch,top=h.reduce((a,x,i)=>x[2]>h[a][2]?i:a,0);if(!ctx._keep)ctx.clearRect(0,0,W,H);
 ctx.strokeStyle=css('--line');ctx.lineWidth=1;ctx.fillStyle=css('--muted');ctx.font=`${11*fs}px "Barlow Condensed",sans-serif`;ctx.textAlign='left';ctx.textBaseline='bottom';
 [200,400,600,800].forEach(v=>{ctx.globalAlpha=.6;ctx.beginPath();ctx.moveTo(pl,Y(v));ctx.lineTo(W-pr,Y(v));ctx.stroke();ctx.globalAlpha=1;ctx.fillText(v+'K',pl+2,Y(v)-2)});
 ctx.beginPath();h.forEach((x,i)=>i?ctx.lineTo(X(i),Y(x[2])):ctx.moveTo(X(i),Y(x[2])));ctx.lineTo(X(n-1),pt+ch);ctx.lineTo(X(0),pt+ch);ctx.closePath();
 const g=ctx.createLinearGradient(0,pt,0,pt+ch);g.addColorStop(0,'rgba(124,92,255,.45)');g.addColorStop(1,'rgba(124,92,255,0)');ctx.fillStyle=g;ctx.fill();
 ctx.beginPath();h.forEach((x,i)=>i?ctx.lineTo(X(i),Y(x[2])):ctx.moveTo(X(i),Y(x[2])));ctx.strokeStyle='#b6f23a';ctx.lineWidth=3*fs;ctx.shadowColor='#b6f23a';ctx.shadowBlur=10*fs;ctx.stroke();ctx.shadowBlur=0;
 const small=W/fs<620;ctx.textAlign='center';
 h.forEach((x,i)=>{const last=ISCUR(x),hi=i===top;ctx.beginPath();ctx.arc(X(i),Y(x[2]),(hi||last?6:4)*fs,0,7);ctx.fillStyle=last?'#ff4d5e':'#b6f23a';ctx.fill();
  if(!small||hi||last||i%2===0){ctx.fillStyle=last?'#ff4d5e':hi?'#b6f23a':css('--ink');ctx.font=`700 ${(small?10:12)*fs}px "Barlow",sans-serif`;ctx.textBaseline='bottom';ctx.fillText(x[2]+'K',X(i),Y(x[2])-8*fs)}
  const im=elogo(ekey(x)),ly=pt+ch+8*fs;
  if(im){const r=Math.min(LS/im.naturalWidth,LS/im.naturalHeight),w=im.naturalWidth*r,hh=im.naturalHeight*r;ctx.globalAlpha=last||hi?1:.85;ctx.drawImage(im,X(i)-w/2,ly+(LS-hh)/2,w,hh);ctx.globalAlpha=1}
  else{ctx.fillStyle=css('--muted');ctx.font=`700 ${(small?8:11)*fs}px "Barlow",sans-serif`;ctx.textBaseline='middle';ctx.fillText(x[0]==='LAUNCH'?(small?'LP':'LAUNCH'):x[0],X(i),ly+LS/2)}
  ctx.textBaseline='top';ctx.fillStyle=last?'#ff4d5e':hi?'#b6f23a':css('--muted');ctx.font=`${(small?9:11)*fs}px "Barlow Condensed",sans-serif`;ctx.fillText((small?'':x[0]+' ')+`'${x[1]}`,X(i),ly+LS+4*fs)});
 ctx.textAlign='left';ctx.textBaseline='top';ctx.fillStyle='#b6f23a';ctx.font=`700 ${13*fs}px "Barlow",sans-serif`;ctx.fillText(`ALL-TIME HIGH ${h[top][2]}K // ${HNAME[h[top][0]]} 20${h[top][1]}`,pl,6*fs)}
function historyHTML(){if(!CUR.length)return '';const h=hist(),top=[...h].sort((a,b)=>b[2]-a[2]),best={},yr={};
 h.forEach(x=>{if(!best[x[0]]||x[2]>best[x[0]][2])best[x[0]]=x;const y='20'+x[1];if(!yr[y]||x[2]>yr[y][2])yr[y]=x});
 const eimg=(k,sz)=>ELOGO[k]?`<img src="${ELOGO[k]}" alt="" style="height:${sz}px;width:${sz}px;object-fit:contain;flex:none">`:'';
 const tile=(l,v,s,c,k)=>`<div style="display:flex;gap:10px;align-items:center">${k?eimg(k,44):''}<div><div class="muted mono" style="font-size:12px">${l}</div><div style="font:700 26px 'Barlow',sans-serif;color:${c||'var(--ink)'}">${v}</div><div class="muted" style="font-size:12px">${s}</div></div></div>`;
 const ath=top[0];
 return `<div class="card" style="margin-top:12px" id="histCard"><div class="head"><div><div class="lbl">// BGMI viewership till date</div><h2 style="font-size:22px;margin-top:4px">Peak concurrent viewers, every KRAFTON India event</h2></div><button class="btn sm" id="shareHist">Share</button></div>
 <div class="hchart"><canvas id="hc"></canvas></div>
 <div class="hgrid"><div><div class="lbl">// All-time high // ${HNAME[ath[0]]} 20${ath[1]}</div><div class="big"><div class="v">${ath[2]}K</div></div></div>
 <div><div class="lbl">// Events till date</div><div class="big"><div class="v" style="color:var(--lime)">${h.length}</div></div><div class="muted">2021 to 2026</div></div></div>
 <div class="hgrid2"><div class="card"><div class="lbl">// Year-wise peak</div><div class="tiles">${Object.entries(yr).map(([y,x])=>tile(y,x[2]+'K',HNAME[x[0]].toUpperCase(),y==='2026'?'var(--lime)':'')).join('')}</div></div>
 <div class="card"><div class="lbl">// Series best</div><div class="tiles t2">${['BMPS','BGIS','BMSD','BMIC'].map(k=>tile(k,best[k][2]+'K',(ISCUR(best[k])?'<span style="color:var(--red)">\u25CF ONGOING</span> ':'')+'20'+best[k][1],ISCUR(best[k])?'var(--red)':'',k+best[k][1])).join('')}</div></div></div>
 <div class="lbl" style="margin:10px 0 6px">// All-time ranking, peak concurrent viewers</div>
 <div class="rank">${top.map((x,i)=>`<div class="rrow"><span class="rk ${i===0?'r1':i===1?'r2':i===2?'r3':''}">${i+1}</span>${eimg(ekey(x),30)}<span class="rn">${HNAME[x[0]]} 20${x[1]}${i===0?' <span class="tagx lime">ALL-TIME HIGH</span>':''}${ISCUR(x)?' <span class="tagx red">\u25CF ONGOING</span>':''}</span><b>${x[2]}K</b></div>`).join('')}</div>
 <div class="muted" style="font-size:11px;margin-top:8px">${ENDED?'Peak concurrent viewers as reported for each event.':`Earlier events: peak concurrent viewers as reported for each event. ${TITLE} updates from this tracker.`}</div></div>`}
function cdMode(){const ns=D.next_start,LB=D.last_broadcast;if(!ns||D.official_live)return false;
 // keep the countdown ('starting soon') after the scheduled time until that day's broadcast actually starts (max 12h)
 const started=LB&&LB.end>=ns-1800;return ns-nowS()>0||(!started&&nowS()-ns<12*3600)}
let OPEN_DAY=null;const DAYC={};
function dayTable(list,title){if(!list.length)return '';return `<div class="dxt"><div class="lbl">// ${title}</div><table><thead><tr><th>#</th><th>Stream</th><th class="num">Peak</th><th class="hide-m">At</th><th class="num">Avg</th></tr></thead><tbody>${list.map((x,i)=>`<tr><td class="mono muted">${i+1}</td><td><a class="dxs" href="${esc(x.url)}" target="_blank" rel="noopener">${x.logo?`<img src="${esc(x.logo)}" alt="" referrerpolicy="no-referrer" loading="lazy">`:''}<span>${esc(x.channel)}</span>${PB(x)}</a></td><td class="num">${fmt(x.peak)}</td><td class="hide-m muted">${esc(x.at)}</td><td class="num muted">${fmt(x.avg)}</td></tr>`).join('')}</tbody></table></div>`}
function dayHTML(j){const a=dayTable(j.official||[],'Official &amp; live streams'),b=dayTable(j.watch||[],'Watch parties');return (a+b)||'<span class="muted">No stream data for this day.</span>'}
async function toggleDay(d){const row=document.getElementById('dx-'+d),hd=document.querySelector(`.dayr[data-d="${d}"]`);if(!row)return;
 if(OPEN_DAY===d){OPEN_DAY=null;row.hidden=true;hd.classList.remove('open');return}
 document.querySelectorAll('.dayx').forEach(x=>x.hidden=true);document.querySelectorAll('.dayr').forEach(x=>x.classList.remove('open'));
 OPEN_DAY=d;row.hidden=false;hd.classList.add('open');
 if(DAYC[d]&&!LIVE){row.querySelector('.dxin').innerHTML=dayHTML(DAYC[d]);return}   // saved snapshot: day data is built in
 try{const r=await fetch('daystreams/'+d+'?'+AQ+'t='+Math.floor(Date.now()/30000),{cache:'no-store'});const j=await r.json();DAYC[d]=j;
  const x=document.getElementById('dx-'+d);if(x)x.querySelector('.dxin').innerHTML=dayHTML(j)}catch(e){row.querySelector('.dxin').innerHTML='<span class="muted">Could not load this day. Try again.</span>'}}
function fillDays(){const dEl=document.getElementById('days');if(!dEl)return;const sig=(D.days||[]).map(d=>d.date+d.peak).join();if(dEl.dataset.sig!==sig){dEl.dataset.sig=sig;
 dEl.innerHTML=(D.days||[]).slice().reverse().map(d=>`<tr class="dayr${OPEN_DAY===d.date?' open':''}" data-d="${esc(d.date)}"><td><span class="car">\u25B8</span>${esc(d.day)}</td><td class="num">${fmt(d.peak)}</td><td>${esc(d.at)}</td><td class="num">${fmt(d.avg)}</td></tr><tr class="dayx" id="dx-${esc(d.date)}"${OPEN_DAY===d.date?'':' hidden'}><td colspan="4"><div class="dxin">${DAYC[d.date]?dayHTML(DAYC[d.date]):'<span class="muted mono">LOADING...</span>'}</div></td></tr>`).join('');
 dEl.querySelectorAll('.dayr').forEach(r=>r.onclick=()=>toggleDay(r.dataset.d))}}
function render(){
 const app=document.getElementById('app');
 if(D.locked&&!D.ticks){if(mode!=='lk'){mode='lk';app.innerHTML=`<div class="card cd" id="cd" style="display:none;margin-top:12px"><div class="lbl">// ${TITLE} goes live in</div><div class="cdv mono" id="cdv"></div><div class="muted" id="cdw"></div></div>${LOCKH()}<div class="foot" id="foot"></div>`;footHTML()}return}
 if(ENDED&&!(D.ticks&&D.summary)){   // tournament over with nothing recorded: history + the day-by-day breakdown only
  // (owner, 1 Dec: a finished tracker keeps its whole page, stats card on top, like before it ended)
  if(mode!=='ended'){mode='ended';app.innerHTML=`${tsHTML()}
   <div class="card" id="wpAllCard" style="display:none;margin-top:12px"><div class="head"><div><h2>Watch party streamers, all days</h2><div class="muted" style="font-size:12px">Every watch party of the event, on its best day.</div></div><button class="btn sm" id="shareBoard">Share</button></div>
    <div class="scroll"><table><thead><tr><th>#</th><th>Streamer</th><th class="num">Peak</th><th class="hide-m">Day</th><th class="num hide-m">Average</th></tr></thead><tbody id="wpallrows"></tbody></table></div><button class="more" id="wpallmore"></button></div>
   ${historyHTML()}
   <div class="card" style="margin-top:12px"><div class="head"><div><h2>${TITLE}, day by day</h2><div class="muted" style="font-size:12px">Peak and average concurrent viewers each broadcast day. Tap a day for every live stream and watch party.</div></div></div><div class="scroll"><table><thead><tr><th>Day (IST)</th><th class="num">Peak</th><th>At</th><th class="num">Average</th></tr></thead><tbody id="days"></tbody></table></div></div>
   <div class="foot" id="foot"><div class="follow"><span>FOLLOW __BRAND__</span>__SOCIAL__</div><div class="disc">Unofficial viewership tracker by __BRAND__. ${DISC()} ${esc(PLATS())} only.</div></div>`;
   {const sh=document.getElementById('shareHist');if(sh)sh.onclick=()=>openShare('history')}window.addEventListener('resize',drawHistCanvas)}
  fillStats();wpAllRows();{const sb=document.getElementById('shareBoard');if(sb)sb.onclick=()=>openShare('board')}fillDays();drawHistCanvas();return}
 if(cdMode()&&!(D.ticks&&D.last_broadcast)){   // no broadcast yet: countdown page. After a broadcast the countdown sits on top of its numbers
  if(mode!=='cd'){mode='cd';app.innerHTML=`<div class="card cd" id="cd" style="margin-top:12px"><div class="lbl">// ${TITLE} goes live in</div><div class="cdv mono" id="cdv"></div><div class="muted" id="cdw"></div></div>${historyHTML()}
   <div class="card" id="wpCard" style="margin-top:12px"><div class="head"><div><h2 id="wph">Watch party streamers</h2><div class="muted" style="font-size:12px">Official watch parties for ${TITLE}.</div></div><button class="btn sm" id="shareBoard">Share</button></div>
   <div class="scroll"><table><thead><tr><th>#</th><th>Streamer</th><th class="num" id="wpth">Status</th><th class="num hide-m">Peak</th><th></th></tr></thead><tbody id="wprows"></tbody></table></div><button class="more" id="wpmore"></button></div>
   <div class="foot" id="foot"><div class="follow"><span>FOLLOW __BRAND__</span>__SOCIAL__</div><div class="disc">Unofficial viewership tracker by __BRAND__. ${DISC()}</div></div>`;
   {const sh=document.getElementById('shareHist');if(sh)sh.onclick=()=>openShare('history')}window.addEventListener('resize',drawHistCanvas)}
  wpRows();drawHistCanvas();return}
 if(mode==='cd'){mode=null;app.innerHTML=''}
 if(!D.ticks){app.innerHTML='<div class="card" style="margin-top:12px">No data yet. Numbers are recorded only while the official broadcast is live.</div>';return}
 const off=isOff(),LB=D.last_broadcast||{};
 const m=off?'off':'on';if(mode!==m){mode=m;app.innerHTML='';prev={};prevTotal=null;showAll=false;range='full'}
 const live=off?LB.streams:(D.live||[]),tot=off?LB.peak:live.reduce((a,s)=>a+s.viewers,0);
 const by=off?{official:LB.split.official,'watch party':LB.split.watch,community:LB.split.community}:{official:0,'watch party':0,community:0};
 if(!off)live.forEach(s=>by[s.kind]=(by[s.kind]||0)+s.viewers);
 if(!document.getElementById('big')){
  app.innerHTML=`<div class="card cd" id="cd" style="display:none;margin-top:12px"><div class="lbl">// ${TITLE} continues in</div><div class="cdv mono" id="cdv"></div><div class="muted" id="cdw"></div></div>
  <div class="hero"><div class="card big"><div class="head" style="margin:0"><div class="lbl" id="bk"></div><button class="btn sm" id="shareHero">Share</button></div><div class="v" id="big" data-v="0">0</div>
    <div><span id="dl" class="delta flat"></span> <span class="muted" id="nlive"></span></div>
    <div class="split" id="split"></div><div class="legend" id="leg"></div></div>
   <div class="kpis">
    <div class="card kpi tpk"><div class="lbl">${TITLE} tournament peak</div><div class="v" id="ktp"></div><div class="s" id="ktpw"></div></div>
    <div class="card kpi"><div class="lbl" id="kpl">Peak concurrent</div><div class="v" id="kp"></div><div class="s" id="kpw"></div></div>
    <div class="card kpi"><div class="lbl">Average concurrent</div><div class="v" id="ka"></div><div class="s" id="kas">this broadcast</div></div>
    <div class="card kpi"><div class="lbl">Official peak</div><div class="v" id="ko"></div><div class="s">official streams combined</div></div>
    <div class="card kpi"><div class="lbl">Watch parties peak</div><div class="v" id="kw"></div><div class="s">all watch parties combined</div></div></div></div>
  ${D.locked?LOCKH():`${tsHTML()}${ENDED?historyHTML():''}
  <div class="card"><div class="tabs" id="tabs"><button data-v="total">Total viewers</button><button data-v="wp">Watch party battle</button><button data-v="split">Official vs watch parties</button></div>
   <div class="head"><div><div class="lbl" id="chh"></div><div class="cv" id="cv"></div></div>
    <div class="seg" id="rg" hidden></div>
    <button class="btn sm" id="shareChart">Share</button></div>
   <div class="chart" id="chartBox"><canvas id="c"></canvas></div><div class="race" id="race" hidden></div><div class="chips" id="chips"></div></div>
  <div class="grid2">
      <div class="card" id="stCard"><div class="head"><div><h2 id="lh">Live streams</h2></div><button class="btn sm" id="shareStreams">Share</button>
    <div class="seg" id="kf">${[['all','ALL'],['official','OFFICIAL'],['watch party','WATCH PARTIES']].map(([k,l])=>`<button data-k="${k}">${l}</button>`).join('')}</div>${REGSEG('rf1')}
    <div class="seg" id="dseg" hidden><button data-d="all">ALL DAYS</button><button data-d="last">LAST DAY</button></div>
    <input class="q" id="q" placeholder="Search channel or title"></div>
    <div class="scroll"><table><thead><tr><th>#</th><th>Channel / stream</th><th class="num" id="cth">Concurrent</th><th class="num hide-m" id="sth">Share</th></tr></thead><tbody id="rows"></tbody></table></div>
    <button class="more" id="more"></button></div>
   <div class="card" id="wpCard"><div class="head"><div><h2 id="wph">Watch party leaderboard</h2><div class="muted" style="font-size:12px">Streamers: share your rank card.</div></div><button class="btn sm" id="shareBoard">Share</button>${REGSEG('rf2')}</div>
    <div class="scroll"><table><thead><tr><th>#</th><th>Streamer</th><th class="num" id="wpth">Live</th><th class="num hide-m">Peak</th><th></th></tr></thead><tbody id="wprows"></tbody></table></div><button class="more" id="wpmore"></button></div>
   <div class="card" id="wpAllCard" style="display:none"><div class="head"><div><h2>Watch party streamers, all days</h2><div class="muted" style="font-size:12px">Every watch party of the event, on its best day.</div></div></div>
    <div class="scroll"><table><thead><tr><th>#</th><th>Streamer</th><th class="num">Peak</th><th class="hide-m">Day</th><th class="num hide-m">Average</th></tr></thead><tbody id="wpallrows"></tbody></table></div><button class="more" id="wpallmore"></button></div>
   <div class="card"><div class="head"><div><h2>By day</h2><div class="muted" style="font-size:12px">Tap a day for every live stream and watch party.</div></div></div><div class="scroll"><table><thead><tr><th>Day (IST)</th><th class="num">Peak</th><th>At</th><th class="num">Average</th></tr></thead><tbody id="days"></tbody></table></div></div>
  </div>`}<div class="foot" id="foot"></div>`;
  if(D.locked){document.getElementById('shareHero').onclick=()=>openShare('total')}else{
  document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>{view=b.dataset.v;hover=null;drawChart();mark()});
  document.querySelectorAll('#rg button').forEach(b=>b.onclick=()=>{if(b.disabled)return;range=b.dataset.r;hover=null;ys={};drawChart();mark()});
  document.querySelectorAll('#kf button').forEach(b=>b.onclick=()=>{kind=b.dataset.k;rows();mark()});
  document.querySelectorAll('.rf button').forEach(b=>b.onclick=()=>{reg=b.dataset.r;showAll=false;wpAll=false;rows();wpRows();mark()});
  document.getElementById('q').oninput=e=>{q=e.target.value.toLowerCase();rows()};
  document.getElementById('more').onclick=()=>{showAll=!showAll;rows()};
  document.getElementById('shareStreams').onclick=()=>openShare('streams');document.getElementById('shareHero').onclick=()=>openShare('total');
  document.getElementById('shareChart').onclick=()=>openShare(view==='wp'?'battle':view==='split'?'split':'total');
  const cv=document.getElementById('c');
  const mv=e=>{const r=cv.getBoundingClientRect(),p=e.touches?e.touches[0]:e;hover=p.clientX-r.left;if(range!=='live')drawChart()};
  cv.addEventListener('mousemove',mv);cv.addEventListener('touchstart',mv,{passive:true});cv.addEventListener('touchmove',mv,{passive:true});
  cv.addEventListener('mouseleave',()=>{hover=null;if(range!=='live')drawChart()});
 }}
 const dw=LB.day==='Yesterday'?"Yesterday's":LB.day==='Today'?"Today's":'Last';
 document.getElementById('bk').textContent=off?`// Stream ended. ${dw} peak (${LB.when})`:'// Watching now, all live streams';
 (document.getElementById('lh')||{}).textContent=off?`Streams, ${dw.toLowerCase()} broadcast`:'Live streams';
 document.getElementById('kpl').textContent=off?`${dw} peak`:'Peak today';document.getElementById('kas').textContent=off?`${dw.toLowerCase()} broadcast`:'this broadcast so far';
 (document.getElementById('cth')||{}).textContent=off?'Peak':'Concurrent';(document.getElementById('sth')||{}).textContent=off?'At (IST)':'Share';
 (document.getElementById('wpth')||{}).textContent=off?'Final':'Live';
 tween(document.getElementById('big'),tot);
 const dl=document.getElementById('dl');
 if(off){dl.className='delta flat';dl.textContent='at '+LB.peak_when}
 else if(prevTotal!==null&&prevTotal!==tot){const d=tot-prevTotal;dl.className='delta '+(d>0?'up':'down');dl.textContent=(d>0?'▲ +':'▼ ')+full(d)+' since last reading'}
 prevTotal=tot;
 document.getElementById('nlive').textContent=off?`across ${live.length} streams`:live.length?`across ${live.length} live streams`:'Nothing live right now';
 const cols={official:css('--orange'),'watch party':css('--cyan'),community:css('--purple')};
 document.getElementById('split').innerHTML=Object.keys(by).map(k=>`<div style="width:${tot?100*by[k]/tot:0}%;background:${cols[k]}"></div>`).join('');
 document.getElementById('leg').innerHTML=Object.keys(by).filter(k=>k!=='community'||by[k]>0).map(k=>`<span><span class="sw" style="background:${cols[k]}"></span>${k==='watch party'?'WATCH PARTIES':k.toUpperCase()} <b>${fmt(by[k])}</b>${tot?` (${(100*by[k]/tot).toFixed(0)}%)`:''}</span>`).join('')+platLeg(off?(D.platforms||[]).map(x=>({platform:x.platform,viewers:x.peak})):live,off);
 {const e=document.getElementById('ktp');if(e){e.textContent=fmt(D.peak);document.getElementById('ktpw').textContent=(D.peak_when||'')+' // all days so far'}}
 const bc=LB.peak!=null;document.getElementById('kp').textContent=fmt(bc?LB.peak:D.peak);document.getElementById('kpw').textContent=bc?LB.peak_when:D.peak_when;
 document.getElementById('ka').textContent=fmt(bc&&LB.avg!=null?LB.avg:D.avg);document.getElementById('ko').textContent=fmt(bc&&LB.peak_official!=null?LB.peak_official:D.peak_official);document.getElementById('kw').textContent=fmt(bc&&LB.peak_watch!=null?LB.peak_watch:D.peak_watch);
 if(!D.locked){fillDays();fillStats();if(ENDED&&window.drawHistCanvas){try{drawHistCanvas()}catch(e){}}}
 document.getElementById('foot').innerHTML=`Concurrent viewers = people watching at the same moment, summed across every live ${esc(PLATS())} stream (official, watch parties, community).${NEEDOFF?' Recorded only while the official broadcast is live.':''} Counted from: ${esc(D.method)}.
  <div class="follow"><span>FOLLOW __BRAND__</span>__SOCIAL__</div>
  <div class="disc">Unofficial viewership tracker by __BRAND__. ${DISC()} Platforms counted: ${esc(PLATS())}; others are not included.</div>`;
 if(D.locked)return;rows();wpRows();chips();drawChart();mark();
}
// off air, the watch party share cards rank the whole event (owner, 30 Nov: "where the fuck is Sid?": s8ul_sid
// streamed PIC's Day 1 only, and the cards ranked the last day)
function shareAll(){return !D.official_live&&(D.wp_all||[]).length>0}
function wpAllBoard(){return (D.wp_all||[]).filter(w=>w.in===undefined||inReg(w)).map(w=>({vid:w.vid,name:w.channel,url:w.url,logo:w.logo,
 status:'ended',viewers:w.peak,peak:w.peak,platform:w.platform||'youtube',alts:[],who:w.vid,day:w.day,in:w.in}))}
function boardRows(){return shareAll()?wpAllBoard():wpBoard()}
function wpBoard(){   // the leaderboard's streamers: the hand-made roster, or (none) every watch party; India / outside India
 const off=isOff();let R=D.roster||[];
 if(!D.roster){const src=off?((D.last_broadcast||{}).streams||[]):(D.live||[]);
  const pk={};(D.wp||[]).forEach(w=>pk[w.vid]=w.peak);
  const rows=src.filter(s=>s.kind==='watch party').map(s=>({vid:s.vid,name:s.channel,url:s.url,logo:s.logo,status:off?'ended':'live',viewers:s.viewers,
   peak:Math.max(s.viewers,pk[s.vid]||0),in:s.in,who:s.who||s.vid,platform:s.platform||'youtube'}));
  // the same streamer on YouTube and Kick (owner, 27 Nov): one row, the bigger number, the other platform after a slash
  const by={},val=r=>off?r.peak:r.viewers;rows.forEach(r=>{(by[r.who]=by[r.who]||[]).push(r)});
  R=Object.values(by).map(g=>{g.sort((a,b)=>val(b)-val(a));const m=g.find(r=>r.platform==='youtube')||g[0],top=g[0];
   const alt={};g.slice(1).forEach(r=>{if(r.platform!==top.platform)alt[r.platform]=Math.max(alt[r.platform]||0,val(r))});
   return {...top,name:m.name,logo:m.logo||top.logo,in:m.in,alts:Object.entries(alt)}}).sort((a,b)=>val(b)-val(a))}
 return R.filter(inReg)}
let wpAllOpen=false;
function tsHTML(){return `<div class="card ts" id="tsCard" style="margin-top:12px;display:none"><div class="head"><div><div class="lbl">// Tournament statistics</div><h2>${TITLE}, the whole tournament</h2><div class="muted" id="tsSub" style="font-size:12px;margin-top:4px"></div></div><button class="btn sm" id="shareTs">Share</button></div><div id="tsBody"></div></div>`}
function tsLogo(w){return w.logo?`<img class="lg" src="${esc(w.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:`<span class="lg" style="display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:700">${esc((w.channel||'?').slice(0,2).toUpperCase())}</span>`}
function fillStats(){const b=document.getElementById('tsBody'),card=document.getElementById('tsCard'),S=D.summary;if(!b||!card)return;
 if(!S||!S.peak){card.style.display='none';return}card.style.display='';
 const sig=JSON.stringify([S.peak,S.hours,S.status,S.days,S.top_peak.map(x=>x.peak)]);if(b.dataset.sig===sig)return;b.dataset.sig=sig;
 {const sh=document.getElementById('shareTs');if(sh)sh.onclick=()=>openShare('summary')}
 const st=S.status==='final'?'<span class="tsst fin">FINAL</span>':S.status==='live'?'<span class="tsst on">\u25CF ON AIR</span>':'<span class="tsst og">ONGOING</span>';
 document.getElementById('tsSub').innerHTML=`${st}${esc(S.first)}${S.last&&S.last!==S.first?' to '+esc(S.last):''} \u00B7 ${S.days} broadcast day${S.days===1?'':'s'}${S.status==='final'?'':' so far'}`;
 const PN={youtube:'YouTube',kick:'Kick',twitch:'Twitch',tiktok:'TikTok',soop:'SOOP',chzzk:'CHZZK'},PC={youtube:'#ff3d3d',kick:'#53fc18',twitch:'#a970ff',tiktok:'#25f4ee',soop:'#4f7cff',chzzk:'#00ffa3'};
 const tile=(k,v,w,c)=>`<div class="tt${c?' '+c:''}"><div class="k">${k}</div><div class="v">${v}</div><div class="w">${w||''}</div></div>`;
 const kinds=[['Official',S.official,'#ff8a3d'],['Watch parties',S.watch,'#4cc9f0'],['Community',S.community,'#7c5cff']].filter(k=>k[1]&&k[1].hours>0);
 const lst=(A,f,cls)=>{const mx=Math.max(1,...A.map(f));return A.map((w,i)=>`<div class="tl${cls}"><span class="bg" style="width:${(100*f(w)/mx).toFixed(1)}%"></span><span class="r">${i+1}</span>${tsLogo(w)}<span class="n">${w.url?`<a href="${esc(w.url)}" target="_blank" rel="noopener" style="color:var(--ink)">${esc(w.channel)}</a>`:esc(w.channel)}<small>${PN[w.platform]||''}${w.day&&!cls?' \u00B7 '+esc(w.day):''}</small></span><span class="x">${cls?fmt(f(w))+' h':full(f(w))}</span></div>`).join('')||'<div class="muted">No watch parties recorded.</div>'};
 b.innerHTML=`<div class="tst">${tile('Peak viewers',full(S.peak),esc(S.peak_when),'pk')}${tile('Hours watched',fmt(S.hours),'all streams combined')}${tile('Average viewers',full(S.avg),'while on air')}${tile('Airtime',(S.airtime_h||0).toLocaleString('en-IN')+' h',S.best_day?'best day: '+esc(S.best_day.day)+', '+fmt(S.best_day.peak)+' peak':'')}</div>
 <div class="sh"><div class="k muted mono" style="font-size:12px;margin-bottom:5px">OFFICIAL VS WATCH PARTIES, SHARE OF HOURS WATCHED</div><div class="bar">${kinds.map(k=>`<div style="width:${k[1].pct}%;background:${k[2]}"></div>`).join('')}</div>
  <div class="lg2">${kinds.map(k=>`<span><i style="background:${k[2]}"></i>${k[0]} <b>${k[1].pct}%</b> \u00B7 ${fmt(k[1].hours)} h${k[1].peak?' \u00B7 peak '+fmt(k[1].peak):''} \u00B7 ${k[1].channels} channel${k[1].channels===1?'':'s'}</span>`).join('')}</div></div>
 ${(S.platforms||[]).length>1?`<div class="sh"><div class="k muted mono" style="font-size:12px;margin-bottom:5px">PLATFORMS, SHARE OF HOURS WATCHED</div><div class="bar">${S.platforms.map(p=>`<div style="width:${p.pct}%;background:${PC[p.platform]||'#888'}"></div>`).join('')}</div>
  <div class="lg2">${S.platforms.map(p=>`<span><i style="background:${PC[p.platform]||'#888'}"></i>${esc(p.name)} <b>${p.pct}%</b> \u00B7 ${fmt(p.hours)} h \u00B7 peak ${fmt(p.peak)}</span>`).join('')}</div></div>`:''}
 <div class="g2"><div><h3>Top watch parties by peak viewers</h3>${lst(S.top_peak,w=>w.peak,'')}</div><div><h3>Top watch parties by hours watched</h3>${lst(S.top_hours,w=>w.hours,' h')}</div></div>
 ${(S.officials||[]).length?`<h3 style="margin-top:12px">Official broadcasts</h3>${lst(S.officials,w=>w.peak,'')}`:''}`;
}
function wpAllRows(){const card=document.getElementById('wpAllCard');if(!card)return;
 const A=(D.wp_all||[]).filter(w=>w.in===undefined||inReg(w)),show=!D.official_live&&A.length>0;card.style.display=show?'':'none';if(!show)return;
 const lim=10,L=wpAllOpen?A:A.slice(0,lim),mb=document.getElementById('wpallmore');
 mb.style.display=A.length>lim?'block':'none';mb.textContent=wpAllOpen?'\u25B2 SHOW TOP 10':`\u25BC SHOW ALL ${A.length} STREAMERS`;mb.onclick=()=>{wpAllOpen=!wpAllOpen;wpAllRows()};
 const PN={kick:'KICK',twitch:'TWITCH',tiktok:'TIKTOK',soop:'SOOP',chzzk:'CHZZK'};
 document.getElementById('wpallrows').innerHTML=L.map((w,i)=>{
  const logo=w.logo?`<img class="lg" src="${esc(w.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:`<span class="lg" style="display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:700">${esc(w.channel.slice(0,2).toUpperCase())}</span>`;
  const nm=w.url?`<a class="ch" href="${esc(w.url)}" target="_blank" rel="noopener" style="color:var(--ink)">${esc(w.channel)}</a>`:`<span class="ch">${esc(w.channel)}</span>`;
  return `<tr><td class="rk watch">${i+1}</td><td class="t">${logo}${nm}${PN[w.platform]?`<span class="pf ${esc(w.platform)}">${PN[w.platform]}</span>`:''}</td>
  <td class="num"><b>${full(w.peak)}</b></td><td class="hide-m muted">${esc(w.day||'')}</td><td class="num hide-m muted">${fmt(w.avg||0)}</td></tr>`}).join('');
}
function wpRows(){wpAllRows();const sb=document.getElementById('shareBoard');if(sb)sb.onclick=()=>openShare('board');
 const off=isOff(),cd=!!(D.next_start&&!D.official_live),R=wpBoard();
 const RL=reg==='in'?', India':reg==='out'?', outside India':'';
 document.getElementById('wph').textContent=(cd?'Watch party streamers, yet to start':off?'Watch party streamers, last broadcast':'Watch party streamers, live')+RL;
 document.getElementById('wpth').textContent='Status';
 const LV=D.official_live?R.filter(w=>w.status!=='upcoming'):R,WAIT=D.official_live?R.filter(w=>w.status==='upcoming'):[];
 let rank=0;const lim=D.official_live&&!wpAll?10:999,RR=LV.slice(0,lim),mb=document.getElementById('wpmore');
 if(mb){mb.style.display=LV.length>lim||wpAll&&D.official_live&&LV.length>10?'block':'none';mb.textContent=wpAll?'\u25B2 SHOW TOP 10':`\u25BC SHOW ALL ${LV.length} LIVE STREAMERS`;mb.onclick=()=>{wpAll=!wpAll;wpRows()}}
 let wt=document.getElementById('wpwait');if(!wt&&mb){wt=document.createElement('div');wt.id='wpwait';wt.className='wpwait';mb.after(wt)}
 if(wt)wt.innerHTML=WAIT.length?`<div class="lbl" style="color:var(--muted)">// not started yet (${WAIT.length})</div><div class="wpw">${WAIT.map(w=>`<a class="wpc" href="${esc(w.url||'#')}" target="_blank" rel="noopener">${w.logo?`<img src="${esc(w.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:''}<span>${esc(w.name)}</span></a>`).join('')}</div>`:'';
 document.getElementById('wprows').innerHTML=RR.map(w=>{const has=w.status!=='upcoming';if(has)rank++;
  // same streamer on two platforms: the number is the bigger one; under it, small: where it was / the other one
  const PN={youtube:'YT',kick:'KICK',twitch:'TWITCH',tiktok:'TIKTOK',soop:'SOOP',chzzk:'CHZZK'},alt=(w.alts||[]).length?`<span class="muted alt">${PN[w.platform]||''}${(w.alts||[]).map(([p,v])=>` / ${PN[p]||p.toUpperCase()} ${fmt(v)}`).join('')}</span>`:'';
  const st=w.status==='live'?`<span class="lv"><i></i>LIVE</span> <b>${full(w.viewers)}</b>${alt}`:w.status==='ended'?`<span class="muted">PEAK</span> <b>${full(w.peak||0)}</b>${alt}`:'<span class="muted">YET TO START</span>';
  const logo=w.logo?`<img class="lg" src="${esc(w.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:`<span class="lg" style="display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:700">${esc(w.name.slice(0,2).toUpperCase())}</span>`;
  const nm=w.url?`<a class="ch" href="${esc(w.url)}" target="_blank" rel="noopener" style="color:var(--ink)">${esc(w.name)}</a>`:`<span class="ch">${esc(w.name)}</span>`;
  return `<tr><td class="rk ${has?'watch':''}" style="${has?'':'background:var(--line);color:var(--muted)'}">${has?rank:'-'}</td><td class="t">${logo}${nm}</td>
  <td class="num" style="font-size:13px">${st}</td><td class="num hide-m muted">${w.peak?fmt(w.peak):'-'}</td>
  <td style="text-align:right">${w.vid&&has?`<button class="btn sm ghost" data-share="${esc(w.vid)}">Share</button>`:''}</td></tr>`}).join('')||`<tr><td colspan=5 class="muted">${D.official_live?'No watch parties live yet. They appear here as soon as they go live.':'No watch parties yet'}</td></tr>`;
 document.querySelectorAll('[data-share]').forEach(b=>b.onclick=()=>openShare('streamer',b.dataset.share));
}
function platLeg(list,peaks){const m={};(list||[]).forEach(s=>{const p=s.platform||'youtube';m[p]=(m[p]||0)+s.viewers});
 const k=Object.keys(m);if(k.length<2)return '';const t=k.reduce((a,p)=>a+m[p],0)||1,N={youtube:'YOUTUBE',kick:'KICK',twitch:'TWITCH',tiktok:'TIKTOK',soop:'SOOP',chzzk:'CHZZK'};
 return '<span class="muted">'+(peaks?'// PEAK BY PLATFORM':'//')+'</span>'+k.sort((a,b)=>m[b]-m[a]).map(p=>`<span>${N[p]||esc(p.toUpperCase())} <b>${fmt(m[p])}</b>${peaks?'':` (${(100*m[p]/t).toFixed(0)}%)`}</span>`).join('')}
let dmode='all';
function offStreams(){const LB=D.last_broadcast||{};return dmode==='all'&&(D.streams_all||[]).length&&(D.days||[]).length>1?D.streams_all:(LB.streams||[])}
function rows(){
 const off=isOff(),AD=off&&(D.streams_all||[]).length>0&&(D.days||[]).length>1,ds=document.getElementById('dseg');
 if(ds){ds.hidden=!AD;ds.querySelectorAll('button').forEach(b=>{b.classList.toggle('on',b.dataset.d===dmode);b.onclick=()=>{dmode=b.dataset.d;showAll=false;rows()}})}
 const ALLD=AD&&dmode==='all',src=off?(ALLD?D.streams_all:D.last_broadcast.streams):(D.live||[]);
 const all=src.filter(s=>(kind==='all'||s.kind===kind)&&inReg(s)&&(!q||(s.channel+' '+s.title).toLowerCase().includes(q)));
 const lim=window.innerWidth<600?8:15,list=showAll||q?all:all.slice(0,lim);
 const mb=document.getElementById('more');mb.style.display=all.length>lim&&!q?'block':'none';mb.textContent=showAll?'SHOW FEWER':`SHOW ALL ${all.length}`;
 const tot=src.reduce((a,s)=>a+s.viewers,0)||1,top=Math.max(1,...list.map(s=>s.viewers));
 const RL=reg==='in'?' in India':reg==='out'?' outside India':'';
 document.getElementById('lh').textContent=off?`${ALLD?'All streams, every day':'Last broadcast streams'}${RL} (${all.length})`:`Live streams${RL} (${all.length})`;
 document.getElementById('rows').innerHTML=list.map((s,i)=>{const p=prev[s.vid];const cl=p===undefined&&Object.keys(prev).length?'':p<s.viewers?'fu':p>s.viewers?'fd':'';
  return `<tr class="${cl}"><td class="rk ${K[s.kind]}">${i+1}</td><td class="t">${s.logo?`<img class="lg" src="${esc(s.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:''}<span class="ch">${esc(s.channel)}</span>${PB(s)}<span class="tag ${K[s.kind]}">${esc(s.kind)}</span>${off?'':'<span class="lv"><i></i>LIVE</span>'}
  <a class="st" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title.slice(0,100))}</a><div class="mini" style="width:${100*s.viewers/top}%"></div></td>
  <td class="num">${full(s.viewers)}</td><td class="num muted hide-m">${off?esc(s.at):(100*s.viewers/tot).toFixed(1)+'%'}</td></tr>`}).join('')||'<tr><td colspan=4 class="muted">Nothing live right now</td></tr>';
 prev={};src.forEach(s=>prev[s.vid]=s.viewers);
}
function chips(){
 const el=document.getElementById('chips');
 if(view!=='wp'){el.innerHTML='';return}
 el.innerHTML=(D.wp||[]).slice(0,5).map((w,i)=>`<button class="chip ${hidden[w.vid]?'offc':''}" data-vid="${esc(w.vid)}"><i style="background:${PAL[i%8]}"></i>${w.logo?`<img class="lg" style="width:16px;height:16px;margin:0" src="${esc(w.logo)}" alt="" referrerpolicy="no-referrer">`:''}${esc(w.channel.slice(0,18))} <b>${fmt(w.viewers)}</b></button>`).join('');
 el.querySelectorAll('.chip').forEach(c=>c.onclick=()=>{hidden[c.dataset.vid]=!hidden[c.dataset.vid];chips();drawChart()});
}
// ---------- graphs ----------
function lines(){
 const sr=D.series_recent||[],LB=D.last_broadcast,off=isOff();
 let tot;
 if(range==='live')tot=sr;else{let src=D.series_all||[];if(LB&&off)src=src.filter(r=>r[0]>=LB.start-60&&r[0]<=LB.end+60);
  else if(sr.length){src=src.filter(r=>r[0]>=sr[0][0]);const last=src.length?src[src.length-1][0]:0;src=src.concat(sr.filter(r=>r[0]>last))}tot=src}
 if(view==='total')return[{label:'Total',color:css('--lime'),pts:tot.map(r=>[r[0],r[1]]),w:2.4,fill:true}];
 if(view==='split')return[{label:'Official',color:css('--orange'),pts:tot.map(r=>[r[0],r[2]]),w:2.4},{label:'Watch parties',color:css('--cyan'),pts:tot.map(r=>[r[0],r[3]]),w:2.4}];
 return(D.wp||[]).slice(0,5).map((w,i)=>({label:w.channel,color:PAL[i%8],pts:(D.wp_series||{})[w.vid]||[],w:2.4,vid:w.vid,logo:w.logo,ini:w.channel.slice(0,2).toUpperCase()})).filter(l=>!hidden[l.vid]);
}
const WIN=180,LAG=4;let ys={};const IMG={};
function headLogo(ctx,e,fs){const r=11*fs,x=Math.max(r,e.x-r-6*fs),y=e.y;ctx.save();ctx.beginPath();ctx.arc(x,y,r,0,7);ctx.fillStyle=css('--card2');ctx.fill();ctx.lineWidth=2;ctx.strokeStyle=e.c;ctx.stroke();ctx.clip();
 if(e.logo){let im=IMG[e.logo];if(!im){im=IMG[e.logo]=new Image();im.referrerPolicy='no-referrer';im.src=e.logo}if(im.complete&&im.naturalWidth)ctx.drawImage(im,x-r,y-r,2*r,2*r);else draw0()}else draw0();
 function draw0(){ctx.fillStyle=e.c;ctx.font=`700 ${9*fs}px "Barlow",sans-serif`;ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(e.ini||'',x,y+1)}ctx.restore()}
function plot(ctx,W,H,L,o){
 if(!o.keep)ctx.clearRect(0,0,W,H);   // share cards keep their dark background (a cleared hole shows up white on X)
 const live=o.live,now=nowS()-LAG;let t0,t1;
 const any=L.filter(l=>l.pts.length);
 if(live){t1=now;t0=now-WIN}else{t0=Math.min(...any.map(l=>l.pts[0][0]));t1=Math.max(...any.map(l=>l.pts[l.pts.length-1][0]));if(!(t1>t0))t1=t0+1}
 const vis=L.map(l=>{if(!live)return l.pts;const i=l.pts.findIndex(r=>r[0]>=t0);return i<0?[]:l.pts.slice(Math.max(0,i-1))});
 const padR=o.padR??62,padB=22*(o.fs||1),padT=o.padT??12,cw=W-padR,ch=H-padB-padT;
 const vals=vis.flat().filter(r=>r[0]>=t0-5).map(r=>r[1]);
 if(!vals.length){ctx.fillStyle=css('--muted');ctx.font=`${14*(o.fs||1)}px "Barlow Condensed",sans-serif`;ctx.textAlign='center';ctx.fillText(live?'WAITING FOR THE OFFICIAL BROADCAST':'NO READINGS YET',cw/2,H/2);return null}
 let lo=Math.min(...vals),hi=Math.max(...vals);const pad=Math.max((hi-lo)*.2,hi*.02,30);let tg=[Math.max(0,lo-pad),hi+pad];
 if(o.multi)tg[0]=0;
 const key=o.key;let y=ys[key];y=(!y||!live)?tg:[y[0]+(tg[0]-y[0])*.07,y[1]+(tg[1]-y[1])*.07];ys[key]=y;
 const X=t=>(t-t0)/(t1-t0)*cw,Y=v=>padT+ch-(v-y[0])/(y[1]-y[0])*ch;
 const fs=o.fs||1,F=(n,b)=>`${b?'700 ':''}${Math.round(n*fs)}px ${b?'"Barlow",sans-serif':'"Barlow Condensed",sans-serif'}`;
 ctx.strokeStyle=css('--line');ctx.lineWidth=1;ctx.fillStyle=css('--muted');ctx.font=F(11);ctx.textBaseline='middle';ctx.textAlign='left';
 for(let k=0;k<=4;k++){const v=y[0]+(y[1]-y[0])*k/4,yy=Y(v);ctx.globalAlpha=.7;ctx.beginPath();ctx.moveTo(0,yy);ctx.lineTo(cw,yy);ctx.stroke();ctx.globalAlpha=1;if(o.multi||L.length>1){if(k>0)ctx.fillText(fmt(v),4,yy-8*fs);continue}if(live&&Math.abs(yy-Y(vis[0].length?vis[0][vis[0].length-1][1]:-1e9))<16)continue;ctx.fillText(fmt(v),cw+8,yy)}
 if(live){ctx.globalAlpha=.3;for(let t=Math.ceil(t0/10)*10;t<t1;t+=10){const x=X(t);ctx.beginPath();ctx.moveTo(x,padT);ctx.lineTo(x,padT+ch);ctx.stroke()}ctx.globalAlpha=1}
 ctx.textAlign='center';ctx.textBaseline='alphabetic';
 if(live)[[180,'-3:00'],[120,'-2:00'],[60,'-1:00'],[0,'NOW']].forEach(([s,l])=>ctx.fillText(l,Math.min(Math.max(X(t1-s),18*fs),cw-14*fs),H-5));
 else{const tf=t=>new Date(t*1000).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit'});const nk=W<500?2:4;for(let k=0;k<=nk;k++){const t=t0+(t1-t0)*k/nk;ctx.fillText(tf(t),Math.min(Math.max(X(t),30*fs),cw-30*fs),H-5)}}
 ctx.save();ctx.beginPath();ctx.rect(0,0,cw,H);ctx.clip();
 L.forEach((l,li)=>{const p=vis[li];if(!p.length)return;
  if(l.fill){ctx.beginPath();p.forEach((r,i)=>{i?ctx.lineTo(X(r[0]),Y(r[1])):ctx.moveTo(X(r[0]),Y(r[1]))});ctx.lineTo(X(p[p.length-1][0]),padT+ch);ctx.lineTo(X(p[0][0]),padT+ch);ctx.closePath();
   const g=ctx.createLinearGradient(0,padT,0,padT+ch);g.addColorStop(0,'rgba(182,242,58,.18)');g.addColorStop(1,'rgba(124,92,255,0)');ctx.fillStyle=g;ctx.fill()}
  ctx.beginPath();p.forEach((r,i)=>{i?ctx.lineTo(X(r[0]),Y(r[1])):ctx.moveTo(X(r[0]),Y(r[1]))});
  ctx.strokeStyle=l.color;ctx.lineWidth=l.w;ctx.lineJoin='round';ctx.shadowColor=l.color;ctx.shadowBlur=12*(o.fs||1);ctx.stroke();ctx.shadowBlur=0});
 ctx.restore();
 if(o.mark&&L[0]&&vis[0].length){const pk=vis[0].reduce((b,r)=>r[1]>b[1]?r:b),px=X(pk[0]),py=Y(pk[1]);
  ctx.fillStyle='#ffffff';ctx.beginPath();ctx.arc(px,py,5*fs,0,7);ctx.fill();ctx.font=F(13,1);ctx.textAlign=px>cw*.7?'right':'left';ctx.textBaseline='bottom';
  ctx.fillText('PEAK '+fmt(pk[1]),px+(px>cw*.7?-10:10)*fs,py-6*fs);ctx.textAlign='left'}
 // heads + end labels
 const ends=[];L.forEach((l,li)=>{const p=vis[li];if(!p.length)return;const r=p[p.length-1];ends.push({x:X(r[0]),y:Y(r[1]),v:r[1],c:l.color,label:l.label,logo:l.logo,ini:l.ini})});
 if(live||o.head){const ph=(Date.now()%1200)/1200;ends.forEach(e=>{ctx.beginPath();ctx.arc(e.x,e.y,4+ph*10,0,7);ctx.globalAlpha=(1-ph)*.5;ctx.fillStyle=e.c;ctx.fill();ctx.globalAlpha=1;ctx.beginPath();ctx.arc(e.x,e.y,4,0,7);ctx.fill()})}
 if(o.multi&&!o.nologo)ends.forEach(e=>headLogo(ctx,e,fs));
 ends.sort((a,b)=>a.y-b.y);let lastY=-99;ends.forEach(e=>{e.ly=Math.max(e.y,lastY+(o.multi?15:22)*fs);lastY=e.ly});
 ctx.textBaseline='middle';ctx.textAlign='left';
 ends.forEach(e=>{if(o.multi||L.length>1){ctx.fillStyle=e.c;ctx.font=F(12);ctx.fillText(fmt(e.v),cw+6,e.ly)}
  else{ctx.fillStyle=e.c;ctx.fillRect(cw+2,e.ly-10*fs,padR-4,20*fs);ctx.fillStyle='#0a0a14';ctx.font=F(12,1);ctx.fillText(fmt(e.v),cw+7,e.ly)}});
 if(o.markPeak&&vis[0]&&vis[0].length){const pk=vis[0].reduce((a,r)=>r[1]>a[1]?r:a);const px=X(pk[0]),py=Y(pk[1]);
  ctx.fillStyle='#ff4d5e';ctx.beginPath();ctx.arc(px,py,5*fs,0,7);ctx.fill();ctx.strokeStyle='#ff4d5e';ctx.setLineDash([3*fs,4*fs]);ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(px,padT+ch);ctx.stroke();ctx.setLineDash([]);
  const t=`PEAK ${fmt(pk[1])}`;ctx.font=F(12,1);const tw=ctx.measureText(t).width;ctx.textAlign='left';ctx.textBaseline='bottom';ctx.fillText(t,Math.min(Math.max(px-tw/2,0),cw-tw),py-8*fs)}
 if(o.hover!=null&&o.hover<cw){const tt=t0+(o.hover/cw)*(t1-t0),x=X(tt);ctx.strokeStyle=css('--muted');ctx.setLineDash([4,4]);ctx.beginPath();ctx.moveTo(x,padT);ctx.lineTo(x,padT+ch);ctx.stroke();ctx.setLineDash([]);
  const rowsH=L.map((l,li)=>{const p=vis[li];if(!p.length)return null;let b=p[0];for(const r of p)if(Math.abs(r[0]-tt)<Math.abs(b[0]-tt))b=r;return[l,b]}).filter(Boolean).sort((a,b)=>b[1][1]-a[1][1]);
  const lab=[new Date(tt*1000).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata'}),...rowsH.map(([l,b])=>`${l.label.slice(0,16)}: ${full(b[1])}`)];
  ctx.font='12px "Barlow Condensed",sans-serif';const w=Math.max(...lab.map(s=>ctx.measureText(s).width))+16,h=lab.length*16+8,bx=x+12+w>cw?x-12-w:x+12;
  ctx.fillStyle='rgba(13,10,38,.95)';ctx.strokeStyle=css('--line');ctx.fillRect(bx,padT,w,h);ctx.strokeRect(bx,padT,w,h);
  lab.forEach((s,i)=>{ctx.fillStyle=i?(rowsH[i-1][0].color):css('--muted');ctx.fillText(s,bx+8,padT+12+i*16)})}
 return{t0,t1,last:ends}
}
function drawHistCanvas(){const cv=document.getElementById('hc');if(!cv)return;const dpr=window.devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;
 cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);const ctx=cv.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);drawHist(ctx,W,H,1)}
function hashc(n){let h=0;for(const c of n)h=(h*31+c.charCodeAt(0))|0;return PAL[Math.abs(h)%PAL.length]}
function race(){const el=document.getElementById('race');if(!el)return;const RR=D.roster||[];let R=RR.filter(r=>r.status==='live');const lv=R.length>0;if(!lv)R=RR.filter(r=>r.peak).sort((a,b)=>b.peak-a.peak);
 R=R.slice(0,5);const val=r=>lv?r.viewers:r.peak,max=Math.max(1,...R.map(val)),H=window.innerWidth<600?48:58;el.style.height=(R.length*H||60)+'px';
 if(!R.length){el.innerHTML='<div class="muted mono" style="padding:20px">WATCH PARTIES APPEAR HERE ONCE THEY GO LIVE</div>';return}
 el.querySelectorAll('.muted').forEach(x=>x.remove());const seen=new Set();
 R.forEach((r,i)=>{let row=[...el.children].find(x=>x.dataset.n===r.name);if(!row){row=document.createElement('div');row.className='rr';row.dataset.n=r.name;
   row.innerHTML=`<span class="rp"></span>${r.logo?`<img class="lg" src="${esc(r.logo)}" alt="" referrerpolicy="no-referrer">`:`<span class="lg ini">${esc(r.name.slice(0,2).toUpperCase())}</span>`}<div class="rb"><div class="rbf"><span class="rnm"></span></div></div><b class="rv"></b>`;
   row.style.transform=`translateY(${R.length*H}px)`;el.appendChild(row);void row.offsetWidth}
  const c=hashc(r.name);row.style.transform=`translateY(${i*H}px)`;row.style.height=(H-6)+'px';row.querySelector('.rp').textContent=i+1;row.querySelector('.rnm').textContent=r.name;
  const f=row.querySelector('.rbf');f.style.width=Math.max(18,100*val(r)/max)+'%';f.style.background=`linear-gradient(90deg,${c}33,${c})`;f.style.boxShadow=`0 0 14px ${c}55`;
  const v=row.querySelector('.rv');if(+v.dataset.v!==val(r)){v.classList.remove('bump');void v.offsetWidth;v.classList.add('bump');tween(v,val(r))}seen.add(r.name)});
 [...el.children].forEach(x=>{if(x.dataset.n&&!seen.has(x.dataset.n))x.remove()})}
function drawChart(){if(D.locked||!document.getElementById('c'))return;
 const useRace=V2&&view==='wp',rb=document.getElementById('race'),cb=document.getElementById('chartBox'),rg=document.getElementById('rg');
 if(rb){rb.hidden=!useRace;cb.style.display=useRace?'none':'';if(rg)rg.style.visibility=useRace?'hidden':'visible'}
 if(useRace){race();const h=document.getElementById('chh'),c=document.getElementById('cv'),R=(D.roster||[]).filter(r=>r.status==='live');
  h.textContent=R.length?'// watch party battle, live ranking':'// watch party battle, last broadcast peaks';c.innerHTML=R[0]?`${esc(R[0].name)}<small>LEADS WITH ${fmt(R[0].viewers)}</small>`:'';return}
 const cv=document.getElementById('c');if(!cv)return;
 const dpr=window.devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;
 if(cv.width!==Math.round(W*dpr)||cv.height!==Math.round(H*dpr)){cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr)}
 const ctx=cv.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);
 const L=lines(),live=range==='live';
 plot(ctx,W,H,L,{live,head:!!D.official_live,hover,multi:view==='wp',key:view+range,padR:view==='wp'?52:62});
 const h=document.getElementById('chh'),c=document.getElementById('cv'),LB=D.last_broadcast;
 const lastOf=l=>l.pts.length?l.pts[l.pts.length-1][1]:0,peakOf=l=>l.pts.reduce((a,r)=>Math.max(a,r[1]),0);
 const tag=live?'// live, last 3 minutes':(isOff()&&LB?`// ${LB.when}`:'// this broadcast, updating live');
 if(view==='total'){h.textContent=tag;const nowv=live||D.official_live;c.innerHTML=L[0]&&L[0].pts.length?`${full(nowv?lastOf(L[0]):peakOf(L[0]))}<small>${nowv?'WATCHING NOW':'PEAK'}</small>`:''}
 else if(view==='split'){h.textContent=tag;const nv=live||D.official_live;c.innerHTML=L[0].pts.length?`<span style="color:var(--orange)">${fmt(nv?lastOf(L[0]):peakOf(L[0]))}</span> <small>OFFICIAL</small> <span style="color:var(--cyan)">${fmt(nv?lastOf(L[1]):peakOf(L[1]))}</span> <small>WATCH PARTIES</small>`:''}
 else{h.textContent=tag+' // tap a name to hide it';const w=(D.wp||[])[0];c.innerHTML=w?`${esc(w.channel)}<small>#1 WATCH PARTY ${fmt(w.viewers)}</small>`:''}
}
let lf=0;function loop(t){if(!document.hidden&&(range==='live'||(D.official_live&&t-lf>50))){lf=t;drawChart()}requestAnimationFrame(loop)}
window.addEventListener('resize',()=>drawChart());
// India / outside India (owner, 27 Nov: PMGC is worldwide; the split is only on its watch-party rankings)
function REGSEG(id){return D.split_in?`<div class="rfw"><div class="seg rf" id="${id}">${[['all','ALL'],['in','INDIA'],['out','OUTSIDE INDIA']].map(([k,l])=>`<button data-r="${k}">${l}</button>`).join('')}</div></div>`:''}
function inReg(s){return reg==='all'||!D.split_in||(reg==='in'?!!s.in:!s.in)}
function mark(){document.querySelectorAll('#tabs button').forEach(b=>b.classList.toggle('on',b.dataset.v===view));
 document.querySelectorAll('.rf button').forEach(b=>b.classList.toggle('on',b.dataset.r===reg));
 document.querySelectorAll('#rg button').forEach(b=>{b.classList.toggle('on',b.dataset.r===range);if(b.dataset.r==='live')b.disabled=!D.official_live});
 document.querySelectorAll('#kf button').forEach(b=>b.classList.toggle('on',b.dataset.k===kind))}
// ---------- share cards ----------
function dayWin(){const LB=D.last_broadcast;if(isOff()&&LB)return[LB.start-60,LB.end+60];const n=nowS();return[Math.floor((n+19800)/86400)*86400-19800,n+60]}
function dayStreams(){const LB=D.last_broadcast||{};return(LB.streams||[])}
function logoOf(ch){const n=x=>String(x||'').toLowerCase().replace(/[^a-z0-9]/g,'');const r=(D.roster||[]).find(r=>r.logo&&(n(ch).includes(n(r.name))||n(r.name).includes(n(ch))));return r?r.logo:''}
function loadImg(u){return new Promise(r=>{if(!u)return r(null);const i=new Image();i.crossOrigin='anonymous';i.onload=()=>r(i);i.onerror=()=>r(null);i.src=/^https:/.test(u)&&!u.startsWith(location.origin)?'/imgp?u='+encodeURIComponent(u):u})}
function wpByPeak(all){if(D.locked)return [];const live={};(D.live||[]).forEach(s=>live[s.vid]=s.viewers);
 let R=dayStreams().filter(s=>s.kind==='watch party'&&(all||inReg(s))).map(s=>({vid:s.vid,channel:s.channel,logo:s.logo||logoOf(s.channel),peak:s.viewers,avg:s.avg||0,at:s.at,now:D.official_live?(live[s.vid]||0):null,
  who:s.who||s.vid,platform:s.platform||'youtube'}));
 if(D.split_in){const by={};R.forEach(r=>(by[r.who]=by[r.who]||[]).push(r));   // same streamer on YouTube + Kick: one entry, as on the leaderboard
  R=Object.values(by).map(g=>{g.sort((a,b)=>b.peak-a.peak);const m=g.find(r=>r.platform==='youtube')||g[0],t=g[0],alt={};
   g.slice(1).forEach(r=>{if(r.platform!==t.platform)alt[r.platform]=Math.max(alt[r.platform]||0,r.peak)});
   return {...t,channel:m.channel,logo:m.logo||t.logo,alts:Object.entries(alt),vids:g.map(r=>r.vid)}})}
 return R.sort((a,b)=>b.peak-a.peak)}
function RGN(){return D.split_in&&reg!=='all'?(reg==='in'?'in India':'outside India'):''}   // the region picked on the page, for the cards
function hasVid(w,vid){return w.vid===vid||(w.vids||[]).includes(vid)}
function histCard(){const W=1080,H=1350,SC=2,c=document.createElement('canvas');c.width=W*SC;c.height=H*SC;const x=c.getContext('2d');x.scale(SC,SC);
 const g=x.createRadialGradient(W*.8,0,40,W*.8,0,1200);g.addColorStop(0,'#2a1d5c');g.addColorStop(1,'#0b0b12');x.fillStyle=g;x.fillRect(0,0,W,H);
 const T=(t,X,Y,f,c,a,mw)=>{x.font=f;if(mw){const w=x.measureText(t).width;if(w>mw){const m=f.match(/(\d+)px/);x.font=f.replace(/\d+px/,Math.max(10,Math.floor(+m[1]*mw/w))+'px')}}x.fillStyle=c;x.textAlign=a||'left';x.textBaseline='top';x.fillText(t,X,Y)};const h=hist(),top=[...h].sort((a,b)=>b[2]-a[2]);
 T('by letsgrowesports',80,166,'600 24px "Barlow Condensed",sans-serif','#a9a8be');T('BGMI VIEWERSHIP TILL DATE',80,88,'700 70px "Barlow Condensed",sans-serif','#ffffff');
 T(`// ALL-TIME HIGH // ${HNAME[top[0][0]].toUpperCase()} 20${top[0][1]}`,80,200,'600 30px "Barlow Condensed",sans-serif','#ff4d5e');T(top[0][2]+'K',72,232,'700 170px "Barlow Condensed",sans-serif','#ffffff');
 T(`${h.length} EVENTS // 2021 TO 2026`,W-80,300,'600 30px "Barlow Condensed",sans-serif','#b6f23a','right');
 x.save();x.translate(40,420);x._keep=1;drawHist(x,W-80,420,2);x._keep=0;x.restore();
 let y=880;T('// ALL-TIME RANKING',80,y,'600 26px "Barlow Condensed",sans-serif','#ff4d5e');y+=44;
 top.slice(0,8).forEach((r,i)=>{const col=i%2,row=Math.floor(i/2),X=80+col*470,Y=y+row*48,c=ISCUR(r)?'#ff4d5e':i===0?'#b6f23a':'#eeeef5';
  T(`${i+1}. ${HNAME[r[0]].toUpperCase()} 20${r[1]}`,X,Y,'700 28px "Barlow",sans-serif',c,'left',340);T(r[2]+'K',X+430,Y-2,'700 32px "Barlow Condensed",sans-serif',c,'right')});
 lgeStrap(x,W,H,{when:lgeWhen()});return c}
function avatarAt(x,im,cx,cy,r,ring,name){x.save();x.beginPath();x.arc(cx,cy,r,0,7);x.closePath();x.fillStyle='#1a1a26';x.fill();x.clip();
 if(im)x.drawImage(im,cx-r,cy-r,2*r,2*r);else{x.fillStyle='#8d8ca3';x.font=`700 ${Math.round(r*.8)}px "Barlow",sans-serif`;x.textAlign='center';x.textBaseline='middle';x.fillText(String(name||'').slice(0,2).toUpperCase(),cx,cy+2)}
 x.restore();x.beginPath();x.arc(cx,cy,r,0,7);x.lineWidth=Math.max(2,r/14);x.strokeStyle=ring;x.stroke();x.textBaseline='top';x.textAlign='left'}
let avs={};
if(!window.lgeStrap){window.STRAP_H=130;window.lgeStrap=()=>{};window.lgeWhen=()=>''}   // the strap script failed to load: no strap
function card(type,vid,avatar){if(type==='history')return histCard();
 const STO=FMT==='story'&&(type==='streams'||type==='board'),NR=STO?15:10;
 const W=1080,H=STO?1920:1350,SC=2,c=document.createElement('canvas');c.width=W*SC;c.height=H*SC;const x=c.getContext('2d');x.scale(SC,SC);x.imageSmoothingQuality='high';
 const g=x.createRadialGradient(W*.8,0,40,W*.8,0,1200);g.addColorStop(0,'#1f1a3d');g.addColorStop(1,'#0b0b12');x.fillStyle=g;x.fillRect(0,0,W,H);
 x.fillStyle='rgba(255,255,255,.02)';for(let yy=0;yy<H;yy+=4)x.fillRect(0,yy,W,1);
 x.strokeStyle='#b6f23a';x.lineWidth=5;x.beginPath();x.moveTo(40,80);x.lineTo(40,40);x.lineTo(80,40);x.stroke();
 const LB=D.last_broadcast||{},wp=wpByPeak(type==='total'||type==='split'),RG=RGN(),RGU=RG?' // '+RG.toUpperCase():'';
 const nowTot=(D.live||[]).reduce((a,s)=>a+s.viewers,0),live=!!D.official_live||nowTot>0;
 const T=(t,X,Y,font,col,al,mw)=>{x.font=font;if(mw){const w=x.measureText(t).width;if(w>mw){const m=font.match(/(\d+)px/);x.font=font.replace(/\d+px/,Math.max(10,Math.floor(+m[1]*mw/w))+'px')}}x.fillStyle=col;x.textAlign=al||'left';x.fillText(t,X,Y)};
 const M=s=>`600 ${s}px "Barlow Condensed",sans-serif`,B=s=>`700 ${s}px "Barlow",sans-serif`,N=s=>`700 ${s}px "Barlow Condensed",sans-serif`;
 x.textBaseline='top';
 T(`${TITLE} // ${type==='board'&&shareAll()?'ALL DAYS':LB.date||''}${RG&&type!=='total'&&type!=='split'?' // '+RG:''}`.toUpperCase(),80,92,N(64),'#ffffff','left',W-160);T('by letsgrowesports',80,162,M(24),'#a9a8be');
 const box=(X,Y,w,h,lab,val,sub,col)=>{x.fillStyle='rgba(26,26,38,.9)';x.fillRect(X,Y,w,h);x.strokeStyle='#262636';x.lineWidth=2;x.strokeRect(X,Y,w,h);
  T(lab,X+22,Y+20,M(24),'#ff4d5e','left',w-44);T(val,X+22,Y+50,N(64),col||'#eeeef5','left',w-44);if(sub)T(sub,X+22,Y+h-44,M(22),'#8d8ca3','left',w-44)};
 let L,y0;
 if(type==='total'||type==='split'){
  if(type==='split'){const sp0=LB.split||{};T('// OFFICIAL VS WATCH PARTIES',80,205,M(30),'#ff4d5e');
   T('OFFICIAL',80,250,M(26),'#ff8a3d');T(fmt(LB.peak_official??D.peak_official),76,276,N(124),'#ff8a3d');T('WATCH PARTIES',560,250,M(26),'#4cc9f0');T(fmt(LB.peak_watch??D.peak_watch),556,276,N(124),'#4cc9f0');
   T('peak of each, all streams combined',80,410,M(24),'#8d8ca3')}else{
  T('// PEAK CONCURRENT VIEWERS',80,205,M(30),'#ff4d5e');
  x.shadowColor='rgba(182,242,58,.35)';x.shadowBlur=30;T(full(LB.peak||D.peak),72,236,N(190),'#ffffff');x.shadowBlur=0}
  const sp=LB.split||{},bw=(W-160-40)/3;
  if(live)box(80,490,bw,170,'WATCHING NOW',fmt(nowTot),'at time of sharing','#b6f23a');else box(80,490,bw,170,'AVERAGE',fmt(LB.avg??D.avg),'while live','#b6f23a');
  box(80+bw+20,490,bw,170,'OFFICIAL AT PEAK',fmt(sp.official),'official streams','#ff8a3d');
  box(80+2*(bw+20),490,bw,170,'WATCH PARTIES',fmt(sp.watch),'at peak','#4cc9f0');
  L=[{label:'Total',color:'#b6f23a',pts:dayTotal(),w:5,fill:true}];y0=700;
  if(type==='split')L=[{label:'Official',color:'#ff8a3d',pts:dayTotal(2),w:5},{label:'Watch parties',color:'#4cc9f0',pts:dayTotal(3),w:5}];
  x.save();x.translate(60,y0);plot(x,W-120,290,L,{keep:1,live:false,multi:type==='split',nologo:true,key:'cardT'+type,padR:130,padT:40,fs:2,markPeak:type!=='split'});x.restore();
  let ly=1015;if(wp.length){T('// WATCH PARTY LEADERS (PEAK)',80,ly,M(26),'#ff4d5e');ly+=42}
  wp.slice(0,3).forEach((w,j)=>{T(`${j+1}. ${w.channel.toUpperCase().slice(0,26)}`,80,ly,B(34),j?'#eeeef5':'#b6f23a');T(full(w.peak),W-80,ly-2,N(38),j?'#eeeef5':'#b6f23a','right');ly+=46});
 }else if(type==='streams'){
  const off=isOff(),SA=(off?offStreams():D.live||[]).filter(inReg),S=SA.slice(0,NR),tot=off?LB.peak:nowTot,top=Math.max(1,...S.map(s=>s.viewers)),KC={official:'#ff8a3d','watch party':'#4cc9f0'};
  T(off?'// STREAMS, PEAK PER STREAM':'// LIVE STREAMS, RIGHT NOW',80,205,M(30),'#ff4d5e');
  T(RG?(off?`peak per stream // ${SA.length} streams ${RG}`:`${full(SA.reduce((a,s)=>a+s.viewers,0))} watching across ${SA.length} live streams ${RG}`)
   :off?`combined peak ${full(tot||0)} at ${LB.peak_when||''}`:`${full(tot)} watching across ${(D.live||[]).length} live streams`,80,248,M(24),'#8d8ca3');
  const SP=D.spark||{},hm=t=>new Date(t*1000).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour:'numeric',minute:'2-digit'}).toUpperCase();
  S.forEach((s,j)=>{const y=300+j*(STO?98:88),c=KC[s.kind]||'#7c5cff',pts=(SP[s.vid]||[]).filter(p=>p[1]>0);
   x.fillStyle=j%2?'rgba(255,255,255,.03)':'rgba(255,255,255,.06)';x.fillRect(60,y-8,W-120,STO?86:78);x.fillStyle=c;x.fillRect(60,y-8,8,STO?86:78);
   T(String(j+1),96,y+12,N(40),'#8d8ca3');avatarAt(x,avs[s.vid],170,y+31,28,c,s.channel);
   T(s.channel.toUpperCase(),214,y+2,B(32),'#ffffff','left',330);
   T((s.kind==='official'?'OFFICIAL':s.kind==='watch party'?'WATCH PARTY':'STREAM')+(s.kind==='official'&&/\[([^\]]+)\]/.test(s.title)?' // '+s.title.match(/\[([^\]]+)\]/)[1].toUpperCase():'')+(s.platform&&s.platform!=='youtube'?' // '+s.platform.toUpperCase():''),214,y+40,M(22),c);
   if(pts.length>2){const X0=560,X1=780,Y0=y+6,Y1=y+56,t0=pts[0][0],t1=pts[pts.length-1][0]||t0+1,mx=Math.max(...pts.map(p=>p[1])),
     px=p=>X0+(X1-X0)*(p[0]-t0)/Math.max(1,t1-t0),py=p=>Y1-(Y1-Y0)*p[1]/Math.max(1,mx);
    x.beginPath();pts.forEach((p,k)=>k?x.lineTo(px(p),py(p)):x.moveTo(px(p),py(p)));x.strokeStyle=c;x.lineWidth=2.5;x.lineJoin='round';x.globalAlpha=.9;x.stroke();x.globalAlpha=1;
    const pk=pts.reduce((a,p)=>p[1]>a[1]?p:a);x.beginPath();x.arc(px(pk),py(pk),5,0,7);x.fillStyle='#ffffff';x.fill()}
   const avg=s.avg||(pts.length?Math.round(pts.reduce((a,p)=>a+p[1],0)/pts.length):0),pat=s.at||(pts.length?hm(pts.reduce((a,p)=>p[1]>a[1]?p:a)[0]):'');
   T(full(s.viewers),W-80,y-2,N(46),'#ffffff','right');
   if(avg||pat)T([avg?'avg '+full(avg):'',pat?'peak '+pat:''].filter(Boolean).join(' · '),W-80,y+44,M(20),'#8d8ca3','right')});
 }else if(type==='board'){
  const R0=boardRows(),lv=R0.some(r=>r.status==='live');let R=(lv?R0.filter(r=>r.status==='live'):R0.filter(r=>r.peak).sort((a,b)=>b.peak-a.peak)).slice(0,NR);
  const RG=reg==='in'?' // streamers in India':reg==='out'?' // streamers outside India':'';
  T(lv?'// WATCH PARTY LEADERBOARD, LIVE':shareAll()?'// WATCH PARTY LEADERBOARD, ALL DAYS':'// WATCH PARTY LEADERBOARD',80,205,M(30),'#ff4d5e');
  T((lv?'concurrent viewers right now':'peak concurrent viewers')+RG,80,248,M(24),'#8d8ca3');
  if(!R.length){T('WATCH PARTIES GO LIVE WITH THE BROADCAST',80,330,B(40),'#eeeef5');R0.slice(0,10).forEach((r,j)=>T(r.name.toUpperCase(),80+(j%2)*470,420+Math.floor(j/2)*60,B(30),'#8d8ca3'))}
  const val=r=>lv?r.viewers:r.peak,PN={youtube:'YOUTUBE',kick:'KICK',twitch:'TWITCH',tiktok:'TIKTOK',soop:'SOOP',chzzk:'CHZZK'},PS={youtube:'YT',kick:'KICK',twitch:'TWITCH',tiktok:'TIKTOK',soop:'SOOP',chzzk:'CHZZK'};
  const sub=r=>(r.alts||[]).length?(PS[r.platform]||'')+r.alts.map(([p,v2])=>' / '+(PS[p]||p.toUpperCase())+' '+fmt(v2)).join(''):(PN[r.platform]||'YOUTUBE')+(lv?' · LIVE':'');
  const fitT=(t,w,px,f)=>{t=String(t||'');let n=px;x.font=f(n);while(x.measureText(t).width>w&&n>px*.6){n--;x.font=f(n)}while(x.measureText(t).width>w&&t.length>2)t=t.slice(0,-1);return [t,n]};
  const MED=['#f5c451','#d6dae3','#e0915a'];x.textBaseline='alphabetic';
  const pTop=292,pH=360,PW=296,GP=24;
  [1,0,2].forEach((i,j)=>{const r=R[i];if(!r)return;const bx=72+j*(PW+GP),by=pTop+(i?44:0),bh=pH-(i?44:0),cx=bx+PW/2,col=MED[i];
   x.fillStyle='#13131c';x.fillRect(bx,by,PW,bh);
   if(!i){const gg=x.createLinearGradient(0,by,0,by+bh*.6);gg.addColorStop(0,'rgba(255,210,63,.16)');gg.addColorStop(1,'rgba(255,210,63,0)');x.fillStyle=gg;x.fillRect(bx,by,PW,bh)}
   x.lineWidth=2;x.strokeStyle=col;x.strokeRect(bx+1,by+1,PW-2,bh-2);
   x.textAlign='center';x.fillStyle=col;x.font=N(i?48:58);x.fillText('#'+(i+1),cx,by+54);
   const rr=i?50:58,cy=by+54+18+rr;avatarAt(x,avs[r.vid]||avs[r.name],cx,cy,rr,col,r.name);x.textBaseline='alphabetic';x.textAlign='center';
   const [nm,ns]=fitT(r.name,PW-28,28,n=>`700 ${n}px "Barlow",sans-serif`);x.font=`700 ${ns}px "Barlow",sans-serif`;x.fillStyle='#fff';x.fillText(nm,cx,cy+rr+40);
   x.font=N(54);x.fillText(full(val(r)),cx,cy+rr+92);
   x.font=N(21);x.fillStyle=(r.alts||[]).length?'#b6f23a':'#8d8ca3';x.fillText(fitT(sub(r),PW-24,21,N)[0],cx,cy+rr+124)});
  const rS=pTop+pH+22,RH=Math.min(84,Math.floor((H-STRAP_H-24-rS)/Math.max(1,R.length-3)));x.textAlign='left';
  R.slice(3).forEach((r,k)=>{const y=rS+k*RH;x.fillStyle='#8d8ca3';x.font=N(38);x.fillText(String(k+4).padStart(2,'0'),72,y+RH/2+12);
   avatarAt(x,avs[r.vid]||avs[r.name],176,y+RH/2-4,Math.min(30,RH/2-8),'#262636',r.name);x.textBaseline='alphabetic';
   x.fillStyle='#fff';x.font=B(32);x.fillText(fitT(r.name,520,32,n=>`700 ${n}px "Barlow",sans-serif`)[0],224,y+RH/2-4);
   x.font=N(21);x.fillStyle=(r.alts||[]).length?'#b6f23a':'#8d8ca3';x.fillText(sub(r),224,y+RH/2+24);
   x.textAlign='right';x.fillStyle='#fff';x.font=N(44);x.fillText(full(val(r)),1008,y+RH/2+14);x.textAlign='left';
   x.fillStyle='#1d1d2b';x.fillRect(72,y+RH-6,936,1)});
  x.textBaseline='top';
 }else{
  let i=type==='streamer'?wp.findIndex(w=>hasVid(w,vid)):0;if(i<0){const d=(D.wp||[]).find(w=>w.vid===vid);if(d){wp.push({vid:d.vid,channel:d.channel,logo:d.logo,peak:d.peak,avg:0});wp.sort((a,b)=>b.peak-a.peak);i=wp.findIndex(w=>w.vid===vid)}}
  if(i<0)i=0;const me=wp[i]||{channel:'-',peak:0,avg:0},champ=i===0,GOLD='#f5c451',acc=champ?GOLD:'#b6f23a';
  // spotlight behind the hero
  const sg=x.createRadialGradient(240,330,10,240,330,420);sg.addColorStop(0,champ?'rgba(245,196,81,.20)':'rgba(182,242,58,.14)');sg.addColorStop(1,'rgba(0,0,0,0)');x.fillStyle=sg;x.fillRect(0,150,W,500);
  T(champ?'// WATCH PARTY CHAMPION':`// #${i+1} WATCH PARTY OF THE DAY`,80,198,M(30),acc);
  const r=92,cx=80+r,cy=250+r;
  x.save();x.shadowColor=acc;x.shadowBlur=40;x.beginPath();x.arc(cx,cy,r+8,0,7);x.fillStyle=acc;x.fill();x.restore();
  avatarAt(x,avatar,cx,cy,r,acc,me.channel);
  x.beginPath();x.arc(cx+r*.72,cy+r*.72,30,0,7);x.fillStyle=acc;x.fill();T('#'+(i+1),cx+r*.72,cy+r*.72-19,N(34),'#0a0a14','center');
  const x0=80+2*r+46;let fsz=64;x.font=B(fsz);while(x.measureText(me.channel.toUpperCase()).width>W-80-x0&&fsz>34){fsz-=2;x.font=B(fsz)}
  T(me.channel.toUpperCase(),x0,262,B(fsz),'#ffffff');
  T('PEAK CONCURRENT VIEWERS',x0,262+fsz+14,M(24),'#8d8ca3');
  x.shadowColor=champ?'rgba(245,196,81,.45)':'rgba(182,242,58,.35)';x.shadowBlur=30;T(full(me.peak),x0-4,262+fsz+40,N(120),acc);x.shadowBlur=0;
  const PN={youtube:'YT',kick:'KICK',twitch:'TWITCH',tiktok:'TIKTOK',soop:'SOOP',chzzk:'CHZZK'};
  if((me.alts||[]).length)T((PN[me.platform]||'')+me.alts.map(([p,v2])=>' / '+(PN[p]||p.toUpperCase())+' '+fmt(v2)).join(''),x0,262+fsz+160,M(26),'#8d8ca3');
  const bw=(W-160-40)/3;
  box(80,560,bw,160,'PEAK',fmt(me.peak),me.at?me.at+' IST':'',acc);
  box(80+bw+20,560,bw,160,'AVERAGE',me.avg?fmt(me.avg):'-','while live','#4cc9f0');
  box(80+2*(bw+20),560,bw,160,'RANK',`#${i+1}`,`of ${wp.length} watch parties${RG?' '+RG:''}`,'#eeeef5');
  const sv=D.wp_series||{};
  L=wp.slice(0,5).map((w,j)=>({label:w.channel,color:w.vid===me.vid?acc:'rgba(141,140,163,.55)',pts:sv[w.vid]||[],w:w.vid===me.vid?6:3}));
  const mi=L.findIndex(l=>l.label===me.channel);if(mi>=0)L.push(L.splice(mi,1)[0]);
  let ly=782;x.fillStyle='rgba(255,255,255,.08)';x.fillRect(80,752,W-160,2);T('// TOP 5 WATCH PARTIES'+RGU,80,ly,M(26),'#ff4d5e');T('PEAK',W-250,ly,M(22),'#8d8ca3','right');T('AVG',W-80,ly,M(22),'#8d8ca3','right');ly+=56;
  wp.slice(0,5).forEach((w,j)=>{const hi=w.vid===me.vid,c=j===0?GOLD:hi?'#b6f23a':'#eeeef5';
   if(hi){x.fillStyle='rgba(182,242,58,.08)';x.fillRect(60,ly-10,W-120,60)}
   T(String(j+1),84,ly+4,N(32),c);avatarAt(x,avs[w.vid],142,ly+19,22,j===0?GOLD:'#262636',w.channel);
   T(w.channel.toUpperCase(),176,ly+4,B(30),c,'left',W-250-176-170);T(full(w.peak),W-250,ly+2,N(34),c,'right');T(w.avg?full(w.avg):'-',W-80,ly+2,N(34),'#8d8ca3','right');ly+=64});
 }
 lgeStrap(x,W,H,{when:lgeWhen()});
 return c;
}
function dayTotal(col){col=col||1;const LB=D.last_broadcast;let src=(D.series_all||[]).concat((D.series_recent||[]));
 const m=new Map();src.forEach(r=>m.set(r[0],r));src=[...m.values()].sort((a,b)=>a[0]-b[0]);
 if(LB)src=src.filter(r=>r[0]>=LB.start-60&&r[0]<=LB.end+120);const step=Math.max(1,Math.floor(src.length/900));return src.filter((_,i)=>i%step===0).map(r=>[r[0],r[col]])}
let FMT='post',LAST=null;
function toStory(c,hist){const SC=c.width/1080,W=1080,H=1350,SH=1920,OY=284,s=document.createElement('canvas');s.width=W*SC;s.height=SH*SC;
 const x=s.getContext('2d');x.scale(SC,SC);
 const g=x.createRadialGradient(W*.8,OY,40,W*.8,OY,1200);g.addColorStop(0,hist?'#2a1d5c':'#1f1a3d');g.addColorStop(1,'#0b0b12');x.fillStyle=g;x.fillRect(0,0,W,SH);
 if(!hist){x.fillStyle='rgba(255,255,255,.02)';for(let yy=0;yy<SH;yy+=4)x.fillRect(0,yy,W,1)}
 x.drawImage(c,0,0,W*SC,(H-STRAP_H)*SC,0,OY,W,H-STRAP_H);
 x.drawImage(c,0,(H-STRAP_H)*SC,W*SC,STRAP_H*SC,0,SH-STRAP_H,W,STRAP_H);return s}
function opaque(c){const x=c.getContext('2d');x.save();x.setTransform(1,0,0,1,0,0);x.globalCompositeOperation='destination-over';x.fillStyle='#0b0b12';x.fillRect(0,0,c.width,c.height);x.restore();return c}   // no see-through pixels: apps show them white
let cur=null;
// share studio (/sk.js): the tracker's own card for this button stays as Classic; the studio adds the peak poster,
// the viewer line, watch party bars and leaderboard, the official / watch party split, number tiles, a report, and a
// watch party's rank as an achievement card (owner, 29 Nov)
let SKSER=null;
function tsStudio(){   // the whole tournament (stats card's Share): numbers, official vs watch parties, top co-streamers
 const S=D.summary||{},big=u=>String(u||'').replace(/=s\d+-/,'=s800-'),loc=/india|bgmi/i.test(TITLE+' '+GAME)?'en-IN':'en-US';
 const it=(S.top_peak||[]).map(w=>({name:w.channel,value:w.peak,img:big(w.logo),plat:w.platform,sub:w.day,alt:{value:w.hours,f:'short',label:'hours watched'}}));
 const st=S.status==='final'?'Final stats':S.status==='live'?'Live now':'Ongoing';
 const data={kicker:st,date:(S.first||'')+(S.last&&S.last!==S.first?' to '+S.last:''),title:TITLE,itemsTitle:'Top watch parties',itemsSub:TITLE+' \u00B7 '+S.days+' broadcast days',
  sub:[PLATS(),S.days+' broadcast day'+(S.days===1?'':'s')].join(' \u00B7 '),loc,tz:{tz:'Asia/Kolkata',lb:'IST'},path:location.pathname,
  hero:{value:S.peak,label:'Peak viewers',note:'official + watch parties',at:S.peak_when},
  stats:[{label:'Hours watched',value:S.hours,f:'short'},{label:'Average viewers',value:S.avg,f:'short'},{label:'Watch party peak',value:(S.watch||{}).peak,f:'short'},{label:'Airtime',value:(S.airtime_h||0)+' h'}],
  items:it,metric:'peak viewers',days:(S.day_rows||[]).map(z=>({label:z.day.replace(/^\w+ /,''),value:z.peak})),
  split:[{name:'Official',value:(S.official||{}).hours||0,c:'#ff8a3d'},{name:'Watch parties',value:(S.watch||{}).hours||0,c:'#b6f23a'},{name:'Community',value:(S.community||{}).hours||0,c:'#4cc9f0'}].filter(z=>z.value>0),
  splitTitle:'Share of hours watched',splitLabel:'hours watched',splitF:'short'};
 const text=`${TITLE}${S.status==='final'?' final stats':' so far'}: peak ${full(S.peak)} viewers (${S.peak_when}), ${fmt(S.hours)} hours watched. Top watch party: ${it[0]?it[0].name+' '+full(it[0].value):'-'}.`;
 return {data,designs:['recap','podium','duo','bars','board','grid','split','tiles','peak','curve'],file:TITLE+'-tournament',title:TITLE,text};
}
async function trkStudio(type,vid){
 const LB=D.last_broadcast||{},off=isOff(),wpp=wpByPeak(),RG=RGN(),loc=TITLE&&/india|bgmi/i.test(TITLE+' '+(D.platform_names||[]).join(''))?'en-IN':'en-US';
 if(!SKSER||Date.now()-SKSER.t>120000)try{const x2=await fetch('series?'+AQ+'t='+Math.floor(Date.now()/60000),{cache:'no-store'}).then(r=>r.json());SKSER={t:Date.now(),s:x2.series_all||[]}}catch(e){SKSER={t:Date.now(),s:[]}}
 const ser=(SKSER.s.length?SKSER.s:(D.tail||[])).filter(p=>!LB.start||p[0]>=LB.start-600).map(p=>[p[0],p[1]]);
 const S=(off?offStreams():D.live||[]).filter(inReg),nowT=S.reduce((a,z)=>a+(z.viewers||0),0),sp=LB.split||{};
 const big=u=>String(u||'').replace(/=s\d+-/,'=s800-');
 const ALL=(type==='board'||type==='battle')&&shareAll();
 const useS=type==='streams'&&S.length,items=(useS?S.map(z=>({name:z.channel,value:z.viewers,img:big(z.logo),plat:z.platform,sub:z.kind}))
  :ALL?wpAllBoard().map(w=>({name:w.name,value:w.peak,img:big(w.logo),plat:w.platform,sub:'watch party · '+(w.day||'')}))
  :wpp.map(w=>({name:w.channel,value:w.peak,img:big(w.logo),plat:w.platform,sub:'watch party'}))).filter(i=>i.value>0);
 const j=type==='streamer'?Math.max(0,wpp.findIndex(w=>hasVid(w,vid))):0,w=wpp[j];
 const hwP=(D.platforms||[]).filter(p=>p.hw>0);
 const data={kicker:D.official_live?'Live now':'Tournament',date:ALL?'ALL DAYS':LB.date||'',title:TITLE+(RG?' '+RG:''),sub:[PLATS(),ALL?(D.days||[]).length+' broadcast days':LB.when].filter(Boolean).join(' · '),loc,tz:{tz:'Asia/Kolkata',lb:'IST'},path:location.pathname,
  hero:{value:D.official_live&&type==='streams'?nowT:(LB.peak||D.peak),label:D.official_live&&type==='streams'?'Watching now':'Peak viewers',note:'official + watch parties',at:LB.peak_when?'at '+LB.peak_when+(LB.day?', '+LB.day:''):''},
  stats:[{label:'Average viewers',value:LB.avg||D.avg,f:'short'},D.peak_official?{label:'Official at peak',value:sp.official||D.peak_official,f:'short'}:null,D.peak_watch?{label:'Watch parties at peak',value:sp.watch||D.peak_watch,f:'short'}:null,
   hwP.length?{label:'Hours watched',value:hwP.reduce((a,p)=>a+p.hw,0),f:'short'}:null].filter(Boolean),
  items,itemsTitle:useS?(off?'Biggest streams':'Live streams'):'Watch party leaders',metric:useS?'viewers':'peak viewers',
  series:ser,days:(D.days||[]).map(z=>({label:z.day.replace(/^\w+ /,''),value:z.peak})),
  split:(sp.official||sp.watch)?[{name:'Official streams',value:sp.official||0,c:'#ff8a3d'},{name:'Watch parties',value:sp.watch||0,c:'#b6f23a'},sp.community?{name:'Community',value:sp.community,c:'#4cc9f0'}:null].filter(z=>z&&z.value>0)
   :hwP.map(p=>({name:p.name,key:p.platform,value:p.hw})),splitTitle:(sp.official||sp.watch)?'Who people watched':'Hours watched by platform',splitLabel:(sp.official||sp.watch)?'at the peak':'hours watched',splitF:(sp.official||sp.watch)?'full':'short',
  badge:w?{rank:j+1,line:'Watch party',name:w.channel,scope:TITLE+(LB.date?' · '+LB.date:''),value:w.peak,metric:'peak viewers',avatar:big(w.logo),plat:w.platform}:null};
 const designs=type==='streamer'?['badge','peak','bars','board']:type==='board'||type==='battle'?['bars','board','podium','grid','badge','peak']:type==='split'?['split','peak','tiles','curve']:['peak','curve','bars','board','split','tiles','badge'];
 return {data,designs,file:TITLE+'-'+type,title:TITLE};
}
async function openShare(type,vid,Q){
 if(type==='summary'){if(window.SK){const st=tsStudio();SK.open({...st,text:st.text+' '+URLX+' @letsgrowesports'})}return}
 if(!Q&&window.SK&&type!=='history'){LAST=[type,vid];try{const st=await trkStudio(type,vid);let first=null;
   const cl=async f=>{if(f!=='story'&&first)return first;const r=await openShare(type,vid,{fmt:f==='story'?'story':'post'});if(f!=='story')first=r.blob;return r.blob};
   const r0=await openShare(type,vid,{fmt:'post'});first=r0.blob;
   SK.open({...st,text:r0.text+' '+URLX+' @letsgrowesports',extra:[{id:'classic',name:'Classic',blob:cl}]});return}catch(e){console.log('studio',e)}}
 const KEEPF=FMT;if(Q&&Q.fmt)FMT=Q.fmt;let BLOBR=null;const BLOBP=new Promise(r=>{BLOBR=r});
 if(!Q)LAST=[type,vid];
 try{await Promise.all([document.fonts.ready,window.lgeReady?lgeReady():0])}catch(e){}
 if(!Q){const mi=document.getElementById('mimg');mi.removeAttribute('src');mi.alt='Making the image...';cur=null;document.getElementById('modal').classList.add('on')}
 const big=u=>String(u||'').replace(/=s\d+-/,'=s800-');let av=null;avs={};
 if(type==='streams'){const S=(isOff()?offStreams():D.live||[]).filter(inReg).slice(0,FMT==='story'?15:10);
  const ims=await Promise.all(S.map(s=>loadImg(big(s.logo))));S.forEach((s,k)=>{if(ims[k])avs[s.vid]=ims[k]});
  if(LIVE&&(!D.spark||Date.now()-(window._spT||0)>120000))try{const x2=await fetch('series?'+AQ+'t='+Math.floor(Date.now()/60000),{cache:'no-store'}).then(r=>r.json());D.spark=x2.spark;window._spT=Date.now()}catch(e){}}
 if(type==='battle'||type==='streamer'||type==='board'){
  const w=wpByPeak(),list=type==='board'?boardRows().slice(0,FMT==='story'?15:10).map(r=>({vid:r.vid,name:r.name,logo:r.logo})):w.slice(0,5).map(x=>({vid:x.vid,logo:x.logo||logoOf(x.channel)}));
  const me=type==='streamer'?(w.find(x=>hasVid(x,vid))||(D.wp||[]).find(x=>x.vid===vid)):w[0];
  const ims=await Promise.all(list.slice(0,16).map(l=>loadImg(big(l.logo))));list.slice(0,16).forEach((l,k)=>{if(ims[k]){avs[l.vid]=ims[k];if(l.name)avs[l.name]=ims[k]}});
  if(me&&type!=='board')av=avs[me.vid]||await loadImg(big(me.logo||logoOf(me.channel)))}
 const mk=a=>{const c0=opaque(card(type,vid,a));return FMT==='story'&&c0.height<c0.width*1.5?opaque(toStory(c0,type==='history')):c0};
 let c=mk(av);const done=(b,ext)=>{BLOBR(b);if(Q)return;cur={blob:b,name:`${TITLE.toLowerCase().replace(/[^a-z0-9]+/g,'-')}-${type}${FMT==='story'?'-story':''}.${ext||'png'}`};document.getElementById('mimg').src=URL.createObjectURL(b)};
 // X re-compresses images over 5 MB hard: keep the PNG if it's under 4.5 MB, else a near-lossless JPEG
 const enc=cv=>cv.toBlob(b=>{if(b&&b.size<=4.5e6)done(b,'png');else cv.toBlob(j=>done(j,'jpg'),'image/jpeg',.95)},'image/png');
 try{enc(c)}catch(e){avs={};c=mk(null);enc(c)}
 FMT=KEEPF;
 const wp=D.wp||[],i=wp.findIndex(w=>w.vid===vid);
 const dpk=wp.slice().sort((a,b)=>b.peak-a.peak),today=(D.days||[]).slice(-1)[0]||{},nowT=(D.live||[]).reduce((a,s)=>a+s.viewers,0);
 const LB=D.last_broadcast||{},wpp=wpByPeak(),RG=RGN(),RGS=RG?' '+RG:'';let text;
 if(type==='history'){const t=[...hist()].sort((a,b)=>b[2]-a[2])[0];text=`BGMI viewership till date: all-time high ${t[2]}K (${HNAME[t[0]]} 20${t[1]}). ${(()=>{const c=hist().find(ISCUR);return c?TITLE+' so far: '+c[2]+'K.':''})()}`}else
 if(type==='streams'){const S=(isOff()?offStreams():D.live||[]).filter(inReg),tt=RG?S.reduce((a,s)=>a+s.viewers,0):isOff()?LB.peak:nowT;
  text=RG?`${TITLE}, streams${RGS}${isOff()?` (${LB.date||''})`:' live now'}. Top: ${S.slice(0,3).map(s=>`${s.channel} ${fmt(s.viewers)}`).join(' | ')}.`
   :isOff()?`${TITLE}: ${full(tt||0)} combined peak across ${S.length} streams. Top: ${S.slice(0,3).map(s=>`${s.channel} ${fmt(s.viewers)}`).join(' | ')}.`:`${TITLE} live now: ${full(tt)} watching across ${S.length} streams. Top: ${S.slice(0,3).map(s=>`${s.channel} ${fmt(s.viewers)}`).join(' | ')}.`}else
 if(type==='board'){const R0=boardRows(),lv=R0.some(r=>r.status==='live'),R=lv?R0.filter(r=>r.status==='live'):R0.filter(r=>r.peak).sort((a,b)=>b.peak-a.peak);
  text=R.length?`${TITLE} watch party leaderboard${RGS}${lv?', live now':shareAll()?' (all days, peak)':` (${LB.date||''}, peak)`}: ${R.slice(0,3).map((r,j)=>`${j+1}. ${r.name} ${fmt(lv?r.viewers:r.peak)}`).join(' | ')}.`
   :`${TITLE} watch parties${RGS}: ${R0.length} streamers.`}
 else if(type==='streamer'){const j=wpp.findIndex(w=>hasVid(w,vid)),w=wpp[j]||{};text=`${w.channel} was the #${j+1} watch party${RGS} of ${TITLE} on ${LB.date||'the day'}, peaking at ${full(w.peak)} concurrent viewers${w.avg?` (average ${full(w.avg)})`:''}.`}
 else if(type==='split')text=`${TITLE} ${LB.date||''}: official streams peaked at ${full(D.peak_official)}, watch parties at ${full(D.peak_watch)} concurrent viewers on ${PLATS()}.`;
 else if(type==='battle'){const w=wpp[0]||{};text=`${TITLE} watch party battle${RGS} (${LB.date||''}): ${wpp.slice(0,3).map((x,j)=>`${j+1}. ${x.channel} ${fmt(x.peak)}`).join(' | ')}.`}
 else text=`${TITLE} peaked at ${full(LB.peak||D.peak)} concurrent viewers on ${PLATS()} on ${LB.date||'the day'} (${LB.peak_when||''})${D.official_live?`, ${full((D.live||[]).reduce((a,s)=>a+s.viewers,0))} watching right now`:''}.`;
 text+=' Live tracker:';
 if(Q)return {blob:await BLOBP,text};
 document.getElementById('mt').textContent=type==='streamer'?'Share your rank':'Share';
 window._xurl='https://x.com/intent/post?text='+encodeURIComponent(text+' '+URLX+' via @letsgrowesports');
 document.getElementById('modal').classList.add('on');cur&&(cur.text=text);window._shareText=text;
}
document.getElementById('mclose').onclick=()=>document.getElementById('modal').classList.remove('on');
document.getElementById('mfmt').onclick=e=>{const b=e.target.closest('button');if(!b||b.dataset.f===FMT)return;FMT=b.dataset.f;
 document.querySelectorAll('#mfmt button').forEach(z=>z.classList.toggle('on',z===b));if(LAST)openShare(...LAST)};
document.getElementById('modal').onclick=e=>{if(e.target.id==='modal')e.target.classList.remove('on')};
document.getElementById('mdl').onclick=()=>{if(!cur)return;const a=document.createElement('a');a.href=URL.createObjectURL(cur.blob);a.download=cur.name;a.click()};
async function shareTo(app){if(!cur)return;const f=new File([cur.blob],cur.name,{type:cur.blob.type||'image/png'}),t=window._shareText+' '+URLX+' @letsgrowesports';
 const mob=/Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
 if(mob&&navigator.canShare&&navigator.canShare({files:[f]})){try{await navigator.share({files:[f],text:t});return}catch(e){if(e&&e.name==='AbortError')return}}
 document.getElementById('mdl').click();
 if(app==='x')window.open(window._xurl,'_blank','noopener');
 else{window.open('https://www.instagram.com/','_blank','noopener');document.getElementById('mhint').textContent='Image downloaded. Upload it as a post or story on Instagram (on desktop: Create, then select the image).'}}
document.getElementById('mig').onclick=()=>shareTo('ig');document.getElementById('mxb').onclick=()=>shareTo('x');
// ---------- status + polling ----------
function countdown(){const el=document.getElementById('cd');if(!el)return null;
 const ns=D.next_start,left=ns?ns-nowS():0;if(D.official_live||!ns||!cdMode()){el.style.display='none';return null}
 if(left<=0){el.style.display='block';document.getElementById('cdv').textContent='STARTING SOON';document.getElementById('cdw').textContent='The page switches to live viewers as soon as the stream starts.';return 1}
 el.style.display='block';const d=Math.floor(left/86400),h=Math.floor(left%86400/3600),m=Math.floor(left%3600/60),sec=Math.floor(left%60),p=n=>String(n).padStart(2,'0');
 document.getElementById('cdv').textContent=(d?d+'D ':'')+`${p(h)}:${p(m)}:${p(sec)}`;
 document.getElementById('cdw').textContent=new Date(ns*1000).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',weekday:'short',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})+' IST';
 return left}
function status(){if(ENDED){['st','nx'].forEach(i=>{const e=document.getElementById(i);if(e)e.style.display='none'});const a=document.getElementById('ago');if(a)a.parentNode.style.display='none';return}const cdl=countdown();
 const age=D.updated?Math.max(0,nowS()-D.updated):null;
 document.getElementById('ago').textContent=age===null?'-':age<60?`${age.toFixed(0)}s`:age<3600?`${Math.floor(age/60)}m`:age<86400?`${Math.floor(age/3600)}h`:`${Math.floor(age/86400)}d`;
 const st=document.getElementById('st'),t=document.getElementById('stt'),live=D.official_live&&(D.live||[]).length>0;
 if(!LIVE){st.className='pill off';t.textContent='SNAPSHOT'}
 else if(failing){st.className='pill warn';t.textContent='RECONNECTING'}
 else if(age!==null&&age>Math.max(15,D.every*6)&&live){st.className='pill warn';t.textContent='DELAYED'}
 else if(live){st.className='pill';t.textContent=`LIVE // EVERY ${D.every}S`}
 else if(cdl){st.className='pill';t.textContent='STARTS IN '+document.getElementById('cdv').textContent}
 else{st.className='pill off';t.textContent='OFFICIAL OFFLINE'}
 const nx=document.getElementById('nx');if(!LIVE||cdl){nx.style.display='none';return}nx.style.display="";
 const left=Math.max(0,EVERY-(Date.now()-lastFetch));document.getElementById('nxt').textContent=(left/1000).toFixed(1)+'s';
 document.getElementById('rp').setAttribute('stroke-dashoffset',44*(left/EVERY));
}
function merge(a,tail){a=a||[];const last=a.length?a[a.length-1][0]:0;for(const r of tail||[])if(r[0]>last)a.push(r);return a}
let lastSeries=Date.now();
let DM=null;
function demoInit(m){const now=Date.now()/1000;DM={mode:m,t0:now-2.5*3600,hist:{},tot:[],last:0};
 DM.off=[{vid:'o1',channel:'KRAFTON INDIA ESPORTS',title:'[HINDI] '+DNAME+' | Grand Finals #BGMILIVE',base:190000,ph:0,logo:DLOGO['KRAFTON INDIA ESPORTS']||''},{vid:'o2',channel:'KRAFTON INDIA ESPORTS',title:'[ENGLISH] '+DNAME+' | Grand Finals',base:14000,ph:1,logo:DLOGO['KRAFTON INDIA ESPORTS']||''},{vid:'o3',channel:'KRAFTON INDIA ESPORTS',title:'[MAP STREAM] '+DNAME+' | Grand Finals',base:3500,ph:2,logo:DLOGO['KRAFTON INDIA ESPORTS']||''}];
 DM.st=ROSTERN.map((n,i)=>({vid:'w'+i,channel:n,title:`${DNAME} Grand Finals watch party with ${n}`,base:i%5===4?0:Math.round(70000/Math.pow(i+1,.75)),ph:Math.random()*6,logo:DLOGO[n]||''}));
 for(let t=DM.t0;t<=now-200;t+=30)demoStep(t);for(let t=now-200;t<=now;t+=2)demoStep(t)}
function demoVal(s,t){const p=(t-DM.t0)/3600;return Math.max(0,Math.round(s.base*(.62+.38*Math.sin(p*2.4+s.ph))*(1+.06*Math.sin(t/7+s.ph))*(.97+.06*Math.random())))}
function demoStep(t){let o=0,w=0;DM.off.concat(DM.st).forEach(s=>{if(!s.base)return;const v=demoVal(s,t);(DM.hist[s.vid]=DM.hist[s.vid]||[]).push([Math.round(t),v]);s.cur=v;s.peak=Math.max(s.peak||0,v);if(s.vid[0]==='o')o+=v;else w+=v});DM.tot.push([Math.round(t),o+w,o,w,0]);DM.last=t}
function demoData(){const now=Date.now()/1000;if(!DM)demoInit('live');while(DM.last+2<=now)demoStep(DM.last+2);
 const liveM=DM.mode==='live',endM=DM.mode==='ended',all=DM.off.concat(DM.st).filter(s=>s.base),tf=t=>new Date(t*1000).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit'})+' IST';
 const pk=DM.tot.reduce((a,r)=>r[1]>a[1]?r:a),live=liveM?all.map(s=>({vid:s.vid,channel:s.channel,title:s.title,kind:s.vid[0]==='o'?'official':'watch party',viewers:s.cur,url:'#',logo:s.logo||''})).sort((a,b)=>b.viewers-a.viewers):[];
 const wp=DM.st.filter(s=>s.base).map(s=>({vid:s.vid,channel:s.channel,viewers:liveM?s.cur:0,url:'#',logo:s.logo||'',peak:s.peak})).sort((a,b)=>b.viewers-a.viewers||b.peak-a.peak).slice(0,8);
 const ws={};wp.forEach(w=>ws[w.vid]=DM.hist[w.vid]);
 const roster=DM.st.map(s=>({name:s.channel,logo:s.logo||'',url:'#',vid:s.base?s.vid:'',status:!s.base?'upcoming':liveM?'live':endM?'ended':'upcoming',viewers:liveM&&s.base?s.cur:0,peak:liveM||endM?s.peak||0:0})).sort((a,b)=>({live:0,ended:1,upcoming:2}[a.status]-{live:0,ended:1,upcoming:2}[b.status])||b.viewers-a.viewers||b.peak-a.peak||a.name.localeCompare(b.name));
 const LBs=all.map(s=>({vid:s.vid,channel:s.channel,title:s.title,kind:s.vid[0]==='o'?'official':'watch party',viewers:s.peak,avg:Math.round((DM.hist[s.vid]||[]).reduce((a,r)=>a+r[1],0)/Math.max(1,(DM.hist[s.vid]||[]).length)),at:tf(DM.t0+3600).replace(' IST',''),url:'#',logo:s.logo||''})).sort((a,b)=>b.viewers-a.viewers);
 return{name:DNAME,ticks:DM.tot.length,now,every:2,method:'demo data',updated:DM.last,official_live:liveM,next_start:liveM||endM?null:(DSTART>now?DSTART:now+5*3600),live,wp,wp_series:ws,roster,
  peak:pk[1],peak_when:tf(pk[0]),avg:Math.round(DM.tot.reduce((a,r)=>a+r[1],0)/DM.tot.length),peak_official:Math.max(...DM.tot.map(r=>r[2])),peak_watch:Math.max(...DM.tot.map(r=>r[3])),
  days:[{day:DDAY,peak:pk[1],at:tf(pk[0]).replace(' IST',''),avg:Math.round(pk[1]*.6)}],series_all:DM.tot.slice(),series_recent:DM.tot.slice(),
  last_broadcast:{start:DM.t0,end:DM.last,peak:pk[1],peak_at:pk[0],peak_when:tf(pk[0]),split:{official:pk[2],watch:pk[3],community:0},streams:LBs,when:'Today, demo',day:'Today',date:DDAY.toUpperCase(),avg:Math.round(DM.tot.reduce((q,r)=>q+r[1],0)/Math.max(1,DM.tot.length)),peak_official:Math.max(0,...DM.tot.map(r=>r[2])),peak_watch:Math.max(0,...DM.tot.map(r=>r[3]))}}}
function demoBar(){if(!DEMO)return;const b=document.createElement('div');b.className='demo';b.innerHTML='DEMO <button data-m="countdown">COUNTDOWN</button><button data-m="live">LIVE</button><button data-m="ended">ENDED</button>';document.body.appendChild(b);
 const mk=()=>b.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x.dataset.m===DM.mode));mk();
 b.querySelectorAll('button').forEach(x=>x.onclick=()=>{DM.mode=x.dataset.m;D=demoData();mode=null;document.getElementById('app').innerHTML='';render();mk()})}
async function tick(){
 if(DEMO){lastFetch=Date.now();D=demoData();render();return}
 if(document.hidden){lastFetch=Date.now();return}
 lastFetch=Date.now();
 try{const r=await fetch('data?'+AQ+'t='+Math.floor(Date.now()/2000),{cache:'no-store'});if(!r.ok)throw 0;const j=await r.json();
  if(j.code&&PAGECODE&&j.code!==PAGECODE&&!(document.getElementById('modal')||{classList:{contains:()=>0}}).classList.contains('on')
     &&!((document.getElementById('skm')||{}).style||{}).display?.startsWith('b')){
   let k='';try{k=sessionStorage.getItem('lge_rl')||''}catch(e){}
   if(k!==j.code){try{sessionStorage.setItem('lge_rl',j.code)}catch(e){}location.reload();return}}
  const sr=merge(D.series_recent,j.tail),sa=D.series_all||[];
  if(j.tail&&j.tail.length&&(!sa.length||j.tail[j.tail.length-1][0]-sa[sa.length-1][0]>60))sa.push(j.tail[j.tail.length-1]);
  const cut=(sr.length?sr[sr.length-1][0]:0)-6*3600;while(sr.length&&sr[0][0]<cut)sr.shift();
  const ws=D.wp_series||{};for(const [v,t] of Object.entries(j.wp_tail||{}))ws[v]=merge(ws[v],t);
  D={...j,series_recent:sr,series_all:sa,wp_series:ws,spark:D.spark};skew=Date.now()/1000-D.now;failing=false;render();
  const need=(D.wp||[]).some(w=>!ws[w.vid]);
  if(need||Date.now()-lastSeries>300000){lastSeries=Date.now();fetch('series?'+AQ+'t='+Math.floor(Date.now()/60000),{cache:'no-store'}).then(x=>x.json()).then(x=>{D.series_all=x.series_all;D.series_recent=x.series_recent;D.spark=x.spark;
   const w2=x.wp_series||{};for(const [v,t] of Object.entries(D.wp_series||{}))w2[v]=merge(w2[v],t.filter(r=>!w2[v]||r[0]>w2[v][w2[v].length-1][0]));D.wp_series=w2}).catch(()=>{})}
 }catch(e){failing=true}
}
async function boot(){
 // full numbers only for people with access (tracker/access.py); everyone else gets the top of the page (owner, 17 Dec)
 try{if(!DEMO&&LIVE&&window.LGE_ME){const j=await Promise.race([LGE_ME,new Promise(r=>setTimeout(()=>r({}),3000))]);ME=j||{};
  const a=ME.ev_access||[],k=location.pathname.split('/')[2]||'';if(a.includes('*')||a.includes(k))AQ='auth=1&'}}catch(e){}
 if(DEMO){D=demoData();demoBar()}
 else if(LIVE){document.getElementById('app').innerHTML='<div class="card" style="margin-top:12px;text-align:center;padding:40px" class="mono">LOADING LIVE NUMBERS...</div>';
  try{const t=Math.floor(Date.now()/2000);const [a,b]=await Promise.all([fetch('data?'+AQ+'t='+t,{cache:'no-store'}).then(r=>r.json()),fetch('series?'+AQ+'t='+Math.floor(Date.now()/60000),{cache:'no-store'}).then(r=>r.json())]);
   const ws=b.wp_series||{};for(const [v,tl] of Object.entries(a.wp_tail||{}))ws[v]=merge(ws[v],tl);
   D={...a,series_all:b.series_all,series_recent:merge(b.series_recent,a.tail),wp_series:ws,spark:b.spark};lastSeries=Date.now()}catch(e){}}
 skew=Date.now()/1000-(D.now||Date.now()/1000);
 render();setInterval(status,100);requestAnimationFrame(loop);lastFetch=Date.now();
 if(LIVE)setInterval(tick,EVERY);
}
boot();
(function(){let sid=null;try{sid=sessionStorage.getItem('lg_sid')}catch(e){}
 if(!sid){sid=Math.random().toString(36).slice(2)+Date.now().toString(36);try{sessionStorage.setItem('lg_sid',sid)}catch(e){}}
 let ref='';try{ref=document.referrer?new URL(document.referrer).hostname:''}catch(e){}
 const hit=()=>{if(document.hidden||!LIVE)return;try{fetch('hit',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json'},body:JSON.stringify({sid,ref,w:window.innerWidth,p:location.pathname})}).catch(()=>{})}catch(e){}};
 hit();setInterval(hit,30000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)hit()})})();
</script>__SK__</body></html>
"""


def chart_png(key: str = None):
    """PNG bytes of viewers over time, or None if matplotlib isn't installed / no data."""
    ev = events.get(key)
    if not ev:
        return None
    st = events.stats(ev["key"])
    if not st.get("series"):
        return None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.dates as mdates
    except ImportError:
        return None
    xs = [datetime.fromtimestamp(s[0], events.REPORT_TZ) for s in st["series"]]
    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=130)
    for idx, label, color, lw in ((1, "Total", "#141821", 2.2), (2, "Official", "#f5a524", 1.4),
                                  (3, "Watch parties", "#17c964", 1.4), (4, "Community", "#5b8cff", 1.4)):
        ax.plot(xs, [s[idx] for s in st["series"]], label=label, color=color, linewidth=lw)
    pk = max(st["series"], key=lambda s: s[1])
    ax.annotate(f"Peak {events.fmt_n(pk[1])} concurrent", (datetime.fromtimestamp(pk[0], events.REPORT_TZ), pk[1]),
                textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9)
    ax.set_title(f"{ev['name']}: concurrent viewers on {' + '.join(st.get('platform_names') or ['YouTube'])} (IST)", fontsize=12, loc="left")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M", tz=events.REPORT_TZ))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: events.fmt_n(v)))
    ax.grid(alpha=.25)
    ax.set_ylim(bottom=0)
    ax.legend(loc="upper left", fontsize=8, frameon=False)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()
