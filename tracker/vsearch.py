"""Videos in the search bar (owner, 19 Dec: "in search bar, i want the results to show the videos as well, if i search
a particular video title, it should display" and then "i want all the videos ... keep adding video every 10 minutes ...
based on number of views").

An in-memory index of every video title in yt_videos (YouTube videos and live streams, Twitch / Kick VODs), in tiers
by how watched it is (score = views + 20 x live peak; tier = a tenth of a power of ten), biggest tier first, so a
search's first hits are the biggest videos. Each tier is a few segments of up to SEG rows: lower-case titles in one
string (emoji dropped, so 1 to 2 bytes a character), ids in another, plus arrays of offsets and scores and a bytearray
of India flags: about 100 to 150 bytes a video.

Built in the background in short reads by rowid (like the channel index, scene._search_build), twice:
  1. count: how many videos, and how many bytes they would take, in each tier;
  2. keep: every tier from the top while the total fits VIDX_MB (and the server keeps MEM_FLOOR MB free); if the
     database ever outgrows that, the smallest videos wait and /api/health "video_index" says from what score.
Rebuilt every REBUILD seconds (views change). Every NEW_EVERY seconds the videos added since are read (all of them,
in reads of 5,000) into their tier, so a new video is searchable within ten minutes.
Live streams that aren't in yt_videos yet come from the scan's live list (a channel with one stream: its title).
"""
import array
import bisect
import math
import os
import re
import threading
import time

VIDX_MB = int(os.getenv("VIDX_MB", "3500"))            # the index's memory at most
MEM_FLOOR = int(os.getenv("VIDX_MEM_FLOOR", "3000"))   # MB the server keeps free; below it, no more videos are added
CHUNK = 20000
SEG = 50000
REBUILD = 12 * 3600
NEW_EVERY = 600
NB = 100                                               # tiers: int(10 x log10(score + 1)), 0..99
_ASTRAL = re.compile(r"[\U00010000-\U0010FFFF]")
_LOCK = threading.Lock()
_V = {"ts": 0, "tiers": {}, "pend": {}, "n": 0, "bytes": 0, "maxrow": 0, "busy": False, "build_s": 0, "failed": 0,
      "read": 0, "total": 0, "floor": 0, "stopped": "", "phase": "", "added_new": 0}


def _low(t: str) -> str:
    return _ASTRAL.sub("", (t or "").lower()).replace("\n", " ").strip()


def _score(views, peak) -> int:
    return min(int((views or 0) + (peak or 0) * 20), 4_000_000_000)


def _tier(score: int) -> int:
    return min(NB - 1, int(10 * math.log10(score + 1)))


def _est(title: str, vid: str) -> int:
    """Bytes a video takes in the index (title 1 or 2 bytes a character, id, offsets, score, flag)."""
    w = 2 if any(ord(ch) > 255 for ch in title) else 1
    return (len(title) + 1) * w + len(vid) + 1 + 13


def _mem_free() -> int:
    try:
        with open("/proc/meminfo") as f:
            return next((int(x.split()[1]) // 1024 for x in f if x.startswith("MemAvailable:")), 99999)
    except Exception:
        return 99999


def _read(after: int, limit: int = CHUNK, india: bool = True):
    from tracker import store, scene
    ch = "COALESCE(ch.india,0)" if india else "0"
    join = "LEFT JOIN sc_vstreams s ON s.vid=v.vid" + (" LEFT JOIN sc_channels ch ON ch.sid=v.sid" if india else "")
    with store.reading():
        return scene._db().execute(f"SELECT v.rowid, v.vid, v.title, COALESCE(v.views,0), COALESCE(s.peak,0), {ch} "
                                   f"FROM yt_videos v {join} WHERE v.rowid>? ORDER BY v.rowid LIMIT ?", (after, limit)).fetchall()


def _scan(fn, india=True) -> int:
    """Every row of yt_videos through fn(rows), in short reads. The last rowid read (-1: gave up).
    A read stopped by the log checkpointer (it interrupts readers) is read again from where it was, many times over
    (20 Dec: the first build on the server read 10.8M rows, then gave up after 5 stopped reads in a row)."""
    last, tries = 0, 0
    while True:
        try:
            rows = _read(last, CHUNK, india)
            tries = 0
        except Exception as e:
            tries += 1
            _V["last_error"] = f"after rowid {last}: {str(e)[:100]}"
            if tries > 60:
                print(f"Video index: gave up {_V['last_error']}")
                _V["failed"] += 1
                return -1
            time.sleep(min(30, 2 * tries))
            continue
        if not rows:
            return last
        if fn(rows) is False:
            return rows[-1][0]
        last = rows[-1][0]
        time.sleep(0.05)                          # leave room for the scan and the pages


def _segment(items: list) -> dict:
    """items: (score, vid, low title, india) -> one searchable block, biggest first."""
    items.sort(reverse=True)
    starts, vst, parts, ids, pos, vp = array.array("I"), array.array("I"), [], [], 0, 0
    for sc, vid, low, _ in items:
        starts.append(pos)
        parts.append(low)
        pos += len(low) + 1
        vst.append(vp)
        ids.append(vid)
        vp += len(vid) + 1
    return {"text": "\n".join(parts) + "\n", "starts": starts, "vids": "\n".join(ids) + "\n", "vst": vst,
            "score": array.array("I", (it[0] for it in items)), "india": bytearray(it[3] for it in items), "n": len(items)}


def build():
    if _V["busy"]:
        return
    _V["busy"] = True
    t0 = time.time()
    try:
        # 1. count: videos and bytes in each tier
        cnt, byt = [0] * NB, [0] * NB
        _V["phase"] = "counting"

        def count(rows):
            for _, vid, title, views, peak, _i in rows:
                if title:
                    t = _tier(_score(views, peak))
                    cnt[t] += 1
                    byt[t] += _est(title, vid)
            _V["read"] = sum(cnt)
        if _scan(count, india=False) < 0:
            return
        # what fits: VIDX_MB, and the memory the server has now (the old index stays until the new one is ready)
        budget = min(VIDX_MB, max(0, _mem_free() - MEM_FLOOR)) * 1_000_000
        floor, used = 0, 0
        for t in range(NB - 1, -1, -1):
            if used + byt[t] > budget:
                floor = t + 1
                break
            used += byt[t]
        min_score = 0 if floor == 0 else int(10 ** (floor / 10)) - 1
        # 2. keep
        _V["phase"] = "reading"
        tiers, pend, kept, stop = {}, {}, [0], [""]

        def keep(rows):
            for _, vid, title, views, peak, india in rows:
                if not title:
                    continue
                sc = _score(views, peak)
                t = _tier(sc)
                if t < floor:
                    continue
                p = pend.setdefault(t, [])
                p.append((sc, vid, _low(title), 1 if india else 0))
                if len(p) >= SEG:
                    tiers.setdefault(t, []).append(_segment(p))
                    pend[t] = []
                kept[0] += 1
            _V["read"] = kept[0]
            if _mem_free() < MEM_FLOOR:
                stop[0] = f"stopped at {kept[0]:,} videos: the server had less than {MEM_FLOOR} MB free"
                return False
        last = _scan(keep)
        if last < 0:
            return
        for t, p in pend.items():
            if p:
                tiers.setdefault(t, []).append(_segment(p))
        size = sum(len(s["text"]) + len(s["vids"]) + 13 * s["n"] for segs in tiers.values() for s in segs)
        with _LOCK:
            _V.update(tiers=tiers, pend={}, n=kept[0], bytes=size, ts=time.time(), maxrow=last, total=sum(cnt),
                      floor=min_score, stopped=stop[0], build_s=round(time.time() - t0), added_new=0)
        print(f"Video index: {kept[0]:,} of {sum(cnt):,} videos, {size / 1e6:.0f} MB, in {time.time() - t0:.0f}s"
              + (f", from score {min_score:,}" if min_score else "") + (f"; {stop[0]}" if stop[0] else ""))
    except Exception as e:
        print(f"Video index build: {str(e)[:150]}")
        _V["failed"] += 1
    finally:
        _V["busy"] = False
        _V["phase"] = ""


def add_new() -> int:
    """Every video added since the last read goes into its tier (searchable at once). How many."""
    if not _V["ts"] or _V["busy"]:
        return 0
    added = 0
    while _mem_free() >= MEM_FLOOR:
        try:
            rows = _read(_V["maxrow"], 5000)
        except Exception as e:
            print(f"Video index (new): {str(e)[:120]}")
            break
        if not rows:
            break
        with _LOCK:
            for _, vid, title, views, peak, india in rows:
                if not title:
                    continue
                sc = _score(views, peak)
                t = _tier(sc)
                p = _V["pend"].setdefault(t, [])
                p.append((sc, vid, _low(title), 1 if india else 0))
                if len(p) >= 5000:
                    _V["tiers"].setdefault(t, []).append(_segment(p))
                    _V["pend"][t] = []
                added += 1
                _V["bytes"] += _est(title, vid)
            _V["maxrow"] = rows[-1][0]
        if len(rows) < 5000:
            break
    with _LOCK:
        _V["n"] += added
        _V["added_new"] += added
    return added


def loop():
    time.sleep(int(os.getenv("VIDX_DELAY", "240")))     # after the start's own work
    while True:
        build()
        if not _V["ts"]:                    # it didn't finish: again in 10 minutes, not in 12 hours
            time.sleep(NEW_EVERY)
            continue
        until = time.time() + REBUILD
        while time.time() < until:
            time.sleep(NEW_EVERY)
            add_new()


def _words(q: str) -> list:
    return [w for w in _low(q).split() if w]


def _seg_find(s: dict, key: str, ws: list, ind: bool, out: list, want: int):
    text, starts, n = s["text"], s["starts"], s["n"]
    pos, looked = 0, 0
    while len(out) < want and looked < 5000:
        i = text.find(key, pos)
        if i < 0:
            return
        k = bisect.bisect_right(starts, i) - 1
        end = starts[k + 1] - 1 if k + 1 < n else len(text) - 1
        looked += 1
        if (not ind or s["india"][k]) and all(w in text[starts[k]:end] for w in ws):
            a = s["vst"][k]
            out.append((s["score"][k], s["vids"][a:s["vids"].index("\n", a)]))
        pos = end + 1


def find(q: str, region: str = "global", limit: int = 8) -> list:
    """(score, video id) whose title holds every word of q, biggest tier first."""
    ws = _words(q)
    if not ws or len(" ".join(ws)) < 3:
        return []
    key, ind = max(ws, key=len), region == "in"
    with _LOCK:
        tiers = {t: list(v) for t, v in _V["tiers"].items()}
        pend = {t: list(v) for t, v in _V["pend"].items()}
    out = []
    for t in sorted(set(tiers) | set(pend), reverse=True):
        for s in tiers.get(t, []):
            _seg_find(s, key, ws, ind, out, limit * 2)
        for sc, vid, low, inn in pend.get(t, []):
            if len(out) >= limit * 2:
                break
            if (not ind or inn) and all(w in low for w in ws):
                out.append((sc, vid))
        if len(out) >= limit:
            break
    seen, res = set(), []
    for sc, vid in sorted(out, reverse=True):
        if vid not in seen:
            seen.add(vid)
            res.append((sc, vid))
    return res[:limit]


def _tmatch(q: str, t: str) -> float:
    """How well a title matches: 1 the words as a phrase on word edges, .8 the phrase anywhere, .5 every word somewhere."""
    q, t = " ".join(_words(q)), _low(t)
    if not q or not t:
        return 0.0
    if re.search(r"(^|[^0-9a-z])" + re.escape(q) + r"($|[^0-9a-z])", t):
        return 1.0
    return .8 if q in t else .5


def search(q: str, region: str = "global", limit: int = 8, vkind: str = "any", since: float = 0, order: str = "relevance") -> list:
    """The search bar's VIDEOS: live streams whose title matches first, then the index's hits, with what a row shows.
    vkind: any | video (uploads, no Shorts, no past live streams) | short | live (live now and past live streams);
    since: uploaded after this time; order: relevance (phrase match, then how watched) | popularity (most watched) | date."""
    from tracker import store, scene
    ws = _words(q)
    if not ws or len(" ".join(ws)) < 3:
        return []
    live = []
    try:
        lv = dict(scene._LIVE)
    except RuntimeError:
        lv = {}
    if vkind in ("any", "live"):
        for sid, x in lv.items():               # live now: one stream per channel, the channel's title is its title
            st = x.get("streams") or {}
            if len(st) != 1 or (region == "in" and not x.get("india", True)):
                continue
            t = _low(x.get("title"))
            if t and all(w in t for w in ws):
                vid, now = next(iter(st.items()))
                if now and now >= 20:
                    live.append((now or 0, vid, sid, x))
    live.sort(key=lambda r: -r[0])
    live = live[:4 if vkind == "any" else 12]
    lids = {r[1] for r in live}
    filt = vkind != "any" or since or order == "date"
    hits = [v for _, v in find(q, region, (limit * 12 if filt else limit + 4))] 
    hits = [v for v in hits if v not in lids]
    rows = {}
    if hits:
        try:
            with store.reading():
                for r in scene._db().execute(
                        f"""SELECT v.vid, v.title, v.sid, v.views, v.ts, v.live, v.short, ch.name, ch.logo, ch.platform, s.peak
                            FROM yt_videos v LEFT JOIN sc_channels ch ON ch.sid=v.sid LEFT JOIN sc_vstreams s ON s.vid=v.vid
                            WHERE v.vid IN ({','.join('?' * len(hits))})""", hits):
                    rows[r[0]] = r
        except Exception as e:
            print(f"Video search: {str(e)[:120]}")
    out = []
    for now, vid, sid, x in live:
        out.append({"vid": vid, "title": x.get("title") or "", "sid": sid, "channel": x.get("name") or "", "platform": x.get("platform"),
                    "logo": scene._logo({"sid": sid, "logo": x.get("logo") or ""}), "now": now, "views": None, "peak": None,
                    "ts": None, "thumb": _thumb(vid), "live": True, "short": False})
    got = []
    for vid in hits:
        r = rows.get(vid)
        if not r:
            continue
        is_live, is_short = bool(r[5]), bool(r[6])
        if (vkind == "video" and (is_live or is_short)) or (vkind == "short" and not is_short) or (vkind == "live" and not is_live):
            continue
        if since and (r[4] or 0) < since:
            continue
        cur = lv.get(r[2]) or {}
        o = {"vid": vid, "title": r[1] or "", "sid": r[2], "channel": r[7] or "", "platform": r[9] or (r[2] or ":").split(":")[0],
             "logo": scene._logo({"sid": r[2], "logo": r[8] or ""}), "now": (cur.get("streams") or {}).get(vid) or 0,
             "views": r[3], "peak": r[10], "ts": r[4], "live": is_live, "short": is_short, "thumb": _thumb(vid)}
        sc = _score(r[3], r[10])
        o["_k"] = (r[4] or 0) if order == "date" else sc if order == "popularity" else 6 * _tmatch(q, r[1]) + math.log10(sc + 1)
        got.append(o)
    got.sort(key=lambda o: -o["_k"])
    for o in got:
        o.pop("_k", None)
    return (out + got)[:limit]


def _thumb(vid: str) -> str:
    return f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg" if re.fullmatch(r"[\w-]{11}", vid or "") else ""


def health() -> dict:
    return {"videos": _V["n"], "of": _V["total"], "mb": round(_V["bytes"] / 1e6), "from_score": _V["floor"],
            "added_since_build": _V["added_new"], "stopped": _V["stopped"], "phase": _V["phase"] or None,
            "built_min_ago": round((time.time() - _V["ts"]) / 60, 1) if _V["ts"] else None, "build_s": _V["build_s"],
            "busy": _V["busy"], "read": _V["read"], "failed": _V["failed"], "last_error": _V.get("last_error", "")}
