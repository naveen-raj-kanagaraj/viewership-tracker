"""The detailed viewer line of big live streams (owner, 2 Jan: "you have second wise data tho"). The 2-second counter's
readings were used for peaks and then dropped: Scout's 531,892 stream kept 10 points in 51 minutes. Now the highest
reading of every 10 seconds is kept, for Indian channels from 500 watching and everyone else from 5,000, in one row per
channel per flush: [[seconds after ts, viewers], ...]. Kept KEEP_DAYS; a YouTube stream's line is also saved for good
when it ends (yt_vcurve, vidpage.curve_once)."""
import json
import os
import threading
import time

from tracker import store

STEP = 10
IN_MIN = int(os.getenv("CURVE_IN_MIN", "500"))
MIN = int(os.getenv("CURVE_MIN", "5000"))
FLUSH = 300
KEEP_DAYS = int(os.getenv("CURVE_KEEP_DAYS", "30"))
MAX_POINTS = 1500
_BUF = {}                 # sid -> {slot start: highest viewers}
_L = threading.Lock()
_ready = {}


def _db():
    from tracker import scene
    if not _ready.get(store.DB_PATH):
        with store._lock:
            c = store.main()
            c.execute("CREATE TABLE IF NOT EXISTS live_curve (sid TEXT, ts INTEGER, pts TEXT, PRIMARY KEY (sid, ts))")
            c.execute("CREATE INDEX IF NOT EXISTS live_curve_ts ON live_curve(ts)")
            c.commit()
        _ready[store.DB_PATH] = True
    return scene._db()


def add(sid: str, v: int, india: bool, now: float = None):
    if not v or v < (IN_MIN if india else MIN):
        return
    b = int((now or time.time()) // STEP * STEP)
    with _L:
        d = _BUF.setdefault(sid, {})
        if v > d.get(b, 0):
            d[b] = v


def flush() -> int:
    global _BUF
    _db()
    with _L:
        buf, _BUF = _BUF, {}
    rows = []
    for sid, d in buf.items():
        t0 = min(d)
        rows.append((sid, t0, json.dumps([[t - t0, d[t]] for t in sorted(d)], separators=(",", ":"))))
    if rows:
        try:
            store.write_slices("INSERT OR REPLACE INTO live_curve VALUES (?,?,?)", rows, n=200)
        except Exception:
            with _L:                          # not written: back into the buffer, for the next flush
                for sid, d in buf.items():
                    n = _BUF.setdefault(sid, {})
                    for t, v in d.items():
                        n[t] = max(v, n.get(t, 0))
            raise
    return len(rows)


def points(sid: str, t0: float, t1: float) -> list:
    """[[ts, viewers]] kept for a channel between two times, the ones not written yet included."""
    _db()
    out = {}
    with store.reading():
        for ts, pts in _db().execute("SELECT ts, pts FROM live_curve WHERE sid=? AND ts BETWEEN ? AND ?",
                                     (sid, int(t0) - 2 * FLUSH, int(t1))).fetchall():
            for dt, v in json.loads(pts):
                out[ts + dt] = max(v, out.get(ts + dt, 0))
    with _L:
        for t, v in (_BUF.get(sid) or {}).items():
            out[t] = max(v, out.get(t, 0))
    return [[t, out[t]] for t in sorted(out) if t0 <= t <= t1]


def merged(S: list, fine: list) -> list:
    """The scan's readings, with the detailed ones in their place wherever those exist; at most MAX_POINTS points,
    each the highest of its slot."""
    if not fine:
        return [list(p) for p in S]
    import bisect
    ft = [p[0] for p in fine]
    out = [list(p) for p in fine]
    for ts, v in S:
        i = bisect.bisect_left(ft, ts)
        if all(abs(ts - ft[j]) > 90 for j in (i - 1, i) if 0 <= j < len(ft)):
            out.append([ts, v])
    out.sort()
    span = out[-1][0] - out[0][0]
    if len(out) > MAX_POINTS:
        w, b = max(STEP, span / MAX_POINTS), {}
        for ts, v in out:
            k = int((ts - out[0][0]) / w)
            if k not in b or v > b[k][1]:
                b[k] = [ts, v]
        out = [b[k] for k in sorted(b)]
    return out


def run():
    pruned = 0
    while True:
        time.sleep(FLUSH)
        try:
            flush()
            if time.time() - pruned > 86400:
                store.delete_slices("live_curve", "ts < ?", (int(time.time()) - KEEP_DAYS * 86400,))
                pruned = time.time()
        except Exception as e:
            print(f"Live curve: {str(e)[:120]}")


def start():
    threading.Thread(target=run, daemon=True, name="live-curve").start()
