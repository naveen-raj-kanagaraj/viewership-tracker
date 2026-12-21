"""Google Play Arena Free Fire (gpaff): the watch parties of Finals Day 3 (19 Dec) the tracker rejected, written back once.

Owner, 21 Dec: "How is ff peak only 22k while nonstop gaming himself got 35k around peak while sid and some more watch
parties got around 10k". The watch-party check was PUBG-only (fixed: events.GAME_WORDS), so every Free Fire watch party
was left out and the page showed NODWIN's own streams only (23,027).

Each stream below names Google Play Arena / the Free Fire India Finals in its title (checked by hand against every
Indian channel live on 19 Dec). Its viewers come from the site's own scan (sc_samples, kept 3 days: this has to run
before 22 Dec ~21:00 IST) inside the stream's window, else from the stream's saved line (yt_vcurve). They go into
ev_samples / ev_streams as watch parties, and every 2-second total (ev_ticks) of the window gains their viewers at that
moment (straight line between two readings, nothing across a gap over 15 minutes). Old totals are kept in
ev_add_backup first. kv DONE makes it run once; /api/health "fixes.gpaff_add" shows the result."""
import bisect
import json
import time

from tracker import events, store

KEY = "gpaff"
DONE = "fix_gpaff_add_v1"
GAP = 900
# Finals Day 3 broadcast (NODWIN Hindi + English feeds): 19 Dec 17:09 - 20:52 IST
FIN = (1797678597, 1797690774)
# vid, sid, channel, title, window. ROCKY & RDX showed GYC Asia first: only the Finals window counts. Kick: the
# channel's stream, Finals window (Sid's first hour that day was the MOBA semi finals).
STREAMS = [
    ("DOGJEnk0wC4", "yt:UCzlb7-RxHTU8WriwZUE2qWw", "Nonstop Gaming",
     "[WATCH PARTY] FREE FIRE INDIA FINALS  DAY 3 | GOOGLE PLAY ARENA | LIVE   || NONSTOP GAMING", (1797679340, 1797690774)),
    ("kick:s8ul_sid", "kick:s8ul_sid", "s8ul_sid", "WatchParty WITH SID #Ad #GooglePlayArena #WatchParty", (1797677000, 1797692000)),
    ("4n_VPIcd8Hc", "yt:UCtP4gkz_pmuYFssiyAbsXYA", "Gaming Aura",
     "GRAND FINALS - GOOGLE PLAY ARENA | RES vs S8UL vs CTZ vs TAG vs NG", (1797677217, 1797690362)),
    ("Iu6iCzdjIpI", "yt:UCXuEDdY_5dB_ar0pp7dZIxA", "ROCKY & RDX",
     "[LIVE] Grand Finals GYC Asia Invitational & Google Play Arena #freefireindia", FIN),
    ("F3mEMIe21WU", "yt:UC4qQUAAn_TI1-6adsQRp7BA", "Sharkshe S",
     "WatchParty with SHARKSHE| Free Fire India Finals - Day 3", (1797677000, 1797692000)),
    ("BPZfq7SxutQ", "yt:UCj8QpOUwibkeV4Zbr3wBtng", "Rupesh_-",
     "TAG_Rupesh_- | WATCHPARTY Google Play Arena Free Fire", (1797677634, 1797690614)),
    ("kick:ritikjain360", "kick:ritikjain360", "ritikjain360",
     "LIVE GOOGLE PLAY ARENA WATCH PARTY FINALS KON BANEGA CHAMPION - RITIK JAIN 360", (1797677000, 1797692000)),
]


def _readings(c, vid, sid, a, b) -> list:
    pts = c.execute("SELECT ts, MAX(viewers) FROM sc_samples WHERE sid=? AND ts>=? AND ts<=? AND viewers>0 GROUP BY ts "
                    "ORDER BY ts", (sid, a, b)).fetchall()
    if len(pts) < 3 and not vid.startswith("kick:"):
        try:
            row = c.execute("SELECT pts FROM yt_vcurve WHERE vid=?", (vid,)).fetchone()
            cv = json.loads(row[0]) if row and row[0] else []
            pts = [(int(t), int(v)) for t, v in cv if a <= t <= b and v] or pts
        except Exception:
            pass
    return [(int(t), int(v)) for t, v in pts]


def _at(pts, ts) -> int:
    if not pts or ts < pts[0][0] or ts > pts[-1][0]:
        return 0
    i = bisect.bisect_left(pts, (ts, -1))
    if pts[i][0] == ts:
        return pts[i][1]
    (t0, v0), (t1, v1) = pts[i - 1], pts[i]
    return 0 if t1 - t0 > GAP else int(round(v0 + (v1 - v0) * (ts - t0) / (t1 - t0)))


def plan(c) -> dict:
    got = {}
    for vid, sid, name, title, (a, b) in STREAMS:
        have = c.execute("SELECT kind FROM ev_streams WHERE event=? AND vid=?", (KEY, vid)).fetchone()
        if have:                                     # already counted (by hand or the fixed check): leave it
            continue
        pts = _readings(c, vid, sid, a, b)
        if pts:
            got[vid] = {"sid": sid, "name": name, "title": title, "pts": pts}
    return got


def apply() -> dict:
    if store.kv_get(DONE) or not events.get(KEY):
        return store.kv_get(DONE) or {}
    with store._lock:
        c = events._db()
        c.execute("CREATE TABLE IF NOT EXISTS ev_add_backup (event TEXT, ts INTEGER, total INTEGER, live INTEGER, "
                  "official INTEGER, watch INTEGER, community INTEGER, PRIMARY KEY (event, ts))")
        got = plan(c)
        if not got:
            res = {"added": 0, "ts": int(time.time()), "note": "no readings found"}
            store.kv_set(DONE, res)
            return res
        a = min(x["pts"][0][0] for x in got.values())
        b = max(x["pts"][-1][0] for x in got.values())
        before = c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (KEY,)).fetchone()[0] or 0
        ticks = c.execute("SELECT ts, total, live, official, watch, community FROM ev_ticks WHERE event=? AND ts>=? AND ts<=? "
                          "ORDER BY ts", (KEY, a, b)).fetchall()
        c.executemany("INSERT OR IGNORE INTO ev_add_backup VALUES (?,?,?,?,?,?,?)", [(KEY, *t) for t in ticks])
        upd = []
        for ts, total, live, off, watch, com in ticks:
            vals = [_at(x["pts"], ts) for x in got.values()]
            add = sum(vals)
            if add:
                upd.append((total + add, live + sum(1 for v in vals if v), (watch or 0) + add, KEY, ts))
        c.executemany("UPDATE ev_ticks SET total=?, live=?, watch=? WHERE event=? AND ts=?", upd)
        have = [t[0] for t in ticks]                 # readings where the tracker wrote no total near (off air): own total
        new = []
        for x in got.values():
            for ts, _ in x["pts"]:
                i = bisect.bisect_left(have, ts)
                near = (i < len(have) and have[i] - ts < 60) or (i > 0 and ts - have[i - 1] < 60)
                if not near:
                    vals = [_at(y["pts"], ts) for y in got.values()]
                    new.append((KEY, ts, sum(vals), sum(1 for v in vals if v), 0, sum(vals), 0))
        c.executemany("INSERT OR IGNORE INTO ev_ticks VALUES (?,?,?,?,?,?,?)", new)
        for vid, x in got.items():
            c.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", [(KEY, ts, vid, v) for ts, v in x["pts"]])
            pk = max(x["pts"], key=lambda p: p[1])
            cid = x["sid"][3:] if x["sid"].startswith("yt:") else x["sid"]
            c.execute("INSERT OR IGNORE INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (KEY, vid, x["name"], cid, x["title"], "watch party", x["pts"][0][0], x["pts"][-1][0], pk[1], pk[0]))
        c.execute("DELETE FROM kv WHERE key=?", (f"event_peak_break:{KEY}",))
        c.commit()
        after = c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (KEY,)).fetchone()[0] or 0
    try:
        from tracker import scanfix
        scanfix._forget(KEY)
    except Exception:
        pass
    res = {"added": len(got), "streams": {v: {"name": x["name"], "readings": len(x["pts"]), "peak": max(p[1] for p in x["pts"])}
                                          for v, x in got.items()},
           "ticks_changed": len(upd), "ticks_added": len(new), "peak_before": before, "peak_after": after, "ts": int(time.time())}
    store.kv_set(DONE, res)
    print(f"GPA Free Fire watch parties added: {len(got)} streams, peak {before} -> {after}", flush=True)
    return res


_BUSY = [False]


def run_once():
    """From the minutely loop, on its own thread, once."""
    if _BUSY[0] or store.kv_get(DONE) or not events.get(KEY):
        return
    _BUSY[0] = True

    def go():
        try:
            apply()
        except Exception as e:
            print(f"GPA Free Fire add failed: {str(e)[:200]}", flush=True)
        finally:
            _BUSY[0] = False
    import threading
    threading.Thread(target=go, daemon=True, name="gpaff-add").start()
