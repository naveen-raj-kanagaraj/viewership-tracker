"""Videos in the search bar (owner, 19 Dec: "in search bar, i want the results to show the videos as well, if i search
a particular video title, it should display").

An in-memory index of video titles (yt_videos: YouTube videos and live streams, Twitch / Kick VODs), most watched
first, so a search's first hits are the biggest videos. Built in the background in short reads by rowid (like the
channel index, scene._search_build), rebuilt every REBUILD seconds; videos added since are read every NEW_EVERY seconds
into a small side list. Live streams that aren't in yt_videos yet come from the scan's live list (one stream per
channel: its title is the stream's).

Memory: lower-case titles in one string (emoji dropped, so it stays 1 to 2 bytes a character), one list of ids, one
array of scores and one bytearray of India flags: about 150 bytes a video, VIDX_MAX videos at most.
A query looks for its longest word in the string and keeps rows that hold every word, in index order (most watched
first); the shown fields come from the database for the few hits.
"""
import array
import bisect
import heapq
import os
import re
import threading
import time

VIDX_MAX = int(os.getenv("VIDX_MAX", "600000"))
MIN_VIEWS, MIN_PEAK = 100, 10           # smaller than this: not worth a place in the index
CHUNK = 20000
REBUILD = 6 * 3600
NEW_EVERY = 300
NEW_MAX = 60000
_ASTRAL = re.compile(r"[\U00010000-\U0010FFFF]")
_V = {"ts": 0, "text": "", "starts": array.array("I"), "vids": [], "score": array.array("I"), "india": bytearray(),
      "new": [], "maxrow": 0, "busy": False, "build_s": 0, "failed": 0, "read": 0}
_LOCK = threading.Lock()


def _low(t: str) -> str:
    return _ASTRAL.sub("", (t or "").lower()).replace("\n", " ").strip()


def _score(views, peak) -> int:
    return min(int((views or 0) + (peak or 0) * 20), 4_000_000_000)


def _chunks(after: int, limit: int = CHUNK):
    from tracker import store, scene
    with store.reading():
        return scene._db().execute(
            """SELECT v.rowid, v.vid, v.title, COALESCE(v.views,0), COALESCE(s.peak,0), COALESCE(ch.india,0)
               FROM yt_videos v LEFT JOIN sc_vstreams s ON s.vid=v.vid LEFT JOIN sc_channels ch ON ch.sid=v.sid
               WHERE v.rowid>? ORDER BY v.rowid LIMIT ?""", (after, limit)).fetchall()


def build():
    """Read every video in short reads, keep the VIDX_MAX most watched, publish them sorted."""
    if _V["busy"]:
        return
    _V["busy"] = True
    t0, last, tries, heap, n = time.time(), 0, 0, [], 0
    try:
        while True:
            try:
                rows = _chunks(last)
            except Exception as e:
                tries += 1
                if tries > 5:
                    print(f"Video index: after rowid {last}: {str(e)[:120]}")
                    _V["failed"] += 1
                    return
                time.sleep(2)
                continue
            if not rows:
                break
            for rid, vid, title, views, peak, india in rows:
                if not title or (views < MIN_VIEWS and peak < MIN_PEAK):
                    continue
                it = (_score(views, peak), vid, _low(title), 1 if india else 0)
                if len(heap) < VIDX_MAX:
                    heapq.heappush(heap, it)
                elif it[0] > heap[0][0]:
                    heapq.heapreplace(heap, it)
            last = rows[-1][0]
            n += len(rows)
            _V["read"] = n
            time.sleep(0.05)                      # leave room for the scan and the pages
        heap.sort(reverse=True)
        starts, parts, pos = array.array("I"), [], 0
        for it in heap:
            starts.append(pos)
            parts.append(it[2])
            pos += len(it[2]) + 1
        text = "\n".join(parts) + "\n"
        vids = [it[1] for it in heap]
        score = array.array("I", (it[0] for it in heap))
        india = bytearray(it[3] for it in heap)
        del heap, parts
        with _LOCK:
            _V.update(text=text, starts=starts, vids=vids, score=score, india=india, ts=time.time(), maxrow=last,
                      new=[x for x in _V["new"] if x[4] > last], build_s=round(time.time() - t0))
        print(f"Video index: {len(vids):,} videos of {n:,} read in {time.time() - t0:.0f}s")
    except Exception as e:
        print(f"Video index build: {str(e)[:150]}")
        _V["failed"] += 1
    finally:
        _V["busy"] = False


def add_new():
    """Videos added since the last read, into the side list (searched in full on each query)."""
    if not _V["ts"] or _V["busy"]:
        return
    try:
        rows = _chunks(_V["maxrow"], 5000)
    except Exception as e:
        print(f"Video index (new): {str(e)[:120]}")
        return
    if not rows:
        return
    add = [(_score(views, peak), vid, _low(title), 1 if india else 0, rid)
           for rid, vid, title, views, peak, india in rows if title]   # just posted: few views yet, all kept
    with _LOCK:
        _V["new"] = (_V["new"] + add)[-NEW_MAX:]
        _V["maxrow"] = rows[-1][0]


def loop():
    time.sleep(int(os.getenv("VIDX_DELAY", "240")))     # after the start's own work
    while True:
        build()
        until = time.time() + REBUILD
        while time.time() < until:
            time.sleep(NEW_EVERY)
            add_new()


def _words(q: str) -> list:
    return [w for w in _low(q).split() if w]


def find(q: str, region: str = "global", limit: int = 8) -> list:
    """Video ids (with their index score) whose title holds every word of q, most watched first."""
    ws = _words(q)
    if not ws or len(" ".join(ws)) < 3:
        return []
    key = max(ws, key=len)
    ind = region == "in"
    with _LOCK:
        text, starts, vids, score, india, new = _V["text"], _V["starts"], _V["vids"], _V["score"], _V["india"], _V["new"]
    out, pos, n, looked = [], 0, len(starts), 0
    while len(out) < limit and looked < 20000:
        i = text.find(key, pos)
        if i < 0:
            break
        k = bisect.bisect_right(starts, i) - 1
        end = starts[k + 1] - 1 if k + 1 < n else len(text) - 1
        looked += 1
        row = text[starts[k]:end]
        if (not ind or india[k]) and all(w in row for w in ws):
            out.append((score[k], vids[k]))
        pos = end + 1
    got = {v for _, v in out}
    for sc, vid, low, inn, _ in new:
        if vid not in got and (not ind or inn) and all(w in low for w in ws):
            out.append((sc, vid))
            got.add(vid)
    out.sort(reverse=True)
    return out[:limit]


def search(q: str, region: str = "global", limit: int = 8) -> list:
    """The search bar's VIDEOS: live streams whose title matches first, then the index's hits, with what a row shows."""
    from tracker import store, scene
    ws = _words(q)
    if not ws or len(" ".join(ws)) < 3:
        return []
    live = []
    try:
        lv = dict(scene._LIVE)
    except RuntimeError:
        lv = {}
    for sid, x in lv.items():                   # live now: one stream per channel, the channel's title is its title
        st = x.get("streams") or {}
        if len(st) != 1 or (region == "in" and not x.get("india", True)):
            continue
        t = _low(x.get("title"))
        if t and all(w in t for w in ws):
            vid, now = next(iter(st.items()))
            live.append((now or 0, vid, sid, x))
    live.sort(key=lambda r: -r[0])
    live = live[:4]
    hits = [v for _, v in find(q, region, limit + 4) if v not in {r[1] for r in live}]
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
                    "ts": None, "thumb": _thumb(vid)})
    for vid in hits:
        r = rows.get(vid)
        if not r:
            continue
        cur = lv.get(r[2]) or {}
        out.append({"vid": vid, "title": r[1] or "", "sid": r[2], "channel": r[7] or "", "platform": r[9] or (r[2] or ":").split(":")[0],
                    "logo": scene._logo({"sid": r[2], "logo": r[8] or ""}), "now": (cur.get("streams") or {}).get(vid) or 0,
                    "views": r[3], "peak": r[10], "ts": r[4], "live": bool(r[5]), "short": bool(r[6]), "thumb": _thumb(vid)})
    return out[:limit]


def _thumb(vid: str) -> str:
    return f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg" if re.fullmatch(r"[\w-]{11}", vid or "") else ""


def health() -> dict:
    return {"videos": len(_V["vids"]), "new": len(_V["new"]), "built_min_ago": round((time.time() - _V["ts"]) / 60, 1) if _V["ts"] else None,
            "build_s": _V["build_s"], "busy": _V["busy"], "read": _V["read"], "failed": _V["failed"]}
