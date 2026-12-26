"""One-time corrections to finished trackers, each run once (kv key), old totals kept in ev_add_backup / ev_rm_backup.

24 Dec (owner: "i want nothing to be missed"), from the GPA audit of every Indian channel live on GPA days:
  - gpaff: the 19 Dec watch parties written back on 21 Dec (tracker/gpaffadd.py) were stored as the scan's own readings
    (every 2-4 minutes). The page counts each reading for at most 30 s, so its per-channel hours read ~10x low (Nonstop
    Gaming 5,762 h instead of ~62K). resample: each such stream re-written as a reading every 30 s, straight lines
    between the real readings (nothing across gaps over 15 min). Totals (ev_ticks) were right and are not touched.
  - gpa: ROBIN SA (16 Dec, 9,749 peak, "WATCHPARTY - GPA GRAND FINAL DAY 2") and Mayavi unFLTERd (15 Dec) were missed
    (title said "GPA", not "Google Play Arena"; the pattern now takes it). add: their saved viewer lines (yt_vcurve;
    the scan's raw readings are gone after 3 days) as watch parties, every 2-second total in their window raised.
  - gpa: four MOBA Legends (MLMS) watch parties the BGMI tracker took before the 21 Dec fix (UnGraduate Gamer, SouL
    Zeref, Crowley Live, S8uL Might). remove: their readings subtracted from the totals in their window, the streams off
    the tracker (kept in ev_rm_backup). They are in the GPA report under MOBA Legends.
/api/health fixes.evfix shows what ran."""
import bisect
import json
import time

from tracker import events, store

GAP = 900
STEP = events.SAMPLE_EVERY
JOBS = [
    {"done": "fix_gpaff_resample_v1", "key": "gpaff", "op": "resample",
     "vids": [s[0] for s in __import__("tracker.gpaffadd", fromlist=["x"]).STREAMS]},
    {"done": "fix_gpa_add_v1", "key": "gpa", "op": "add", "streams": [
        ("DMO841So5OE", "yt:UCDjKNAnpHrYQ5k8hPVhiq-g", "ROBIN SA", "WATCHPARTY - GPA GRAND FINAL DAY 2 WITH ROBINSAA"),
        ("RpPDv-nMO6Q", "yt:UCZtT-QlvRINJCeCUHMHUxHQ", "Mayavi unFLTERd",
         "MAYAVI IS LIVE | SOUL IN PMGC | VOTE FOR SCOUT BIG BOSS 20 | GOOGLE PLAY ARENA GRAND FINALS")]},
    {"done": "fix_gpa_moba_off_v1", "key": "gpa", "op": "remove", "vids": ["1OcFN3I_Hgk", "xKQVf5sO6Ls", "bGl-pT-pEyc", "NGvsre6oJZQ"]},
]


def _at(pts, ts):
    if not pts or ts < pts[0][0] or ts > pts[-1][0]:
        return 0
    i = bisect.bisect_left(pts, (ts, -1))
    if pts[i][0] == ts:
        return pts[i][1]
    (t0, v0), (t1, v1) = pts[i - 1], pts[i]
    return 0 if t1 - t0 > GAP else int(round(v0 + (v1 - v0) * (ts - t0) / (t1 - t0)))


def _grid(pts):
    """A reading every STEP seconds, straight lines between real readings, none across gaps over GAP."""
    out = []
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t1 - t0 > GAP:
            out.append((t0, v0))
            continue
        t = t0
        while t < t1:
            out.append((t, int(round(v0 + (v1 - v0) * (t - t0) / (t1 - t0)))))
            t += STEP
    if pts:
        out.append(pts[-1])
    return out


def _backup_tables(c):
    c.execute("CREATE TABLE IF NOT EXISTS ev_add_backup (event TEXT, ts INTEGER, total INTEGER, live INTEGER, "
              "official INTEGER, watch INTEGER, community INTEGER, PRIMARY KEY (event, ts))")
    c.execute("CREATE TABLE IF NOT EXISTS ev_rm_backup (job TEXT, kind TEXT, data TEXT)")


def resample(c, key, vids) -> dict:
    out = {}
    for vid in vids:
        pts = [(int(t), int(v)) for t, v in c.execute("SELECT ts, MAX(viewers) FROM ev_samples WHERE event=? AND vid=? GROUP BY ts ORDER BY ts", (key, vid))]
        if len(pts) < 2:
            continue
        g = _grid(pts)
        c.execute("DELETE FROM ev_samples WHERE event=? AND vid=?", (key, vid))
        c.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", [(key, t, vid, v) for t, v in g])
        out[vid] = {"readings": len(pts), "written": len(g)}
    return out


def _vcurve(c, vid):
    try:
        r = c.execute("SELECT pts FROM yt_vcurve WHERE vid=?", (vid,)).fetchone()
        return sorted((int(t), int(v)) for t, v in json.loads(r[0])) if r and r[0] else []
    except Exception:
        return []


def _raise_ticks(c, key, lines: dict, sign: int):
    """Every 2-second total in the lines' window gains (sign 1) or loses (-1) their viewers at that moment."""
    a = min(p[0][0] for p in lines.values())
    b = max(p[-1][0] for p in lines.values())
    ticks = c.execute("SELECT ts, total, live, official, watch, community FROM ev_ticks WHERE event=? AND ts>=? AND ts<=? ORDER BY ts",
                      (key, a, b)).fetchall()
    c.executemany("INSERT OR IGNORE INTO ev_add_backup VALUES (?,?,?,?,?,?,?)", [(key, *t) for t in ticks])
    upd = []
    for ts, total, live, off, watch, com in ticks:
        vals = [_at(p, ts) for p in lines.values()]
        d = sum(vals)
        if d:
            upd.append((max(0, total + sign * d), max(0, live + sign * sum(1 for v in vals if v)), max(0, (watch or 0) + sign * d), key, ts))
    c.executemany("UPDATE ev_ticks SET total=?, live=?, watch=? WHERE event=? AND ts=?", upd)
    new = 0
    if sign > 0:                                   # live where the tracker wrote no total near: their own total
        have = [t[0] for t in ticks]
        rows = []
        for p in lines.values():
            for ts, _ in p:
                i = bisect.bisect_left(have, ts)
                if not ((i < len(have) and have[i] - ts < 60) or (i > 0 and ts - have[i - 1] < 60)):
                    vals = [_at(q, ts) for q in lines.values()]
                    rows.append((key, ts, sum(vals), sum(1 for v in vals if v), 0, sum(vals), 0))
        c.executemany("INSERT OR IGNORE INTO ev_ticks VALUES (?,?,?,?,?,?,?)", rows)
        new = len(rows)
    return len(upd), new


def add(c, key, streams) -> dict:
    lines, out = {}, {}
    for vid, sid, name, title in streams:
        if c.execute("SELECT 1 FROM ev_streams WHERE event=? AND vid=?", (key, vid)).fetchone():
            continue
        pts = _vcurve(c, vid)
        if len(pts) >= 3:
            lines[vid] = (pts, sid, name, title)
    if not lines:
        return {"added": 0}
    ch, new = _raise_ticks(c, key, {v: x[0] for v, x in lines.items()}, 1)
    for vid, (pts, sid, name, title) in lines.items():
        g = _grid(pts)
        c.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", [(key, t, vid, v) for t, v in g])
        pk = max(pts, key=lambda p: p[1])
        c.execute("INSERT OR IGNORE INTO ev_streams VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (key, vid, name, sid[3:] if sid.startswith("yt:") else sid, title, "watch party", pts[0][0], pts[-1][0], pk[1], pk[0]))
        out[vid] = {"name": name, "readings": len(pts), "peak": pk[1]}
    return {"added": len(lines), "streams": out, "ticks_changed": ch, "ticks_added": new}


def remove(c, key, vids, job) -> dict:
    lines, out = {}, {}
    for vid in vids:
        pts = [(int(t), int(v)) for t, v in c.execute("SELECT ts, MAX(viewers) FROM ev_samples WHERE event=? AND vid=? GROUP BY ts ORDER BY ts", (key, vid))]
        row = c.execute("SELECT * FROM ev_streams WHERE event=? AND vid=?", (key, vid)).fetchone()
        if not row:
            continue
        c.execute("INSERT INTO ev_rm_backup VALUES (?,?,?)", (job, "stream", json.dumps(list(row))))
        c.execute("INSERT INTO ev_rm_backup VALUES (?,?,?)", (job, "samples", json.dumps([key, vid, pts])))
        if len(pts) >= 2:
            lines[vid] = pts
        out[vid] = {"channel": row[2], "readings": len(pts), "peak": max((p[1] for p in pts), default=0)}
    ch = _raise_ticks(c, key, lines, -1)[0] if lines else 0
    for vid in out:
        c.execute("DELETE FROM ev_samples WHERE event=? AND vid=?", (key, vid))
        c.execute("DELETE FROM ev_streams WHERE event=? AND vid=?", (key, vid))
    return {"removed": len(out), "streams": out, "ticks_changed": ch}


def run_job(j) -> dict:
    if store.kv_get(j["done"]):
        return store.kv_get(j["done"])
    with store._lock:
        c = events._db()
        _backup_tables(c)
        before = c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (j["key"],)).fetchone()[0] or 0
        try:
            if j["op"] == "resample":
                res = {"resampled": resample(c, j["key"], j["vids"])}
            elif j["op"] == "add":
                res = add(c, j["key"], j["streams"])
            else:
                res = remove(c, j["key"], j["vids"], j["done"])
            c.execute("DELETE FROM kv WHERE key=?", (f"event_peak_break:{j['key']}",))
            c.commit()
        except Exception:
            c.rollback()                               # half a job is never saved (the next try would count it twice)
            raise
        res.update(key=j["key"], op=j["op"], peak_before=before,
                   peak_after=c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (j["key"],)).fetchone()[0] or 0, ts=int(time.time()))
    try:
        from tracker import scanfix
        scanfix._forget(j["key"])
    except Exception:
        pass
    store.kv_set(j["done"], res)
    print(f"Tracker fix {j['done']}: {json.dumps(res)[:300]}", flush=True)
    return res


_BUSY = [False]


def run_once():
    """From the minutely loop, on its own thread: every job not done yet (a job whose tracker isn't here is skipped)."""
    if _BUSY[0]:
        return
    todo = [j for j in JOBS if not store.kv_get(j["done"]) and events.get(j["key"]) is not None]
    if not todo:
        return
    _BUSY[0] = True

    def go():
        try:
            for j in todo:
                try:
                    run_job(j)
                except Exception as e:
                    print(f"Tracker fix {j['done']} failed: {str(e)[:200]}", flush=True)
        finally:
            _BUSY[0] = False
    import threading
    threading.Thread(target=go, daemon=True, name="evfix").start()


def health() -> dict:
    return {j["done"]: store.kv_get(j["done"]) for j in JOBS}
