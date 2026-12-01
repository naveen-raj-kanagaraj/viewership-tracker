"""One-time corrections the owner approved (28 Nov 2026), run once from the minutely loop.

FFWS Global Finals 2026, final day (28 Nov IST): the tracker missed streams the site-wide scan filed under the event
(TikTok accounts the old TikTok rule turned away: Free Fire Esports BR, Garena Free Fire Brasil, Garena Free Fire VN,
most of Free Fire Esports VN; a few YouTube streams). For every 2-second total of that broadcast, each missed stream's
viewers (the scan's readings, joined in a straight line when under 10 minutes apart) are added where the tracker had
no reading of that stream, and the stream is added to the tracker's lists. The tracker page, the tournament page and
the esports table then show one peak.
  Two steps, so the numbers can be checked before anything changes: the plan (what would be added, peak before and
  after) is saved first (kv fix_ffws_final_plan, on /api/health); it is applied only when the event's live list says
  "fix": ["apply-1"] (a live-list commit, no restart).
  A stream counts only if the tracker's own rules accept it (events.relevant with its title then) and only for the time
  it was on the event: a YouTube video whose title names it (sc_vstreams), elsewhere only when the channel's readings
  that day span about the time the scan had it under the event (else it streamed other things too: left out).

CEGC 2026, 3 Nov: the worldwide totals still had the Portuguese channel the tracker dropped that day (125,648 at the
peak vs the tracker's 117,225); that day's per-stream readings are gone, so each worldwide reading of that day is
capped at the tracker's total at the same moment.
"""
import bisect
import time
from datetime import datetime

from tracker import events, store

FFWS, FFWS_DAY, FFWS_TOUR = "lp-ffws-global-17ea", "2026-11-28", "FFWS Global Finals 2026"
PLAN, DONE = "fix_ffws_final_plan4", "fix_ffws_final_v1"
CEGC_FLAG = "fix_cegc_3nov_v1"
NEAR = 90            # a tracker reading this close (s): the tracker counted that stream then
JOIN = 1500          # scan readings up to this far apart are joined in a line (the scan saved every 20 minutes
                     # during the final: plan 1 joined only under 10 minutes and counted each reading for 2.5 minutes,
                     # so the added viewers came and went and made a peak at 9:21 PM that wasn't there)
EDGE = 300           # a reading counts this long before the first / after the last when no scan says otherwise


def _value(pts: list, xs: list, t: float) -> int:
    i = bisect.bisect_right(xs, t)
    a = pts[i - 1] if i > 0 else None
    b = pts[i] if i < len(pts) else None
    if a and b and b[0] - a[0] <= JOIN:
        return int(a[1] + (b[1] - a[1]) * (t - a[0]) / ((b[0] - a[0]) or 1))
    if a and t - a[0] <= EDGE:
        return int(a[1])
    if b and b[0] - t <= EDGE:
        return int(b[1])
    return 0


def _near(have: list, t: float) -> bool:
    i = bisect.bisect_left(have, t - NEAR)
    return i < len(have) and have[i] <= t + NEAR


def plan(key: str = None, day: str = None, tour: str = None) -> dict:
    key, day, tour = key or FFWS, day or FFWS_DAY, tour or FFWS_TOUR
    ev = events.get(key)
    win = [w for w in events.broadcast_windows(key) if w[0] == day] if ev else []
    if not ev or not win:
        return {"error": "no such event or broadcast day"}
    _, b0, b1 = win[0]
    with store.reading():
        c = events._db()
        chans = c.execute("""SELECT t.sid, t.peak, t.mins, t.title, ch.name FROM sc_tour_ch t
                             LEFT JOIN sc_channels ch ON ch.sid=t.sid WHERE t.tour=? AND t.day=? ORDER BY t.peak DESC""",
                          (tour, day)).fetchall()
        # + channels checked by hand (the live list's "count"): the scan didn't file them under the tournament that day
        # (PIC 2026, 28 Nov: mrzgoku's Kick watch party; Psy Hub's 'PIC Grand Finals Day 2 - S8UL PUBG PC Watchparty')
        have_sid = {r[0] for r in chans}
        for x in events.live_list(key).get("count") or []:
            sid = x if ":" in x else (f"yt:{x}" if x.startswith("UC") else "")
            if not sid or sid in have_sid:
                continue
            r = c.execute("SELECT MAX(d.peak), SUM(d.mins), ch.name FROM sc_daily d LEFT JOIN sc_channels ch ON ch.sid=d.sid "
                          "WHERE d.sid=? AND d.day=?", (sid, day)).fetchone()
            if r and r[0]:
                chans.append((sid, r[0], r[1], "", r[2]))
        hand = {x if ":" in x else f"yt:{x}" for x in events.live_list(key).get("count") or []}
        cand = []
        for sid, cpk, mins, ctitle, name in chans:
            name = name or sid.split(":", 1)[1]
            plat = sid.split(":", 1)[0]
            pts, vid, why = [], sid.lower(), ""
            if plat == "yt":
                vid, spans = None, []
                for v, f0, f1 in c.execute("SELECT vid, first_ts, last_ts FROM sc_vstreams WHERE sid=? AND first_ts<=? AND last_ts>=?",
                                           (sid, b1, b0)):
                    r = c.execute("SELECT title FROM yt_videos WHERE vid=?", (v,)).fetchone()
                    ti = (r and r[0]) or ctitle or ""
                    if events.relevant(ev, {"vid": v, "channel": name, "channel_id": sid[3:], "title": ti}):
                        spans.append((max(f0, b0 - JOIN), min(f1, b1 + JOIN)))
                        vid = vid or v
                if not spans:
                    cand.append({"sid": sid, "name": name, "ok": False, "why": "no video of the event"})
                    continue
                for s0, s1 in spans:                 # the readings while the scan saw that video
                    pts += c.execute("SELECT ts, MAX(viewers) FROM sc_samples WHERE sid=? AND ts BETWEEN ? AND ? AND viewers>0 "
                                     "GROUP BY ts", (sid, s0, s1)).fetchall()
                cid = sid[3:]
            else:
                cid = sid.lower()                    # 'kick:slug': the page finds the logo by it
                s = {"vid": vid, "channel": name, "channel_id": "", "title": ctitle or ""}
                if not events.relevant(ev, s):
                    cand.append({"sid": sid, "name": name, "ok": False, "why": "the tracker's rules turn it away"})
                    continue
                # live much longer that day than the scan had it on the event: it streamed other things too. Both in
                # the scan's own minutes (sc_daily and sc_tour_ch count the same way; plan 2 compared them with
                # minutes from the readings, which during the final were 20 minutes apart, and left everyone out)
                day_min = c.execute("SELECT COALESCE(SUM(mins), 0) FROM sc_daily WHERE sid=? AND day=?", (sid, day)).fetchone()[0]
                if sid not in hand and day_min > 1.5 * (mins or 0) + 15:
                    cand.append({"sid": sid, "name": name, "ok": False, "why": f"live {round(day_min)} min that day, "
                                 f"{round(mins or 0)} min of it on the event: other streams too"})
                    continue
                pts = c.execute("SELECT ts, MAX(viewers) FROM sc_samples WHERE sid=? AND ts BETWEEN ? AND ? AND viewers>0 "
                                "GROUP BY ts", (sid, b0 - JOIN, b1 + JOIN)).fetchall()
            pts = sorted({(int(a), int(b)) for a, b in pts})
            if not pts:
                cand.append({"sid": sid, "name": name, "ok": False, "why": "no scan readings during the broadcast"})
                continue
            have = sorted({r[0] for r in c.execute(
                "SELECT s.ts FROM ev_samples s JOIN ev_streams e ON e.event=s.event AND e.vid=s.vid WHERE s.event=? AND "
                "s.ts BETWEEN ? AND ? AND s.viewers>0 AND (s.vid=? OR (?<>'' AND e.channel_id=?))",
                (key, b0 - 300, b1 + 300, vid, cid, cid))})
            if have:                                 # the tracker counted it: its own readings stand, nothing added
                cand.append({"sid": sid, "name": name, "ok": False, "why": f"counted by the tracker ({len(have)} readings)"})
                continue
            title = ctitle or ""
            kind = events.kind_of(ev, {"vid": vid, "channel": name, "channel_id": cid, "title": title})
            cand.append({"sid": sid, "name": name, "vid": vid, "cid": cid, "title": title, "kind": kind, "ok": True,
                         "pts": pts, "have": have})
        scans = [r[0] for r in c.execute("SELECT DISTINCT ts FROM sc_reg WHERE region='tour:global' AND game=? AND ts BETWEEN ? AND ? "
                                         "ORDER BY ts", (tour, b0 - JOIN, b1 + JOIN))]
        ticks = c.execute("SELECT ts, total, live, official, watch, community FROM ev_ticks WHERE event=? AND ts BETWEEN ? AND ? "
                          "ORDER BY ts", (key, b0, b1)).fetchall()
    ok = [x for x in cand if x["ok"]]
    for x in ok:
        # a scan that ran and didn't see the stream reads 0 (it had ended, or not started): the line goes to 0 there
        # instead of holding the last reading (plan 3 held Free Fire Esports VN at 26,632 for 10 minutes after its
        # last reading, although the next scan, 20 minutes later, didn't find it)
        seen = {p[0] for p in x["pts"]}
        lo, hi = x["pts"][0][0] - JOIN, x["pts"][-1][0] + JOIN
        x["pts"] = sorted(x["pts"] + [(t, 0) for t in scans if lo <= t <= hi and all(abs(t - u) > 60 for u in seen)])
        x["xs"] = [p[0] for p in x["pts"]]
    new, added = [], {x["sid"]: 0 for x in ok}
    for t in ticks:
        tot, n, off, wat = t[1], t[2], t[3], t[4]
        for x in ok:
            if _near(x["have"], t[0]):
                continue
            v = _value(x["pts"], x["xs"], t[0])
            if v <= 0:
                continue
            added[x["sid"]] = max(added[x["sid"]], v)
            tot, n = tot + v, n + 1
            if x["kind"] == "official":
                off += v
            else:
                wat += v
        if tot != t[1]:
            new.append((tot, n, off, wat, key, t[0]))
    before = max(ticks, key=lambda t: t[1]) if ticks else None
    after = max([(r[5], r[0]) for r in new] + [(t[0], t[1]) for t in ticks if t[1] > 0], key=lambda z: z[1]) if ticks else None
    when = lambda ts: datetime.fromtimestamp(ts, events.REPORT_TZ).strftime("%I:%M:%S %p IST") if ts else ""
    out = {"event": key, "day": day, "window": [b0, b1], "ticks": len(ticks), "ticks_changed": len(new),
           "peak_before": before[1] if before else 0, "peak_before_at": when(before[0]) if before else "",
           "peak_after": after[1] if after else 0, "peak_after_at": when(after[0]) if after else "",
           "added": sorted(({"sid": x["sid"], "name": x["name"], "kind": x["kind"], "readings": len(x["pts"]),
                             "max_added": added[x["sid"]], "tracker_had": len(x["have"])} for x in ok if added[x["sid"]]),
                           key=lambda z: -z["max_added"]),
           "left_out": [{"sid": x["sid"], "name": x["name"], "why": x["why"]} for x in cand if not x["ok"]][:60],
           "made": int(time.time())}
    return {"summary": out, "rows": new, "ok": [x for x in ok if added[x["sid"]]], "after": after}


def apply(key: str = None, day: str = None, tour: str = None) -> dict:
    key = key or FFWS
    p = plan(key, day, tour)
    if "summary" in p and not p["ok"]:
        s = dict(p["summary"], applied=int(time.time()), note="nothing to add")
        store.kv_set(_done_flag(key, s["day"]), s)
        return s
    if "summary" not in p:
        return p
    s = p["summary"]
    peak_ts = p["after"][0] if p["after"] else 0
    with store._lock:
        c = events._db()
        c.executemany("UPDATE ev_ticks SET total=?, live=?, official=?, watch=? WHERE event=? AND ts=?", p["rows"])
        fine = c.execute("SELECT 1 FROM ev_fine WHERE event=? AND ts BETWEEN ? AND ? LIMIT 1", (key, *s["window"])).fetchone()
        for x in p["ok"]:
            fill = [(t, v) for t, v in x["pts"] if v > 0 and not _near(x["have"], t)]
            if not fill:
                continue
            c.executemany("INSERT INTO ev_samples (event, ts, vid, viewers) VALUES (?,?,?,?)", [(key, int(t), x["vid"], int(v)) for t, v in fill])
            if fine:
                c.executemany("INSERT INTO ev_fine (event, ts, vid, viewers) VALUES (?,?,?,?)", [(key, int(t), x["vid"], int(v)) for t, v in fill])
            pk = max(fill, key=lambda z: z[1])
            c.execute("""INSERT INTO ev_streams (event, vid, channel, channel_id, title, kind, first_seen, last_seen, peak, peak_at)
                         VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(event, vid) DO UPDATE SET
                         first_seen=MIN(ev_streams.first_seen, excluded.first_seen),
                         last_seen=MAX(ev_streams.last_seen, excluded.last_seen),
                         peak_at=CASE WHEN excluded.peak > ev_streams.peak THEN excluded.peak_at ELSE ev_streams.peak_at END,
                         peak=MAX(ev_streams.peak, excluded.peak)""",
                      (key, x["vid"], x["name"], x["cid"], x["title"], x["kind"], fill[0][0], fill[-1][0], int(pk[1]), pk[0]))
        # who made up the new peak: the tracker's readings nearest to it, plus the added streams at that moment
        near = c.execute("SELECT ts FROM ev_samples WHERE event=? AND ts BETWEEN ? AND ? ORDER BY ABS(ts-?) LIMIT 1",
                         (key, peak_ts - 60, peak_ts + 60, peak_ts)).fetchone()
        streams = []
        if near:
            streams = [{"vid": r[0], "viewers": r[1], "channel": r[2], "title": r[3], "kind": r[4]} for r in c.execute(
                "SELECT s.vid, s.viewers, e.channel, e.title, e.kind FROM ev_samples s JOIN ev_streams e ON e.event=s.event AND "
                "e.vid=s.vid WHERE s.event=? AND s.ts=? AND s.viewers>0", (key, near[0]))]
        have = {z["vid"] for z in streams}
        for x in p["ok"]:
            v = 0 if _near(x["have"], peak_ts) else _value(x["pts"], x["xs"], peak_ts)
            if v > 0 and x["vid"] not in have:
                streams.append({"vid": x["vid"], "viewers": v, "channel": x["name"], "title": x["title"], "kind": x["kind"]})
        c.commit()
        top = c.execute("SELECT MAX(total) FROM ev_ticks WHERE event=?", (key,)).fetchone()[0] or 0
    if s["peak_after"] >= top:              # this day holds the event's peak: say who made it up
        store.kv_set(f"event_peak_break:{key}", {"ts": int(peak_ts), "total": s["peak_after"],
                                                 "streams": sorted(streams, key=lambda z: -z["viewers"])})
    _forget(key)
    s = dict(s, applied=int(time.time()))
    store.kv_set(DONE if key == FFWS else _done_flag(key, s["day"]), s)
    print(f"{key} {s['day']} corrected: peak {s['peak_before']} -> {s['peak_after']}, {len(s['added'])} streams added, "
          f"{s['ticks_changed']} readings changed", flush=True)
    return s


def _forget(key: str):
    """Every copy built from the old numbers."""
    import os
    try:
        from tracker import eventpage
        eventpage._cache.pop(key, None)
        try:
            os.remove(eventpage._disk_path(key))
        except OSError:
            pass
    except Exception:
        pass
    for k in [k for k in list(getattr(events, "_DAYS", {})) if isinstance(k, tuple) and k and k[0] == key]:
        events._DAYS.pop(k, None)
    for d in ("_WHO", "_BEST"):
        getattr(events, d, {}).pop(key, None)


def cegc_cap(tour: str = "CEGC 2026", key: str = "cegc", day: str = "2026-11-03") -> dict:
    """CEGC worldwide, 3 Nov: each reading capped at the tracker's total at the same moment (owner: use 117,225)."""
    with store.reading():
        c = events._db()
        rows = c.execute("SELECT ts, viewers FROM sc_reg WHERE region='tour:global' AND game=? AND date(ts + 19800, 'unixepoch')=?",
                         (tour, day)).fetchall()
        if not rows:
            return {"error": "no readings"}
        tk = c.execute("SELECT ts, total FROM ev_ticks WHERE event=? AND ts BETWEEN ? AND ? ORDER BY ts",
                       (key, rows[0][0] - 600, max(r[0] for r in rows) + 600)).fetchall()
    xs = [t[0] for t in tk]
    upd = []
    for ts, v in rows:
        i = bisect.bisect_left(xs, ts)
        best = min((tk[j] for j in (i - 1, i) if 0 <= j < len(tk)), key=lambda t: abs(t[0] - ts), default=None)
        if best and abs(best[0] - ts) <= 120 and v > best[1]:
            upd.append((best[1], tour, ts))
    with store._lock:
        c = events._db()
        old = c.execute("SELECT peak FROM sc_tour WHERE tour=? AND region='global'", (tour,)).fetchone()
        c.executemany("UPDATE sc_reg SET viewers=? WHERE region='tour:global' AND game=? AND ts=?", upd)
        pk = c.execute("SELECT ts, viewers FROM sc_reg WHERE region='tour:global' AND game=? ORDER BY viewers DESC LIMIT 1", (tour,)).fetchone()
        if pk:
            c.execute("UPDATE sc_tour SET peak=?, peak_at=? WHERE tour=? AND region='global'", (pk[1], pk[0], tour))
        c.commit()
    return {"readings": len(rows), "capped": len(upd), "peak_before": old[0] if old else None, "peak_after": pk[1] if pk else None,
            "ts": int(time.time())}


# Other broadcast days to correct the same way: (event, IST day, the scan's tournament name). Owner, 30 Nov: "PUBG
# India Cup: you've missed a lot of streamers and watch parties (8bit Binks, RakaZone), did you check Kick?". The PIC
# tracker had no Kick and narrow title words ('pic 2026'), so on the Grand Finals it missed RakaZone Gaming ('PUBG PIC
# Finals Watchparty', 7,944), s8ul_sid on Kick ('PIC GRAND FINALS WATCHPARTY', 4,491), mrzgoku on Kick ('PIC 2026 -
# GRAND FINALS WATCH PARTY', 3,677) and Psy Hub. The scan's readings of those days are kept 3 days (to 1-2 Dec IST).
# The plan is on /api/health (fixes.jobs); "fix": ["apply-<day>"] in the event's live list applies it.
JOBS = [("pic", "2026-11-28", "PIC 2026"), ("pic", "2026-11-29", "PIC 2026")]
REPLAN = 1800        # a plan is made again every 30 minutes until applied (the live list's "count" may change)


def _done_flag(key: str, day: str) -> str:
    return f"fix_done:{key}:{day}"


def _plan_flag(key: str, day: str) -> str:
    return f"fix_plan:{key}:{day}"


def jobs_status() -> list:
    return [{"event": k, "day": d, "plan": store.kv_get(_plan_flag(k, d)), "done": store.kv_get(_done_flag(k, d))}
            for k, d, _ in JOBS]


def _fill_ids():
    """Kick / Twitch streams added by the corrections before 30 Nov had no channel id, so no logo (owner: 'some
    streamer logo not showing ... no sid'): their id is the stream id ('kick:slug'). Once."""
    if store.kv_get("fix_fill_ids_v1"):
        return
    with store._lock:
        c = events._db()
        n = c.execute("UPDATE ev_streams SET channel_id=vid WHERE COALESCE(channel_id,'')='' AND "
                      "(vid LIKE 'kick:%' OR vid LIKE 'twitch:%' OR vid LIKE 'tiktok:%')").rowcount
        c.commit()
    events._DAYS.clear()
    store.kv_set("fix_fill_ids_v1", {"rows": n, "ts": int(time.time())})


# Titles the corrections couldn't read (Kick keeps no past titles; Psy Hub's video wasn't in the scan's video list),
# read by hand on 30 Nov from the channels' own titles that day
TITLES = {("pic", "kick:s8ul_sid"): "PIC GRAND FINALS WATCHPARTY",
          ("pic", "kick:mrzgoku"): "PIC 2026 - GRAND FINALS WATCH PARTY ( 18+ )",
          ("pic", "YU92O7A-3qA"): "PIC Grand Finals Day 2 - S8UL 🚀 PUBG PC Watchparty"}


def _fill_titles():
    if store.kv_get("fix_titles_v1"):
        return
    with store._lock:
        c = events._db()
        n = sum(c.execute("UPDATE ev_streams SET title=? WHERE event=? AND vid=? AND COALESCE(title,'')=''", (t, k, v)).rowcount
                for (k, v), t in TITLES.items())
        c.commit()
    events._DAYS.clear()
    store.kv_set("fix_titles_v1", {"rows": n, "ts": int(time.time())})


def _cut_after_last_day():
    """A tracker that kept recording after its tournament's last day (PIC on 1 Dec: KRAFTON INDIA ESPORTS' PGC 2026
    stream) loses those readings, once per last day (kv ev_cut:<key>:<day>)."""
    for key, pr in events.PRESETS.items():
        cut = events.last_cut(key)
        flag = f"ev_cut:{key}:{pr.get('last_day')}"
        if not cut or time.time() < cut or store.kv_get(flag):
            continue
        n = {}
        with store._lock:
            c = events._db()
            for t in ("ev_ticks", "ev_samples", "ev_fine", "ev_anomalies"):
                n[t] = c.execute(f"DELETE FROM {t} WHERE event=? AND ts>=?", (key, cut)).rowcount
            n["ev_streams"] = c.execute("DELETE FROM ev_streams WHERE event=? AND first_seen>=?", (key, cut)).rowcount
            c.commit()
        store.kv_set(flag, dict(n, ts=int(time.time())))
        store.kv_set(f"export_tick:{key}", 0)          # its data files are written again without them
        for k in [k for k in events._DAYS if k[0] == key]:
            events._DAYS.pop(k, None)
        print(f"Tracker {key}: readings after its last day removed {n}", flush=True)


def run_once():
    """From the minutely loop."""
    _cut_after_last_day()
    run_audit()
    for a in AGG:
        try:
            add_day_stream(*a)
        except Exception as e:
            print(f"Add day stream {a}: {str(e)[:150]}")
    _fill_ids()
    _fill_titles()
    events.sync_scene()
    if not store.kv_get(CEGC_FLAG):
        store.kv_set(CEGC_FLAG, cegc_cap())
    for key, day, tour in JOBS:
        if store.kv_get(_done_flag(key, day)) or not events.get(key):
            continue
        try:
            if f"apply-{day}" in (events.live_list(key).get("fix") or []):
                apply(key, day, tour)
            elif time.time() - ((store.kv_get(_plan_flag(key, day)) or {}).get("made") or 0) > REPLAN:
                p = plan(key, day, tour)
                store.kv_set(_plan_flag(key, day), p.get("summary") or dict(p, made=int(time.time())))
        except Exception as e:
            store.kv_set(_plan_flag(key, day), {"error": str(e)[:200], "made": int(time.time())})
    if store.kv_get(DONE):
        return
    if "apply-1" in (events.live_list(FFWS).get("fix") or []):
        apply()
    elif not store.kv_get(PLAN):
        p = plan()
        store.kv_set(PLAN, p.get("summary") or p)


# ---------- every broadcast day of a tournament against the site's own scan (owner, 1 Dec: "for pubg india cup did
# you check all the streams views and hours watched? did you add all the air days? all streamers?") ----------
# The tracker missed parts of some days (PIC 19 Nov: 47 minutes of a 3 h 39 broadcast; 21 Nov: 1 h 39 of 3 h 44) and
# streams on others (14 Nov: the scan saw 9,715 at once on PIC streams, the tracker 6,221). The scan keeps each
# tournament's total every few minutes for 400 days (sc_reg 'tour:global'). For each day, inside the official
# broadcast (its videos' first / last scan reading), this plans:
#   fill  - 30-second readings where the tracker has none for 5+ minutes, from the scan's total (in a straight line
#           between its readings, up to 25 minutes apart), official / watch parties split as in the day's tracked part
#   raise - readings where the scan's total at that moment (a reading within 2.5 minutes) is above the tracker's:
#           the difference is streams the tracker didn't follow, counted as watch parties
# and lists the channels the scan filed under the tournament that day with what the tracker has for them. Applied
# per day when the live list's "fix" has "fill-<day>" (kv fill_done:<key>:<day>, once).
AUDIT = {"pic": ("PIC 2026", ["2026-11-12", "2026-11-13", "2026-11-14", "2026-11-15", "2026-11-19", "2026-11-20",
                              "2026-11-21", "2026-11-22", "2026-11-26", "2026-11-28", "2026-11-29"])}
GAP = 300
NEAR = 150


def _day_bounds(day: str):
    d0 = int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp())
    return d0, d0 + 86400


def audit_day(key: str, day: str, tour: str) -> dict:
    from tracker import scene
    ev = events.get(key)
    d0, d1 = _day_bounds(day)
    offs = ["yt:" + c for c in events.PRESETS.get(key, {}).get("official_channels", [])]
    with store.reading():
        ec, sc = events._db(), scene._db()
        ticks = ec.execute("SELECT ts, total, official, watch, community FROM ev_ticks WHERE event=? AND ts>=? AND ts<? "
                           "ORDER BY ts", (key, d0, d1)).fetchall()
        reg = sc.execute("SELECT ts, MAX(viewers) FROM sc_reg WHERE region='tour:global' AND game=? AND ts>=? AND ts<? "
                         "GROUP BY ts ORDER BY ts", (tour, d0, d1)).fetchall()
        vs = sc.execute(f"SELECT v.vid, v.first_ts, v.last_ts, v.peak, v.hw, COALESCE(y.title, '') FROM sc_vstreams v "
                        f"LEFT JOIN yt_videos y ON y.vid=v.vid WHERE v.sid IN ({','.join('?' * len(offs)) or 'NULL'}) "
                        f"AND v.last_ts>=? AND v.first_ts<?", (*offs, d0, d1)).fetchall()
        tch = sc.execute("SELECT t.sid, COALESCE(c.name, t.sid), t.peak, t.mins, t.hw, t.title FROM sc_tour_ch t "
                         "LEFT JOIN sc_channels c ON c.sid=t.sid WHERE t.tour=? AND t.day=? ORDER BY t.peak DESC", (tour, day)).fetchall()
        mine = ec.execute("SELECT e.vid, e.channel, e.channel_id, MAX(s.viewers) FROM ev_samples s JOIN ev_streams e ON "
                          "e.event=s.event AND e.vid=s.vid WHERE s.event=? AND s.ts>=? AND s.ts<? GROUP BY e.vid", (key, d0, d1)).fetchall()
    offv = [v for v in vs if ev and events.relevant(ev, {"vid": v[0], "channel": "", "title": v[5]})] or vs
    if offv:
        w0, w1 = min(v[1] for v in offv), max(v[2] for v in offv)
    elif ticks:
        w0, w1 = ticks[0][0], ticks[-1][0]
    else:
        return {"day": day, "note": "no broadcast found"}
    xs = [r[0] for r in reg]
    inw = [t for t in ticks if w0 - 60 <= t[0] <= w1 + 60]
    tr_off = sum(t[2] for t in inw) or 0
    tr_tot = sum(t[1] for t in inw) or 0
    off_share = (tr_off / tr_tot) if tr_tot else 1.0
    # gaps inside the window
    edges = [w0] + [t[0] for t in inw] + [w1]
    fill = []
    for a, b in zip(edges, edges[1:]):
        if b - a > GAP:
            t = a + 30
            while t < b - 15:
                v = _value(reg, xs, t)
                if v > 0:
                    fill.append((t, v))
                t += 30
    # readings below the scan's total at the same moment, only when the scan filed a stream under the tournament that
    # the tracker didn't follow (otherwise it's two counts of the same streams a few seconds apart: no raise), above
    # 3% + 50, and at most those streams' own peaks
    have = {}
    for vid, ch, cid, pk in mine:
        sid = events._who({"vid": vid, "channel_id": cid or ""}) or vid
        have[sid] = max(have.get(sid, 0), pk or 0)
    missing = [(sid_, n_, p_, ti_) for sid_, n_, p_, m_, h_, ti_ in tch if not have.get(sid_) and (p_ or 0) >= 50]
    capr = sum(m[2] for m in missing)
    raise_ = []
    for t in (inw if missing else []):
        i = bisect.bisect_left(xs, t[0])
        near = [reg[j] for j in (i - 1, i) if 0 <= j < len(reg) and abs(reg[j][0] - t[0]) <= NEAR]
        if near:
            sv = max(r[1] for r in near)
            if sv > t[1] * 1.03 + 50:
                raise_.append((t[0], min(sv - t[1], capr)))
    cap = events.POLL_SEC * 3

    def hours(rows):
        rows = sorted(rows)
        return sum(r[1] * min((rows[i + 1][0] - r[0]) if i + 1 < len(rows) else 30, cap) for i, r in enumerate(rows)) / 3600
    before = [(t[0], t[1]) for t in inw]
    rd = dict(raise_)
    after = sorted([(t, v + rd.get(t, 0)) for t, v in before] + fill)
    return {"_missing": missing, "day": day, "window": [w0, w1], "window_min": round((w1 - w0) / 60),
            "tracked_min": round(sum(min(b - a, cap) for a, b in zip([t[0] for t in inw], [t[0] for t in inw][1:])) / 60),
            "official_videos": [{"vid": v[0], "title": v[5][:60], "min": round((v[2] - v[1]) / 60), "peak": v[3]} for v in offv],
            "scan_readings": len(reg), "fill": len(fill), "raise": len(raise_), "off_share": round(off_share, 3),
            "peak_before": max((v for _, v in before), default=0), "peak_after": max((v for _, v in after), default=0),
            "hours_before": round(hours(before)), "hours_after": round(hours(after)),
            "channels": [{"sid": s, "name": n, "scan_peak": p, "scan_min": round(m or 0), "scan_hw": round(h or 0),
                          "tracker_peak": have.get(s, 0), "title": (ti or "")[:60]} for s, n, p, m, h, ti in tch[:40]],
            "_fill": fill, "_raise": raise_, "made": int(time.time())}


def apply_fill(key: str, day: str, tour: str) -> dict:
    a = audit_day(key, day, tour)
    if "_fill" not in a:
        return a
    sh = a["off_share"]
    with store._lock:
        c = events._db()
        c.executemany("INSERT OR IGNORE INTO ev_ticks (event, ts, total, live, official, watch, community) VALUES (?,?,?,?,?,?,0)",
                      [(key, int(t), int(v), 1, int(round(v * sh)), int(v - round(v * sh))) for t, v in a["_fill"]])
        c.executemany("UPDATE ev_ticks SET total=total+?, watch=watch+? WHERE event=? AND ts=?",
                      [(int(d), int(d), key, int(t)) for t, d in a["_raise"]])
        tot = sum(m[2] for m in a["_missing"]) or 1
        ev = events.get(key)
        for sid, name, pk, title in a["_missing"]:
            if sid.startswith("yt:"):
                r = c.execute("SELECT vid FROM sc_vstreams WHERE sid=? AND last_ts>=? AND first_ts<=? ORDER BY peak DESC LIMIT 1",
                              (sid, a["window"][0], a["window"][1])).fetchone()
                vid, cid = (r[0] if r else None), sid[3:]
            else:
                vid = cid = sid
            if not vid:
                continue
            last, rows = 0, []
            for t, d in a["_raise"]:
                if t - last >= 30:
                    last = t
                    v = int(round(d * pk / tot))
                    if v > 0:
                        rows.append((key, int(t), vid, v))
            if not rows:
                continue
            c.executemany("INSERT INTO ev_samples (event, ts, vid, viewers) VALUES (?,?,?,?)", rows)
            top = max(rows, key=lambda z: z[3])
            kind = events.kind_of(ev, {"vid": vid, "channel": name, "channel_id": cid, "title": title or ""}) if ev else "watch party"
            c.execute("""INSERT INTO ev_streams (event, vid, channel, channel_id, title, kind, first_seen, last_seen, peak, peak_at)
                         VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(event, vid) DO UPDATE SET
                         first_seen=MIN(ev_streams.first_seen, excluded.first_seen), last_seen=MAX(ev_streams.last_seen, excluded.last_seen),
                         peak=MAX(ev_streams.peak, excluded.peak),
                         peak_at=CASE WHEN excluded.peak > ev_streams.peak THEN excluded.peak_at ELSE ev_streams.peak_at END""",
                      (key, vid, name, cid, title or "", kind if kind != "official" else "watch party", rows[0][1], rows[-1][1], top[3], top[1]))
        c.commit()
    out = {k: v for k, v in a.items() if not k.startswith("_")}
    out["applied"] = int(time.time())
    store.kv_set(f"fill_done:{key}:{day}", out)
    _forget(key)
    store.kv_set(f"export_tick:{key}", 0)
    print(f"{key} {day} filled: {a['fill']} readings added, {a['raise']} raised, hours {a['hours_before']} -> "
          f"{a['hours_after']}, peak {a['peak_before']} -> {a['peak_after']}", flush=True)
    return out


def spread_added(key: str, day: str) -> int:
    """Streams added from the scan's readings (every few minutes) get a reading at every 30-second step between them,
    in a straight line, so their own hours watched add up the way the totals do (s8ul_sid showed 128 hours)."""
    done = store.kv_get(_done_flag(key, day)) or {}
    flag = f"spread_done:{key}:{day}"
    if not done or store.kv_get(flag):
        return 0
    w0, w1 = done.get("window") or [0, 0]
    sids = [x["sid"] for x in done.get("added") or []]
    n = 0
    with store._lock:
        c = events._db()
        grid = [r[0] for r in c.execute("SELECT DISTINCT ts FROM ev_samples WHERE event=? AND ts BETWEEN ? AND ? ORDER BY ts",
                                        (key, w0 - 300, w1 + 300))]
        for sid in sids:
            vid = sid if not sid.startswith("yt:") else None
            if vid is None:
                r = c.execute("SELECT vid FROM ev_streams WHERE event=? AND channel_id=? ORDER BY peak DESC LIMIT 1",
                              (key, sid[3:])).fetchone()
                vid = r[0] if r else None
            if not vid:
                continue
            pts = c.execute("SELECT ts, viewers FROM ev_samples WHERE event=? AND vid=? AND ts BETWEEN ? AND ? AND viewers>0 "
                            "ORDER BY ts", (key, vid, w0 - 600, w1 + 600)).fetchall()
            if len(pts) < 2:
                continue
            xs = [p[0] for p in pts]
            have = set(xs)
            add = []
            for t in grid:
                if t in have or t < xs[0] or t > xs[-1]:
                    continue
                v = _value(pts, xs, t)
                if v > 0:
                    add.append((key, t, vid, v))
            c.executemany("INSERT INTO ev_samples (event, ts, vid, viewers) VALUES (?,?,?,?)", add)
            n += len(add)
        c.commit()
    store.kv_set(flag, {"added": n, "ts": int(time.time())})
    _forget(key)
    return n


def audit_status() -> dict:
    out = {}
    for key, (tour, days) in AUDIT.items():
        out[key] = [store.kv_get(f"fill_done:{key}:{d}") or store.kv_get(f"fill_plan:{key}:{d}") for d in days]
    return out


def run_audit():
    for key, (tour, days) in AUDIT.items():
        if not events.get(key):
            continue
        for d in [d for k, d, _ in JOBS if k == key]:
            try:
                spread_added(key, d)
            except Exception as e:
                print(f"Spread {key} {d}: {str(e)[:150]}")
        fixes = events.live_list(key).get("fix") or []
        for d in days:
            if store.kv_get(f"fill_done:{key}:{d}"):
                continue
            try:
                if f"fill-{d}" in fixes:
                    apply_fill(key, d, tour)
                elif time.time() - ((store.kv_get(f"fill_plan:{key}:{d}") or {}).get("made") or 0) > REPLAN:
                    a = audit_day(key, d, tour)
                    store.kv_set(f"fill_plan:{key}:{d}", {**{k: v for k, v in a.items() if not k.startswith("_")}, "made": int(time.time())})
            except Exception as e:
                store.kv_set(f"fill_plan:{key}:{d}", {"day": d, "error": str(e)[:200], "made": int(time.time())})


# ---------- a stream the owner confirmed, from the scan's day totals only (owner, 1 Dec: s8ul_sid's PUBG:
# Battlegrounds stream on 12 Nov, PIC Day 1, was a watch party) ----------
# Day 1 was recorded from the scan's 2-minute readings of KRAFTON INDIA ESPORTS only, and the scan's readings of
# the other channels are gone (kept 3 days). What's kept is the channel's day total: peak and when, minutes live,
# hours watched (sc_daily). The peak goes on the event's reading at that moment (the scan read both in the same
# round); the rest of its hours go evenly over its minutes, centred on the peak and inside the broadcast, never
# above the day's real highest (so no made-up peak). The stream gets the same readings, so it is on the lists.
AGG = [("pic", "2026-11-12", "kick:s8ul_sid", "PUBG: Battlegrounds")]


def add_day_stream(key: str, day: str, sid: str, game: str) -> dict:
    flag = f"agg_done:{key}:{day}:{sid}"
    if store.kv_get(flag) or not events.get(key):
        return {}
    from tracker import scene
    d0, d1 = _day_bounds(day)
    with store.reading():
        r = scene._db().execute("SELECT peak, peak_at, mins, hw FROM sc_daily WHERE day=? AND sid=? AND game=?", (day, sid, game)).fetchone()
        nm = scene._db().execute("SELECT name FROM sc_channels WHERE sid=?", (sid,)).fetchone()
        ticks = [list(t) for t in events._db().execute("SELECT ts, total, watch FROM ev_ticks WHERE event=? AND ts>=? AND ts<? ORDER BY ts",
                                                       (key, d0, d1)).fetchall()]
    if not r or not ticks or not r[0]:
        out = {"note": "no day total or no readings", "ts": int(time.time())}
        store.kv_set(flag, out)
        return out
    peak, pat, mins, hw = int(r[0]), int(r[1] or 0), float(r[2] or 0), float(r[3] or 0)
    cap_dt = events.POLL_SEC * 3
    near = min(ticks, key=lambda t: abs(t[0] - pat))
    real = near[1] + peak if abs(near[0] - pat) <= 180 else 0
    top = max(max(t[1] for t in ticks), real)
    half = mins * 30
    s0 = max(ticks[0][0], pat - half)
    s1 = min(ticks[-1][0], s0 + mins * 60)
    s0 = max(ticks[0][0], s1 - mins * 60)
    inside = [i for i, t in enumerate(ticks) if s0 <= t[0] <= s1]
    dt = {i: min((ticks[i + 1][0] - ticks[i][0]) if i + 1 < len(ticks) else 30, cap_dt) for i in inside}
    pk_i = ticks.index(near) if real else None
    rest_h = sum(d for i, d in dt.items() if i != pk_i) / 3600
    avg = max(0.0, (hw - (peak * dt.get(pk_i, 0) / 3600 if pk_i is not None else 0)) / rest_h) if rest_h else 0
    vid = sid if not sid.startswith("yt:") else None
    upd, smp = [], []
    for i in inside:
        add = peak if i == pk_i else min(avg, peak)
        new = min(ticks[i][1] + add, top)
        a2 = int(round(new - ticks[i][1]))
        if a2 > 0:
            upd.append((a2, a2, key, ticks[i][0]))
            if vid:
                smp.append((key, ticks[i][0], vid, a2))
    with store._lock:
        c = events._db()
        c.executemany("UPDATE ev_ticks SET total=total+?, watch=watch+? WHERE event=? AND ts=?", upd)
        if smp:
            c.executemany("INSERT INTO ev_samples (event, ts, vid, viewers) VALUES (?,?,?,?)", smp)
            b = max(smp, key=lambda z: z[3])
            c.execute("""INSERT INTO ev_streams (event, vid, channel, channel_id, title, kind, first_seen, last_seen, peak, peak_at)
                         VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(event, vid) DO UPDATE SET
                         first_seen=MIN(ev_streams.first_seen, excluded.first_seen), last_seen=MAX(ev_streams.last_seen, excluded.last_seen),
                         peak=MAX(ev_streams.peak, excluded.peak),
                         peak_at=CASE WHEN excluded.peak > ev_streams.peak THEN excluded.peak_at ELSE ev_streams.peak_at END""",
                      (key, vid, (nm[0] if nm else sid.split(":", 1)[1]), sid, "", "watch party", smp[0][1], smp[-1][1], b[3], b[1]))
        c.commit()
    out = {"sid": sid, "day": day, "scan_peak": peak, "scan_hw": round(hw), "scan_min": round(mins), "readings": len(upd),
           "day_peak_before": max(t[1] for t in ticks), "day_peak_after": top, "ts": int(time.time())}
    store.kv_set(flag, out)
    _forget(key)
    store.kv_set(f"export_tick:{key}", 0)
    print(f"{key} {day}: {sid} added from the scan's day total, peak {peak}, {round(hw)} h", flush=True)
    return out
