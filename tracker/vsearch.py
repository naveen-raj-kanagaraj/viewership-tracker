"""Videos in the search bar (owner, 19 Dec: "in search bar, i want the results to show the videos as well, if i search
a particular video title, it should display" and then "i want all the videos ... keep adding video every 10 minutes ...
based on number of views").

An in-memory index of every video title in yt_videos (YouTube videos and live streams, Twitch / Kick VODs), in tiers
by how watched it is (score = views + 20 x live peak; tier = a tenth of a power of ten), biggest tier first, so a
search's first hits are the biggest videos. Each tier is a few segments of up to SEG rows: lower-case titles in one
UTF-8 bytes object (emoji dropped), ids in another, plus arrays of offsets and scores and a bytearray
of India flags: about 100 to 150 bytes a video.

Built in the background in short reads by rowid (like the channel index, scene._search_build), twice:
  1. count: how many videos, and how many bytes they would take, in each tier;
  2. keep: every tier from the top while the total fits VIDX_MB (and the server keeps MEM_FLOOR MB free); if the
     database ever outgrows that, the smallest videos wait and /api/health "video_index" says from what score.
Rebuilt once a day in a separate process (views change). Every NEW_EVERY seconds the videos added since are read (all of them,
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
REBUILD = 20 * 3600
QUIET = (17, 23)                                       # UTC hours a rebuild may start in: outside Indian tournament hours
SEPARATE = False                                       # track.py: the rebuild runs in its own process (see build_separate)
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
    return len(title.encode("utf-8", "replace")) + 1 + len(vid) + 1 + 13


def _mem_free() -> int:
    try:
        with open("/proc/meminfo") as f:
            return next((int(x.split()[1]) // 1024 for x in f if x.startswith("MemAvailable:")), 99999)
    except Exception:
        return 99999


def _read(after: int, limit: int = CHUNK, india: bool = True):
    """New videos after a rowid, with their live peak and India flag (add_new: a few thousand rows, the joins are fine)."""
    from tracker import store, scene
    ch = "COALESCE(ch.india,0)" if india else "0"
    join = "LEFT JOIN sc_vstreams s ON s.vid=v.vid" + (" LEFT JOIN sc_channels ch ON ch.sid=v.sid" if india else "")
    with store.reading():
        return scene._db().execute(f"SELECT v.rowid, v.vid, v.title, COALESCE(v.views,0), COALESCE(s.peak,0), {ch} "
                                   f"FROM yt_videos v {join} WHERE v.rowid>? ORDER BY v.rowid LIMIT ?", (after, limit)).fetchall()


def _chunks(sql: str, after: int = 0, limit: int = CHUNK):
    """(rowid, ...) rows of a table in short reads by rowid; a read stopped by the log checkpointer is read again
    (many times over: 20 Dec the first build gave up after 5 stopped reads in a row). Yields lists of rows."""
    from tracker import store, scene
    last, tries = after, 0
    while True:
        try:
            with store.reading():
                rows = scene._db().execute(sql, (last, limit)).fetchall()
            tries = 0
        except Exception as e:
            tries += 1
            _V["last_error"] = f"after rowid {last}: {str(e)[:100]}"
            if tries > 60:
                raise RuntimeError(_V["last_error"])
            time.sleep(min(30, 2 * tries))
            continue
        if not rows:
            return
        yield rows
        last = rows[-1][0]
        time.sleep(0.02)                          # leave room for the scan and the pages


def _segment(items: list) -> dict:
    """items: (score, vid, low title, india) -> one searchable block, biggest first."""
    items.sort(reverse=True)
    starts, vst, parts, ids, pos, vp = array.array("I"), array.array("I"), [], [], 0, 0
    for sc, vid, low, _ in items:
        low = low.encode("utf-8", "replace")
        starts.append(pos)
        parts.append(low)
        pos += len(low) + 1
        vst.append(vp)
        ids.append(vid)
        vp += len(vid) + 1
    return {"text": b"\n".join(parts) + b"\n", "starts": starts, "vids": "\n".join(ids) + "\n", "vst": vst,
            "score": array.array("I", (it[0] for it in items)), "india": bytearray(it[3] for it in items), "n": len(items)}


def _to_bytes(s: dict) -> dict:
    """A segment saved before 31 Dec: its titles as UTF-8 (one Hindi title made Python keep all 50,000 at 2 bytes a
    letter: the index took 4 GB, not the 2 GB counted)."""
    if isinstance(s["text"], bytes):
        return s
    parts, starts, pos = [t.encode("utf-8", "replace") for t in s["text"][:-1].split("\n")], array.array("I"), 0
    for t in parts:
        starts.append(pos)
        pos += len(t) + 1
    if len(starts) != s["n"]:
        raise ValueError(f"segment has {len(starts)} titles for {s['n']} videos")
    return {**s, "text": b"\n".join(parts) + b"\n", "starts": starts}


def _disk_path() -> str:
    from tracker import store
    return os.path.join(os.path.dirname(os.path.abspath(store.DB_PATH)), "video_index.pkl.gz")


def _save():
    """The built index to disk, so a restart (every update) loads it in seconds instead of rebuilding for hours
    (24 Dec: four updates in a day and the index never finished: video search empty)."""
    import gzip, pickle
    try:
        with _LOCK:
            tiers = {t: list(v) for t, v in _V["tiers"].items()}
            for t, items in _V["pend"].items():         # the newest videos too: maxrow says they are in the file
                if items:
                    tiers.setdefault(t, []).append(_segment(list(items)))
            snap = {"tiers": tiers, "n": _V["n"], "bytes": _V["bytes"], "ts": _V["ts"],
                    "maxrow": _V["maxrow"], "total": _V["total"], "floor": _V["floor"], "stopped": _V["stopped"], "v": 2}
        tmp = _disk_path() + ".tmp"
        with gzip.open(tmp, "wb", compresslevel=1) as f:
            pickle.dump(snap, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, _disk_path())
        _V["saved"] = int(time.time())
    except Exception as e:
        print(f"Video index save: {str(e)[:150]}")
        try:
            os.remove(_disk_path() + ".tmp")
        except OSError:
            pass


def _load() -> bool:
    """The index saved by the last run (at most 2 days old); the videos added since come in through add_new."""
    import gzip, pickle
    p = _disk_path()
    try:
        if not os.path.exists(p) or time.time() - os.path.getmtime(p) > 2 * 86400:
            return False
        t0 = time.time()
        _V["phase"] = "loading"
        with gzip.open(p, "rb") as f:
            snap = pickle.load(f)
        if snap.get("v") != 2:
            return False
        tiers = snap["tiers"]
        for segs in tiers.values():
            for i, s in enumerate(segs):
                segs[i] = _to_bytes(s)
        with _LOCK:
            _V.update(tiers=tiers, pend={}, n=snap["n"], bytes=snap["bytes"], ts=snap["ts"], maxrow=snap["maxrow"],
                      total=snap["total"], floor=snap["floor"], stopped=snap["stopped"], added_new=0)
        _V["loaded_s"] = round(time.time() - t0, 1)
        _V["saved"] = int(os.path.getmtime(p))
        print(f"Video index: {snap['n']:,} videos loaded from disk in {time.time() - t0:.0f}s")
        return True
    except Exception as e:
        print(f"Video index load: {str(e)[:150]}")
        return False
    finally:
        _V["phase"] = ""


def _child():
    """Entry point of the separate process: reads only, then the finished index goes to the file on disk."""
    from tracker import scene, store
    try:
        os.nice(10)
    except OSError:
        pass
    scene._SCHEMA_OK[store.DB_PATH] = True             # the tracker made the tables; the child never writes the database
    build(wait_mem=6 * 3600)
    if _V["failed"] or _V["stopped"] or not _V.get("saved"):
        raise SystemExit(f"video index not built: {_V['stopped'] or _V.get('last_error') or 'not saved'}")


def build_separate() -> bool:
    """The rebuild in its own process (31 Dec: inside the tracker it held a second copy of the index and millions of
    small objects for almost four hours, and most of that memory never went back to the server). The index in use keeps
    answering and keeps taking new videos meanwhile; the finished file replaces it."""
    import subprocess, sys, tempfile
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    t0 = time.time()
    _V["phase"] = "building (separate process)"
    try:
        with tempfile.TemporaryFile("w+") as err:
            p = subprocess.Popen([sys.executable, "-c", "from tracker import vsearch; vsearch._child()"], cwd=root,
                                 stdout=subprocess.DEVNULL, stderr=err)
            while True:
                try:
                    p.wait(timeout=NEW_EVERY)
                    break
                except subprocess.TimeoutExpired:
                    if time.time() - t0 > 12 * 3600:
                        p.kill()
                    else:
                        add_new()
            if p.returncode != 0:
                err.seek(0)
                raise RuntimeError(((err.read() or "").strip().splitlines() or [f"exit {p.returncode}"])[-1])
        if _mem_free() < _V["bytes"] / 1e6 + MEM_FLOOR:   # no room for two copies: the old one goes first
            with _LOCK:
                _V.update(tiers={}, pend={}, bytes=0)
        if not _load():
            raise RuntimeError("the new file could not be read")
        _V["build_s"] = round(time.time() - t0)
        add_new()
        return True
    except Exception as e:
        _V["failed"] += 1
        _V["last_error"] = str(e)[:200]
        print(f"Video index build: {str(e)[:200]}", flush=True)
        return False
    finally:
        _V["phase"] = ""


def _due() -> bool:
    if not _V["ts"]:
        return True
    return time.time() - _V["ts"] > REBUILD and QUIET[0] <= time.gmtime().tm_hour < QUIET[1]


def build(wait_mem: int = 0):
    """One pass over yt_videos in rowid order, no joins (24 Dec: the old build joined every row to sc_vstreams and
    sc_channels, random reads on the VM's disk: ~5K rows a minute, days for 11M). Live peaks and Indian channels are
    read into memory first, each in its own short reads."""
    if _V["busy"]:
        return
    _V["busy"] = True
    t0 = time.time()
    try:
        _V["phase"] = "peaks"
        peaks = {}
        for rows in _chunks("SELECT rowid, vid, peak FROM sc_vstreams WHERE rowid>? AND peak>0 ORDER BY rowid LIMIT ?"):
            for _, vid, pk in rows:
                peaks[vid] = pk
        _V["phase"] = "channels"
        india = set()
        for rows in _chunks("SELECT rowid, sid FROM sc_channels WHERE rowid>? AND india=1 ORDER BY rowid LIMIT ?"):
            india.update(r[1] for r in rows)
        _V["phase"] = "reading"
        # what fits: VIDX_MB and the memory the server has now (the old index stays until the new one is ready); past
        # it the least watched tier goes, so the biggest videos are always all in and health says from what score
        budget = min(VIDX_MB, max(0, _mem_free() - MEM_FLOOR)) * 1_000_000
        pend, tiers, cnt, byt = {}, {}, [0] * NB, [0] * NB
        floor, total, seen, stop, last = 0, 0, 0, "", 0
        for rows in _chunks("SELECT rowid, vid, sid, title, COALESCE(views,0) FROM yt_videos WHERE rowid>? ORDER BY rowid LIMIT ?"):
            for rid, vid, sid, title, views in rows:
                if not title:
                    continue
                total += 1
                sc = _score(views, peaks.get(vid, 0))
                t = _tier(sc)
                if t < floor:
                    continue
                p = pend.setdefault(t, [])
                p.append((sc, vid, _low(title), 1 if sid in india else 0))
                cnt[t] += 1
                byt[t] += _est(title, vid)
                if len(p) >= SEG:
                    tiers.setdefault(t, []).append(_segment(p))
                    pend[t] = []
            while sum(byt) > budget and floor < NB:     # over the budget: drop the smallest tier
                tiers.pop(floor, None)
                pend.pop(floor, None)
                cnt[floor] = byt[floor] = 0
                floor += 1
            seen += len(rows)
            last = rows[-1][0]
            _V.update(read=sum(cnt), scanned=seen, rowid=last)
            t1 = time.time()
            while wait_mem and _mem_free() < MEM_FLOOR and time.time() - t1 < wait_mem:
                time.sleep(30)                          # the rankings job is running: carry on when it is done
            if _mem_free() < MEM_FLOOR:
                stop = f"stopped at {sum(cnt):,} videos: the server had less than {MEM_FLOOR} MB free"
                break
        kept = sum(cnt)
        min_score = 0 if floor == 0 else int(10 ** (floor / 10)) - 1
        del peaks, india
        for t, p in pend.items():
            if p:
                tiers.setdefault(t, []).append(_segment(p))
        size = sum(len(s["text"]) + len(s["vids"]) + 13 * s["n"] for segs in tiers.values() for s in segs)
        with _LOCK:
            _V.update(tiers=tiers, pend={}, n=kept, bytes=size, ts=time.time(), maxrow=last, total=total,
                      floor=min_score, stopped=stop, build_s=round(time.time() - t0), added_new=0)
        print(f"Video index: {kept:,} of {total:,} videos ({seen:,} rows), {size / 1e6:.0f} MB, in {time.time() - t0:.0f}s"
              + (f", from score {min_score:,}" if min_score else "") + (f"; {stop}" if stop else ""))
        if stop and wait_mem:                           # part of an index never replaces the whole one on disk
            return
        _V["phase"] = "saving"
        _save()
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
    if _load():                                        # the last run's index: searchable within seconds of a restart
        add_new()
    tried = 0
    while True:
        if _due() and time.time() - tried > 3600:        # a build that failed is tried again an hour later
            if SEPARATE:
                build_separate()
            else:
                build()
            tried = time.time()
        time.sleep(NEW_EVERY)
        if add_new() and time.time() - (_V.get("saved") or 0) > 3 * 3600:
            _save()                                     # the new videos too, every few hours


def _words(q: str) -> list:
    return [w for w in _low(q).split() if w]


def _seg_find(s: dict, key: str, ws: list, ind: bool, out: list, want: int):
    text, starts, n = s["text"], s["starts"], s["n"]
    key, ws = key.encode("utf-8", "replace"), [w.encode("utf-8", "replace") for w in ws]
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
            "busy": _V["busy"], "read": _V["read"], "scanned": _V.get("scanned", 0), "rowid": _V.get("rowid", 0),
            "saved_min_ago": round((time.time() - _V["saved"]) / 60, 1) if _V.get("saved") else None,
            "loaded_s": _V.get("loaded_s"), "failed": _V["failed"], "last_error": _V.get("last_error", "")}
