"""CEGC 2026 clean-up (owner, 13 Dec: build a pitch file for the organizer, "clean it first").

Before 11 Dec the CEGC tracker counted every live stream of its listed Kick channels and some YouTube streams whatever
they showed, so the page holds PMGC watch parties (Snax 'PMGC 2026 | GROUP GREEN DAY 1/2', 68K / 81K, 29-30 Nov;
neyoo_gaming at 10 PM on 29 Nov; SOUL AYOGI 'PMGC 2026 LAST CHANCE', 6 Dec), Bigg Boss / Valorant / GTA / MLBB
streams and Sky Esports' other shows. Its peak, 128,265 on 29 Nov at 9:37 PM, is PMGC's group stage.

Rules, per IST day:
  - no CEGC broadcast that day (official peak under MIN_OFFICIAL): the whole day goes
  - a reading outside the official broadcast (first official reading to the last at 10%+ of the day's official peak,
    PAD either side) goes: watch parties of something else in the evening
  - a YouTube stream whose title doesn't name CEGC, or names another event / show (OTHER), goes entirely (a YouTube
    video's title is its own; a Kick channel's stored title is only its latest)
  - a Kick / other channel the scan filed that day (sc_daily) with neither BGMI nor PUBG Mobile goes for that day
Totals (ev_ticks, every 2 s) lose the removed streams' viewers at each moment (their last reading within CARRY s);
a moment left with nothing is removed. Nothing is lost: removed readings go to ev_clean_removed, old totals to
ev_clean_ticks, old stream rows to ev_clean_streams.

Two steps, like scanfix: the plan is saved first (kv PLAN, /api/health fixes.cegc_clean) and applied only when
tracker/live/cegc.json has "fix": ["clean-1"]; kv DONE when applied (once)."""
import bisect
import re
import time
from datetime import datetime

from tracker import events, store

KEY = "cegc"
PLAN, DONE = "fix_cegc_clean_plan2", "fix_cegc_clean_v1"
MIN_OFFICIAL = 1000
PAD = 1800
CARRY = 75
YT_OK = re.compile(r"\bcegc\b|\bc e g c\b|\bcecg\b|chennai esports", re.I)
OTHER = re.compile(r"pmgc|pubg mobile global|pmwc|ffws|free fire|battlin|bigg? ?boss|valorant|\bgta\b|gta ?vi|mlbb|"
                   r"\bpgc\b|bmps|bgis|bgms|bmsd|bmic|\bpic\b|scrims?\b", re.I)


def _day(ts) -> str:
    return datetime.fromtimestamp(ts, events.REPORT_TZ).strftime("%Y-%m-%d")


def _bounds(day: str):
    d0 = int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp())
    return d0, d0 + 86400


def _yt(vid: str) -> bool:
    return ":" not in vid


def _db():
    c = events._db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS ev_clean_removed (event TEXT, src TEXT, ts INTEGER, vid TEXT, viewers INTEGER, reason TEXT);
    CREATE TABLE IF NOT EXISTS ev_clean_ticks (event TEXT, ts INTEGER, total INTEGER, live INTEGER, official INTEGER,
        watch INTEGER, community INTEGER, action TEXT);
    CREATE TABLE IF NOT EXISTS ev_clean_streams (event TEXT, vid TEXT, channel TEXT, channel_id TEXT, title TEXT, kind TEXT,
        first_seen REAL, last_seen REAL, peak INTEGER, peak_at REAL, action TEXT);
    """)
    return c


def _days(c, key):
    """IST days that have totals."""
    lo, hi = c.execute("SELECT MIN(ts), MAX(ts) FROM ev_ticks WHERE event=?", (key,)).fetchone()
    if not lo:
        return []
    out, t = [], lo
    while t <= hi + 86400:
        d = _day(t)
        if not out or out[-1] != d:
            out.append(d)
        t += 3600 * 6
    return [d for d in out if c.execute("SELECT 1 FROM ev_ticks WHERE event=? AND ts>=? AND ts<? LIMIT 1",
                                        (key, *_bounds(d))).fetchone()]


def day_plan(c, key: str, day: str, streams: dict) -> dict:
    """What goes on one day: {'drop_day', 'window', 'removed': {src: [(rowid, ts, vid, viewers, reason)]},
    'ticks': [(ts, new total, new live, new official, new watch, new community, old row)], summary numbers}."""
    t0, t1 = _bounds(day)
    ticks = c.execute("SELECT ts, total, live, official, watch, community FROM ev_ticks WHERE event=? AND ts>=? AND ts<? "
                      "ORDER BY ts", (key, t0, t1)).fetchall()
    offs = [(t[0], t[3] or 0) for t in ticks if (t[3] or 0) > 0]
    opk = max((o for _, o in offs), default=0)
    drop = opk < MIN_OFFICIAL
    w0 = w1 = None
    if not drop:
        w0 = offs[0][0] - PAD
        w1 = max(ts for ts, o in offs if o >= opk * events.OVER_PCT) + PAD
    games = {}
    for sid, g in c.execute("SELECT sid, game FROM sc_daily WHERE day=?", (day,)):
        games.setdefault(sid, set()).add(g)
    has_fine = c.execute("SELECT 1 FROM ev_fine INDEXED BY ev_fine_ix WHERE event=? AND ts>=? AND ts<? LIMIT 1",
                         (key, t0, t1)).fetchone()
    removed, per_vid = {"samples": [], "fine": []}, {}
    why_vid = {}
    for vid, (ch, title, kind) in streams.items():
        if drop:
            why_vid[vid] = "no CEGC broadcast that day"
        elif _yt(vid) and (not YT_OK.search(title or "") or OTHER.search(title or "")):
            why_vid[vid] = "YouTube title is not CEGC"
        elif not _yt(vid) and vid.lower() in games and not games[vid.lower()] & {"BGMI", "PUBG Mobile"}:
            # Kick files CEGC watch parties under BGMI or PUBG Mobile (mrspikeyt's 'CEGC 2026 - Grand Finals WATCHPARTY'
            # on 12 Dec was PUBG Mobile); PUBG Mobile evenings (PMGC) go by the broadcast window instead
            why_vid[vid] = "not BGMI that day"
    for src, table, ix in (("samples", "ev_samples", "ev_samples_ix"), ("fine", "ev_fine", "ev_fine_ix")):
        if src == "fine" and not has_fine:
            continue
        # INDEXED BY: without it the planner scanned the whole table (13 Dec: the first plan ran 30+ minutes and held
        # the database log at 5 GB during the PMGC final)
        for rid, ts, vid, v in c.execute(f"SELECT rowid, ts, vid, viewers FROM {table} INDEXED BY {ix} "
                                         "WHERE event=? AND ts>=? AND ts<?", (key, t0, t1)):
            why = "no CEGC broadcast that day" if drop else (
                why_vid.get(vid) or (None if w0 <= ts <= w1 else "outside the CEGC broadcast"))
            if why:
                removed[src].append((rid, ts, vid, v or 0, why))
            if src == ("fine" if has_fine else "samples"):
                per_vid.setdefault(vid, []).append((ts, v or 0, bool(why)))
    # totals: each moment loses what the removed streams had then (their last reading within CARRY seconds)
    lists = {vid: sorted(xs) for vid, xs in per_vid.items()}
    keys = {vid: [x[0] for x in xs] for vid, xs in lists.items()}
    kind_of = {vid: (streams.get(vid) or ("", "", "watch party"))[2] or "watch party" for vid in lists}
    out_ticks, before_pk, after_pk = [], (0, 0), (0, 0, 0, 0)
    for row in ticks:
        ts, total, live, off, wat, com = row[0], row[1] or 0, row[2] or 0, row[3] or 0, row[4] or 0, row[5] or 0
        if total > before_pk[1]:
            before_pk = (ts, total)
        sub = {"official": 0, "watch party": 0, "community": 0}
        n = 0
        if drop:
            out_ticks.append((ts, 0, 0, 0, 0, 0, row))
            continue
        else:
            for vid, xs in lists.items():
                i = bisect.bisect_right(keys[vid], ts) - 1
                if i >= 0 and ts - xs[i][0] <= CARRY and xs[i][2] and xs[i][1] > 0:
                    k = kind_of[vid] if kind_of[vid] in sub else "watch party"
                    sub[k] += xs[i][1]
                    n += 1
        if not any(sub.values()):
            if total > after_pk[1]:
                after_pk = (ts, total, off, wat)
            continue
        no, nw, nc = max(0, off - sub["official"]), max(0, wat - sub["watch party"]), max(0, com - sub["community"])
        nt = no + nw + nc if (off + wat + com) else max(0, total - sum(sub.values()))
        out_ticks.append((ts, nt, max(0, live - n), no, nw, nc, row))
        if nt > after_pk[1]:
            after_pk = (ts, nt, no, nw)
    gone = {}
    for src in removed:
        for _, ts, vid, v, why in removed[src]:
            g = gone.setdefault(vid, {"vid": vid, "peak": 0, "readings": 0, "why": why})
            g["peak"] = max(g["peak"], v)
            g["readings"] += 1
    top = sorted(gone.values(), key=lambda g: -g["peak"])
    for g in top:
        ch, title, kind = streams.get(g["vid"]) or ("", "", "")
        g.update(channel=ch, title=(title or "")[:80], kind=kind)
    tf = lambda t: datetime.fromtimestamp(t, events.REPORT_TZ).strftime("%I:%M %p") if t else ""
    return {"day": day, "drop_day": drop, "official_peak": opk,
            "window": [tf(w0 + PAD), tf(w1 - PAD)] if w0 else None,
            "peak_before": before_pk[1], "peak_before_at": tf(before_pk[0]),
            "peak_after": after_pk[1], "peak_after_at": tf(after_pk[0]),
            "split_after": {"official": after_pk[2], "watch": after_pk[3]},
            "ticks_changed": sum(1 for t in out_ticks if t[1] > 0), "ticks_removed": sum(1 for t in out_ticks if t[1] <= 0),
            "readings_removed": sum(len(v) for v in removed.values()),
            "streams_removed": top, "_removed": removed, "_ticks": out_ticks}


def _day_rows(c_key: str = KEY):
    """Each day's plan in turn, one short read each; only one day's rows are in memory at a time (13 Dec: holding
    every day's rows, finals days with 2-second readings, the plan failed with an empty error, likely memory)."""
    with store.reading():
        c = events._db()
        streams = {r[0]: (r[1], r[2], r[3]) for r in c.execute(
            "SELECT vid, channel, title, kind FROM ev_streams WHERE event=?", (c_key,))}
        dl = _days(c, c_key)
    store.kv_set(PLAN + ":progress", {"started": int(time.time()), "days": len(dl), "at": None})
    for d in dl:
        store.kv_set(PLAN + ":progress", {"started": (store.kv_get(PLAN + ":progress") or {}).get("started"),
                                          "days": len(dl), "at": d, "ts": int(time.time())})
        for attempt in (1, 2):                 # a read the checkpointer interrupts is tried once more
            try:
                with store.reading():
                    dp = day_plan(events._db(), c_key, d, streams)
                break
            except Exception as e:
                if attempt == 2:
                    raise RuntimeError(f"day {d}: {e!r}") from e
                time.sleep(5)
        yield dp
        time.sleep(0.5)


def _strip(d: dict) -> dict:
    x = {k: v for k, v in d.items() if not k.startswith("_")}
    x["streams_removed"] = [{k: g[k] for k in ("channel", "kind", "peak", "why", "title")} for g in d["streams_removed"][:12]]
    return x


def plan(key: str = KEY) -> dict:
    """The summary of what would change (no row lists)."""
    days = [_strip(dp) for dp in _day_rows(key)]
    return summary({"days": days, "made": int(time.time())})


def summary(p: dict) -> dict:
    days = p["days"]
    best = max(days, key=lambda d: d["peak_after"], default=None)
    return {"made": p["made"], "peak_before": max((d["peak_before"] for d in days), default=0),
            "peak_after": max((d["peak_after"] for d in days), default=0),
            "peak_after_day": best["day"] if best else None, "days": days}


def apply(key: str = KEY) -> dict:
    days = []
    for d in _day_rows(key):
        days.append(_strip(d))
        if not d["_removed"]["samples"] and not d["_removed"]["fine"] and not d["_ticks"]:
            continue
        with store._lock:
            c = _db()
            for src, table in (("samples", "ev_samples"), ("fine", "ev_fine")):
                rows = d["_removed"][src]
                for i in range(0, len(rows), 5000):
                    part = rows[i:i + 5000]
                    c.executemany("INSERT INTO ev_clean_removed VALUES (?,?,?,?,?,?)",
                                  [(key, src, ts, vid, v, why) for _, ts, vid, v, why in part])
                    c.executemany(f"DELETE FROM {table} WHERE rowid=?", [(r[0],) for r in part])
            for i in range(0, len(d["_ticks"]), 5000):
                part = d["_ticks"][i:i + 5000]
                c.executemany("INSERT INTO ev_clean_ticks VALUES (?,?,?,?,?,?,?,?)",
                              [(key, *t[6], "removed" if t[1] <= 0 else "changed") for t in part])
                c.executemany("DELETE FROM ev_ticks WHERE event=? AND ts=?", [(key, t[0]) for t in part if t[1] <= 0])
                c.executemany("UPDATE ev_ticks SET total=?, live=?, official=?, watch=?, community=? WHERE event=? AND ts=?",
                              [(t[1], t[2], t[3], t[4], t[5], key, t[0]) for t in part if t[1] > 0])
            c.commit()
        del d
        time.sleep(0.3)                     # let the live counters write between days
    p = {"days": days, "made": int(time.time())}
    # streams: peak / first / last from what is left; a stream with nothing left goes (kept in ev_clean_streams)
    with store._lock:
        c = _db()
        old = c.execute("SELECT event, vid, channel, channel_id, title, kind, first_seen, last_seen, peak, peak_at "
                        "FROM ev_streams WHERE event=?", (key,)).fetchall()
        left = {}
        for table in ("ev_samples", "ev_fine"):
            for vid, mn, mx, pk in c.execute(f"SELECT vid, MIN(ts), MAX(ts), MAX(viewers) FROM {table} WHERE event=? "
                                             "GROUP BY vid", (key,)):
                a = left.get(vid)
                left[vid] = (min(mn, a[0]), max(mx, a[1]), max(pk or 0, a[2])) if a else (mn, mx, pk or 0)
        for r in old:
            vid = r[1]
            if vid not in left:
                c.execute("INSERT INTO ev_clean_streams VALUES (?,?,?,?,?,?,?,?,?,?,?)", (*r, "removed"))
                c.execute("DELETE FROM ev_streams WHERE event=? AND vid=?", (key, vid))
                continue
            mn, mx, pk = left[vid]
            if pk != r[8] or mn != r[6] or mx != r[7]:
                at = c.execute("SELECT ts FROM ev_samples WHERE event=? AND vid=? AND viewers=? LIMIT 1", (key, vid, pk)).fetchone() \
                    or c.execute("SELECT ts FROM ev_fine WHERE event=? AND vid=? AND viewers=? LIMIT 1", (key, vid, pk)).fetchone()
                c.execute("INSERT INTO ev_clean_streams VALUES (?,?,?,?,?,?,?,?,?,?,?)", (*r, "changed"))
                c.execute("UPDATE ev_streams SET first_seen=?, last_seen=?, peak=?, peak_at=? WHERE event=? AND vid=?",
                          (mn, mx, pk, at[0] if at else r[9], key, vid))
        c.execute("DELETE FROM kv WHERE key=?", (f"event_peak_break:{key}",))
        c.commit()
        top = c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (key,)).fetchone()[0] or 0
    try:
        from tracker import scanfix
        scanfix._forget(key)
    except Exception:
        pass
    s = summary(p)
    s.update(applied=int(time.time()), peak_now=top)
    store.kv_set(DONE, {k: s[k] for k in ("made", "applied", "peak_before", "peak_after", "peak_after_day", "peak_now")})
    store.kv_set(PLAN, s)
    print(f"CEGC clean-up applied: peak {s['peak_before']} -> {top}", flush=True)
    return s


_BUSY = [False]


def run_once():
    """From the minutely loop: starts the work on its own thread (the first plan held the minutely loop 30 minutes)."""
    if _BUSY[0] or store.kv_get(DONE) or not events.get(KEY):
        return
    last = store.kv_get(PLAN) or {}
    wants = "clean-1" in (events.live_list(KEY).get("fix") or [])
    if not wants and time.time() - (last.get("made") or 0) <= (600 if "error" in last else 6 * 3600):
        return
    _BUSY[0] = True

    def go():
        try:
            _work()
        finally:
            _BUSY[0] = False
    import threading
    threading.Thread(target=go, daemon=True, name="cegc-clean").start()


def _work():
    """Plan once (again every 6 hours until applied), apply on the live list's word."""
    store.kv_set(PLAN + ":progress", {"thread": "started", "ts": int(time.time())})
    if "clean-1" in (events.live_list(KEY).get("fix") or []):
        apply()
        return
    last = store.kv_get(PLAN) or {}
    if time.time() - (last.get("made") or 0) > (600 if "error" in last else 6 * 3600):   # a failed plan: again in 10 min
        try:
            store.kv_set(PLAN, plan())
        except Exception as e:                 # 13 Dec: str(e) was empty; keep the type and where it happened
            import traceback
            tb = traceback.format_exc().strip().splitlines()
            store.kv_set(PLAN, {"error": repr(e)[:300], "where": [x.strip() for x in tb if x.strip().startswith("File")][-3:],
                                "made": int(time.time())})
