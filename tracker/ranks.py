"""Channel ranks: where a channel stands among every channel this site tracks on its platform, worldwide, in its
country and in its category. Recomputed every 30 minutes in the background (one pass over the latest daily
snapshot of each channel), so pages read them instantly.

Metrics
    size     subscribers (YouTube) / followers (Twitch, Kick): the latest daily snapshot
    views    YouTube: total channel views (lifetime)
    vday     YouTube: channel views gained in the last day; Twitch / Kick: followers gained
    v7       the same over 7 days
    growth   the same over 30 days
    live     hours watched live in the last 30 days (recorded by this site)
Country: YouTube's channel country, or India for channels detected as Indian. Category: YouTube's own category
(Gaming, People & Blogs, Music ...) for YouTube channels, the section of their most-streamed game for Twitch / Kick.
"""
import os
import pickle
import re
import threading
import time
from datetime import datetime, timedelta

from tracker import overrides, events, store

_R = {"at": 0, "rank": {}, "tot": {}, "rows": {}}
_lock = threading.Lock()
_YT_FROM_SEC = {"gaming": "Gaming", "esports": "Gaming", "news": "News & Politics", "music": "Music", "sports": "Sports",
                "irl": "People & Blogs", "just-chatting": "People & Blogs", "devotional": "People & Blogs", "podcasts": "Entertainment"}
RATE_METRICS = ("eng", "likes")          # rates rank only channels big enough for them to mean something
RATE_MIN_SUBS = int(os.getenv("RATE_MIN_SUBS", "10000"))
METRICS = ("size", "views", "vday", "v7", "growth", "live", "eng", "likes", "medv")
# Any metric over any period: <base>_<period>. Bases: views (YouTube views gained; "all" = lifetime total), subs
# (subscribers / followers gained; "all" = current count), live (hours watched live, recorded by this site), and from
# the channel's posts in the period (deep.period_metrics): eng, likes, medv. Gains can only start at the channel's
# first daily reading: a period longer than that history shows the change since then (top() reports "history_from").
PERIODS = ("24h", "3d", "7d", "30d", "3m", "6m", "ytd", "1y", "all")
PERIOD_DAYS = {"24h": 1, "3d": 3, "7d": 7, "30d": 30, "3m": 90, "6m": 180, "1y": 365}
BASES = ("views", "subs", "live", "peak", "avg", "eng", "likes", "medv")
PMETRICS = tuple(f"{b}_{p}" for b in BASES for p in PERIODS)
GAIN_BASES = ("views", "subs")


def period_start(p: str):
    today = datetime.now(events.REPORT_TZ).date()
    if p == "ytd":
        return today.replace(month=1, day=1)
    if p == "all":
        return None
    return today - timedelta(days=PERIOD_DAYS[p])


TW_PLAIN_MAX_AVG = int(os.getenv("TW_PLAIN_MAX_AVG", "50"))


def _not_affiliate_bot(avg) -> bool:
    """Owner, 29 Nov: "twitch is still kinda sus ... some looks like bot or fake". Twitch follower counts need the
    owner's connected login, so the follower test can't run there. Twitch makes anyone with 50 followers and 3
    average viewers over a week an affiliate; a channel averaging 50+ viewers over 30 days that still isn't one is
    viewbotted, a restream or brand new: not ranked until it is an affiliate."""
    return (avg or 0) >= TW_PLAIN_MAX_AVG


def _viewbot(followers: int, peak, avg) -> bool:
    """Live viewers that a channel's followers can't explain: a peak above its follower count, or an average above a
    quarter of it. Real channels average about 1-5% of their followers (24 Nov, checked on twitch.tv: Rachitroo_1 121K
    followers / 2,476 avg; pepewwwpew 124 followers / 454 avg). Tiny streams (avg < 30, peak < 50) are left alone."""
    return bool((peak or 0) >= 50 and peak > PEAK_X * followers) or bool((avg or 0) >= 30 and avg > 0.25 * followers)


# a peak may reach twice the followers: one big event pulls viewers who don't follow (20 Dec: Kaashvi / kaashplays on
# Kick, 2,74,826 followers, 4,16,917 at the Bigg Boss 20 finale watch party, dropped from every ranking). Viewbotted
# channels still fail the average test (their every stream is inflated, so the average is too).
PEAK_X = 2


VOUCH_X = 50                # YouTube: views gained in 30 days per viewer at the 30-day peak that prove a real audience
VOUCH_MIN = 500000


def _views_vouch(gained, peak) -> bool:
    """A YouTube channel whose channel views grew 50x its 30-day live peak (and 500K+) has a real audience, whatever
    its subscriber count: event broadcasters pull viewers who never subscribe (owner, 14 Dec: JioBLAST, Gully Wars,
    43,063 peak on 24.2K subscribers, 3.7M views gained in 30 days, was missing from the peak charts). A viewbotted
    stream adds about one view per bot per stream, nowhere near 50x."""
    return bool(peak and gained and gained >= VOUCH_MIN and gained >= VOUCH_X * peak)


def _gain_ok(a, m, b, cap=.25) -> bool:
    """A followers / subscribers gain from reading a to reading b. Within `cap` of the count, or more when a reading
    between them confirms steady growth: m between a and b, neither half over 80% of the whole. A misread start or end
    puts nearly all the gain in one half. (Owner, 1 Dec: Neyoo 158K -> 221K in November, +39%, read every day, was
    dropped as a misread by the plain 25% cap; so were Jonathan, Skyesports and FocusedIndian.)"""
    d = b - a
    if abs(d) <= cap * max(b, 1000):
        return True
    return m is not None and d > 0 and a < m < b and m - a <= .8 * d and b - m <= .8 * d


def _tuples(c, sql, args=()):
    """Plain tuples (not sqlite3.Row objects) for reads of millions of rows: about twice as fast to go through."""
    cur = c.cursor()
    cur.row_factory = None
    return cur.execute(sql, args)


# Shorts-feed lives (owner, 6 Dec): vertical "lives" YouTube pushes into the Shorts feed count every swipe as a view,
# so their views can't be compared with real streams. Marked SHORTS LIVE and left out of the views lists; peak and
# hours stay.
SHORTS_RX = re.compile(r"#\s*(yt|youtube)?shorts?\b|#?shorts?\s*(feed|live)\b|#shortfeed|vertical\s*live|\bshorts\s+live", re.I)


FEED_PER_HOUR = 120      # a live's views per peak viewer per hour streamed at or above this: Shorts-feed swipes.
FEED_MIN_VIEWS = 50000   # Calibrated 6 Dec on 329 Indian channels: real gaming streams 4-23/h (MortaL 21, Snax 6,
                         # RakaZone 9), Shorts-feed lives 150-380/h (ARCANE 157, PAJI 254, ADITYAISLIVE 272). News
                         # channels reach 40-200/h from replays, so this test only applies to Gaming channels.


def feed_tagged(title, short) -> bool:
    return bool(short or SHORTS_RX.search(title or ""))


def feed_ratio(views, peak, mins) -> bool:
    return bool(FEED_PER_HOUR and peak and views and mins and views >= FEED_MIN_VIEWS
                and views >= FEED_PER_HOUR * peak * max(mins / 60, .5))


def feed_live(title, short, views, peak, mins=None) -> bool:
    """One YouTube live that ran in the Shorts feed: marked as a Short, tagged so, or far more views per hour than its
    viewers explain (that last test only counts for Gaming channels: see FEED_PER_HOUR)."""
    return feed_tagged(title, short) or feed_ratio(views, peak, mins)


def _shorts_live(c, now: float, pdays: dict = None):
    """YouTube channels whose lives in the last 30 days were mostly Shorts-feed ones (2+ of them, half or more); a
    channel with no recorded live video goes by its last live title. Returns (by tags, by tags or views per hour):
    the second set counts for Gaming channels only."""
    cut = int(now) - 30 * 86400
    pk = {v: (p, (b - a) / 60 if a and b else None) for v, p, a, b in
          _tuples(c, "SELECT vid, peak, first_ts, last_ts FROM sc_vstreams WHERE first_ts>=?", (cut - 86400,))}
    n, k, kr = {}, {}, {}
    last = {}                                 # each channel's 12 latest lives (older ones often have no view count yet)
    for vid, sid, ts, title, short, views in _tuples(c, "SELECT vid, sid, ts, title, short, views FROM yt_videos WHERE live=1 AND ts>=?", (cut,)):
        last.setdefault(sid, []).append((ts, vid, title, short, views))
    pdays = pdays or {}
    for sid, L in last.items():
        L = sorted(L, reverse=True)[:12]
        dv = {}                               # lives not followed one by one: the day's views against the day's
        for ts, vid, *_ , views in L:          # peak and minutes live (owner, 6 Dec: PAJI IS LIVE)
            d = datetime.fromtimestamp(ts, events.REPORT_TZ).strftime("%Y-%m-%d")
            dv[d] = dv.get(d, 0) + (views or 0)
        for ts, vid, title, short, views in L:
            n[sid] = n.get(sid, 0) + 1
            p, m = pk.get(vid) or (None, None)
            if not p:
                d = datetime.fromtimestamp(ts, events.REPORT_TZ).strftime("%Y-%m-%d")
                g = (pdays.get(d) or {}).get(sid) or {}
                p, m, views = max((x[1] or 0 for x in g.values()), default=0), sum(x[2] or 0 for x in g.values()), dv.get(d)
            t = feed_tagged(title, short)
            if t:
                k[sid] = k.get(sid, 0) + 1
            if t or feed_ratio(views, p, m):
                kr[sid] = kr.get(sid, 0) + 1
    tag = {sid for sid, m in n.items() if k.get(sid, 0) >= max(2, .5 * m)}
    ratio = {sid for sid, m in n.items() if kr.get(sid, 0) >= max(2, .5 * m)}
    for sid, title in _tuples(c, "SELECT sid, title FROM sc_channels WHERE platform='youtube' AND last_live>=?", (cut,)):
        if sid not in n and SHORTS_RX.search(title or ""):
            tag.add(sid)
            ratio.add(sid)
    return tag, ratio


def _rows():
    from tracker import scene, ytextra
    today = datetime.now(events.REPORT_TZ).date()
    d30 = (today - timedelta(days=30)).strftime("%Y-%m-%d")
    with store.reading():
        c = scene._db()
        ytextra._db()
        # One straight read of sc_chstats: each channel's latest reading and its first reading since each period start.
        # (Seven GROUP BY queries each walked the whole (sid, day) index: 2+ minutes apiece on 23 Nov.)
        starts = {p: period_start(p).strftime("%Y-%m-%d") for p in PERIODS if p not in ("24h", "all")}
        d7 = (today - timedelta(days=7)).strftime("%Y-%m-%d")
        mids = {}                       # each period's middle: the first reading after it confirms a big gain
        for p, d in starts.items():
            a = datetime.strptime(d, "%Y-%m-%d").date()
            mids[p] = (a + (today - a) / 2).strftime("%Y-%m-%d")
        keys = sorted(set(starts.values()) | {d30, d7} | set(mids.values()))
        lo = keys[0]
        latest, firstd = {}, {k: {} for k in keys}
        pme = today.replace(day=1) - timedelta(days=1)                 # last calendar month (the date view's month)
        pm0, pm1 = pme.replace(day=1).strftime("%Y-%m-%d"), pme.strftime("%Y-%m-%d")
        pa0, pa1 = pm0, (pme.replace(day=1) + timedelta(days=3)).strftime("%Y-%m-%d")       # its first reading: 1st-4th
        pb0, pb1 = (pme + timedelta(days=1)).strftime("%Y-%m-%d"), (pme + timedelta(days=4)).strftime("%Y-%m-%d")
        mA, mB, mL, mM = {}, {}, {}, {}         # first reading in the month, first after it, last inside it, mid-month
        pmid = pme.replace(day=15).strftime("%Y-%m-%d")
        for sid, day, subs, views in _tuples(c, "SELECT sid, day, subs, views FROM sc_chstats NOT INDEXED"):
            L = latest.get(sid)
            if L is None or day > L[2]:
                latest[sid] = (subs, views, day)
            if pa0 <= day <= pa1 and (sid not in mA or day < mA[sid][2]):
                mA[sid] = (subs, views, day)
            elif pb0 <= day <= pb1 and (sid not in mB or day < mB[sid][2]):
                mB[sid] = (subs, views, day)
            if pm0 <= day <= pm1 and (sid not in mL or day > mL[sid][2]):
                mL[sid] = (subs, views, day)
            if pmid <= day <= pm1 and (sid not in mM or day < mM[sid][2]):
                mM[sid] = (subs, views, day)
            if day < lo:
                continue
            for k in keys:                    # sorted: the first key after this day ends it
                if day < k:
                    break
                f = firstd[k].get(sid)
                if f is None or day < f[2]:
                    firstd[k][sid] = (subs, views, day)
        latest_day = {sid: v[2] for sid, v in latest.items()}
        latest = {sid: (v[0], v[1]) for sid, v in latest.items()}
        old, old7 = firstd[d30], firstd[d7]
        firsts = {p: firstd[d] for p, d in starts.items()}
        middle = {p: firstd[d] for p, d in mids.items()}
        pcols = [p for p in PERIODS if p != "all"]
        pstarts = [(period_start(p) if p != "24h" else today - timedelta(days=1)).strftime("%Y-%m-%d") for p in pcols]
        # One straight read of sc_daily (rows that reached 10 viewers; the rest can't rank), summed here. Three GROUP BY
        # queries walked the (sid, day) index row by row through millions of 1-viewer rows: 22 Nov the rankings job sat
        # on the first one for 20+ minutes on every run and the rankings stayed 57 hours old.
        hw, top_game, acc = {}, {}, {}
        tg = {}
        pmo = {}                              # last calendar month, for the date view (monthly recaps): same pass
        pdays, dkeep = {}, (today - timedelta(days=DAYS_KEPT)).strftime("%Y-%m-%d")   # each recent day, for any dates
        _in = __import__("sys").intern
        for sid, day, game, h, pk, mn in _tuples(c, "SELECT sid, day, game, hw, peak, mins FROM sc_daily WHERE peak >= 10"):
            # A peak only counts from a real stream: 10+ minutes live, and not 8x+ the day's own average (24 Nov:
            # sazof36 '17,184' on a day it averaged 1,924; biggbosstelugulives one 6-minute reading). A long stream
            # with a short big final can reach 5-6x its average, so the line is 8x.
            if (mn is not None and mn < 10) or (h and mn and mn >= 30 and pk > 8 * h * 60 / mn):
                pk = None
            a = acc.get(sid)
            if a is None:
                a = acc[sid] = [[None, None, None] for _ in range(len(pcols) + 1)]
            for i in range(len(pcols) + 1):
                if i < len(pcols) and day < pstarts[i]:
                    continue
                x = a[i]
                if h is not None:
                    x[0] = (x[0] or 0) + h
                if pk is not None and (x[1] is None or pk > x[1]):
                    x[1] = pk
                if mn is not None:
                    x[2] = (x[2] or 0) + mn
            if day >= d30 and h:
                hw[sid] = hw.get(sid, 0) + h
                tg[(sid, game)] = tg.get((sid, game), 0) + h
            if pm0 <= day <= pm1:
                _range_add(pmo, sid, game, h, pk, mn)
            if day >= dkeep:                  # _range_base's peak rule: no minutes, no peak
                _range_add(pdays.setdefault(day, {}), _in(sid), _in(game) if isinstance(game, str) else game, h,
                           None if mn is None else pk, mn)
        _PM["v"] = ((pm0, pm1), time.time(), pmo)
        _save_days(dkeep, today.strftime("%Y-%m-%d"), pdays)
        try:
            shorts, shorts_g = _shorts_live(c, time.time(), pdays)
        except Exception as e:
            print(f"Shorts lives: {str(e)[:100]}")
            shorts, shorts_g = set(), set()
        hwp, pkp, avp = {}, {}, {}           # per period: hours watched, peak live viewers, average live viewers
        for sid, a in acc.items():
            for i, p in enumerate(pcols + ["all"]):
                h, pk, mn = a[i]
                hwp.setdefault(sid, {})[p] = h
                pkp.setdefault(sid, {})[p] = pk
                avp.setdefault(sid, {})[p] = round(h * 60 / mn) if h and mn else None
        for (sid, g), h in tg.items():
            if sid not in top_game or h > top_game[sid][1]:
                top_game[sid] = (g, h)
        first_day = c.execute("SELECT MIN(day) FROM sc_chstats").fetchone()[0]
        daily_from = c.execute("SELECT MIN(day) FROM sc_daily").fetchone()[0]    # off the (day, sid, game) key: instant
        bad, drop = set(), {}
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='ch_profile'").fetchone():
            cols = [r[1] for r in c.execute("PRAGMA table_info(ch_profile)")]
            if "followers" in cols:
                bt_col = "btype" if "btype" in cols else "NULL"
                for sid, f, gone, bt in _tuples(c, f"SELECT sid, followers, COALESCE(gone,0), {bt_col} FROM ch_profile"):
                    if gone:
                        bad.add(sid)          # Twitch no longer has it: banned or deleted
                    elif f is not None and not overrides.real(sid) and _viewbot(f, (pkp.get(sid) or {}).get("30d"), (avp.get(sid) or {}).get("30d")):
                        bad.add(sid)
                        drop[sid] = ("followers", f)
                    elif bt == "" and sid.startswith("twitch:") and _not_affiliate_bot((avp.get(sid) or {}).get("30d")) \
                            and sid not in overrides.india():
                        bad.add(sid)          # not even a Twitch affiliate, yet a big audience (see _not_affiliate_bot)
        chans = {r["sid"]: dict(r) for r in c.execute(
            "SELECT sid, platform, name, logo, url, country, COALESCE(india,0) india, game, topic, ytcat FROM sc_channels")}
    day1 = ytextra._latest_gains()
    per = {}                                          # (sid, period) -> (eng, likes, medv) from deep.period_metrics
    try:
        from tracker import deep
        with store.reading():
            for sid, pp, e, lk, mv in deep._db().execute("SELECT sid, period, eng_rate, like_rate, med_views FROM ch_period"):
                per[(sid, pp)] = (e, lk, mv)
    except Exception as ex:
        print(f"Ranks periods: {str(ex)[:80]}")
    eng = {}                                          # this site's medians from the channel's recent posts (deep.py)
    try:
        from tracker import deep
        with store.reading():
            for sid, fmt, e, lk, mv, n in deep._db().execute(
                    "SELECT sid, fmt, eng_rate, like_rate, med_views, n FROM ch_metrics WHERE fmt IN ('long','short')"):
                if sid not in eng or (fmt == "long" and n >= 5):
                    eng[sid] = (e, lk, mv)
    except Exception as ex:
        print(f"Ranks engagement: {str(ex)[:80]}")
    mvod, meng = {}, {}                      # the month: Kick / Twitch VOD views; YouTube posts' medians
    vod = {}                                 # Kick / Twitch: total views of past broadcasts per period (their VOD lists)
    try:
        with store.reading():
            c = ytextra._db()
            for p in PERIODS:
                d0 = period_start(p)
                t0 = 0 if p == "all" else time.time() - 86400 if p == "24h" else \
                    datetime(d0.year, d0.month, d0.day, tzinfo=events.REPORT_TZ).timestamp()
                for sid, v in c.execute("""SELECT v.sid, SUM(v.views) FROM yt_videos v JOIN sc_channels c ON c.sid=v.sid
                                           WHERE c.platform IN ('kick','twitch') AND v.ts>=? AND v.views IS NOT NULL
                                           GROUP BY v.sid""", (t0,)):
                    vod.setdefault(sid, {})[p] = v
            m0 = datetime.strptime(pm0, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp()
            m1 = datetime.strptime(pb0, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp()
            for sid, v in c.execute("""SELECT v.sid, SUM(v.views) FROM yt_videos v JOIN sc_channels c ON c.sid=v.sid
                                       WHERE c.platform IN ('kick','twitch') AND v.ts>=? AND v.ts<? AND v.views IS NOT NULL
                                       GROUP BY v.sid""", (m0, m1)):
                mvod[sid] = v
            byv = {}                          # the month's posts: engagement, like rate, typical views (as deep.py)
            for r in c.execute("""SELECT sid, views, likes, comments, COALESCE(short,0), COALESCE(live,0) FROM yt_videos
                                  WHERE ts>=? AND ts<? AND views>0 AND sid LIKE 'yt:%'""", (m0, m1)):
                byv.setdefault(r[0], []).append(r)
            md = lambda xs: (sorted(xs)[len(xs) // 2] if len(xs) % 2 else sum(sorted(xs)[len(xs) // 2 - 1:len(xs) // 2 + 1]) / 2) if xs else None
            for sid, L_ in byv.items():
                use = [r for r in L_ if not r[4] and not r[5]]
                if len(use) < 3:
                    use = [r for r in L_ if r[4]]
                if len(use) >= 3:
                    meng[sid] = (md([((r[2] or 0) + (r[3] or 0)) / r[1] for r in use if r[2] is not None]),
                                 md([r[2] / r[1] for r in use if r[2] is not None]), md([r[1] for r in use]))
    except Exception as ex:
        print(f"Ranks VOD views: {str(ex)[:80]}")
    rows = []
    ov_no, ov_yes = overrides.not_india(), overrides.india()
    for sid, ch in chans.items():
        L, O, O7 = latest.get(sid), old.get(sid), old7.get(sid)
        size = L[0] if L else None
        k = 1 if ch["platform"] == "youtube" else 0          # YouTube: views; Twitch / Kick: followers

        def gain(A):
            if not (L and A and L[k] is not None and A[k] is not None) or L[k] - A[k] < 0:
                return None
            return L[k] - A[k] if k == 0 or L[k] - A[k] <= .25 * max(L[k], 1) else None    # skip misread snapshots
        growth, v7 = gain(O), gain(O7)
        g1 = day1.get(sid)
        vday = g1[0 if k else 1] if g1 else None
        views = L[1] if k and L else None
        live = hw.get(sid) or 0
        if size is None and not live:
            continue
        top = (pkp.get(sid) or {}).get("all") or 0
        if sid in bad or overrides.blocked(sid):
            continue                          # banned / deleted, viewbots, or blocked by the daily review
        if ch["platform"] == "youtube" and size and not overrides.real(sid) \
                and not _views_vouch(L[1] - O[1] if L and O and L[1] is not None and O[1] is not None else None,
                                     (pkp.get(sid) or {}).get("30d")) and _viewbot(size, (pkp.get(sid) or {}).get("30d"), (avp.get(sid) or {}).get("30d")):
            drop[sid] = ("subscribers", size)
            continue                          # YouTube viewbots: more watching than subscribers can explain (25 Nov)
        if top < 10:                          # never streamed live to 10+ viewers on our records: not ranked. The
                                              # rankings are of streamers only (owner, 23 Nov: Short Malouniya, an
                                              # uploader with no live streams, was #2 in India's YouTube Gaming).
            continue                          # (22 Nov: the GTA 6 sweep added every 1-viewer channel; ranking them all
                                              # took hours per metric, and the rankings stopped updating for 2 days)
        ct = scene.country_of(ch["country"]) or (scene.country_of("IN") if ch["india"] else None)
        if sid in ov_no and ct and ct[0] == "IN":
            ct = None                         # the daily review / owner says not Indian: YouTube's self-set "India" loses
        elif sid in ov_yes and not ct:        # (29 Nov: UH Sports and Nepal's HORAA channels ranked in India)
            ct = scene.country_of("IN")
        g = (top_game.get(sid) or (ch["game"], 0))[0] or ""
        g = "" if g == "Other" else g                 # "Other" is not a game: no rank for it
        sec = scene.section_of(g) if g else ""
        if ch["platform"] == "youtube":          # YouTube's own categories only (until known: nearest one to what they stream)
            cat = next((x for x in (ch["ytcat"], ch["topic"]) if x and x != "Other"), "") or _YT_FROM_SEC.get(sec, "")
            want = _YT_FROM_SEC.get(sec, "") if live else ""
            if want:
                cat = want            # what they actually stream wins, both ways: a cricket channel tagged Gaming is
                                      # Sports, and CarryisLive (YouTube category Entertainment, streams GTA 6 / PUBG)
                                      # is Gaming (owner, 23 Nov)
        else:
            cat = scene.SECTION_NAMES.get(sec, "") if sec != "other" else ""
        pm = {}
        for p in PERIODS:
            A = firsts.get(p, {}).get(sid) if p not in ("24h", "all") else None

            M = middle.get(p, {}).get(sid) if A else None

            def dg(i, A=A, M=M):
                if not (L and A) or L[i] is None or A[i] is None:
                    return None
                d = L[i] - A[i]
                if i == 1:                   # views gained: needs a real starting count, and a channel can't gain more
                    return d if A[1] > 0 and 0 <= d <= .6 * L[1] else None   # than ~60% of its lifetime views in the
                                                                              # period (22 Nov: new channels showed total
                                                                              # views as "views gained", e.g. +368M of 368M)
                m_ = M[i] if M and A[2] < M[2] < (latest_day.get(sid) or "") else None
                return d if _gain_ok(A[i], m_, L[i]) else None
            if p == "24h":
                pm["views_24h"], pm["subs_24h"] = (g1[0], g1[1]) if g1 else (None, None)
            elif p == "all":
                pm["views_all"], pm["subs_all"] = (L[1], L[0]) if L else (None, None)
            else:
                pm["views_" + p], pm["subs_" + p] = dg(1), dg(0)
            if ch["platform"] != "youtube":          # Kick / Twitch: views of the past broadcasts streamed in the period
                pm["views_" + p] = (vod.get(sid) or {}).get(p)
            h = (hwp.get(sid) or {}).get(p)
            pm["peak_" + p] = (pkp.get(sid) or {}).get(p) or None
            real = pm["peak_" + p] is not None   # a real stream in the period (10+ minutes, no lone spike): else no average
            pm["live_" + p] = round(h) if h and real else None    # or hours either (owner, 1 Dec: ismail_w averaged
            pm["avg_" + p] = ((avp.get(sid) or {}).get(p) or None) if real else None   # 636, no peak: one 6-minute reading)
            e = per.get((sid, p))
            pm["eng_" + p], pm["likes_" + p], pm["medv_" + p] = e if e else (None, None, None)
        rows.append({**pm, "sid": sid, "platform": ch["platform"], "name": ch["name"], "logo": ch["logo"], "url": ch["url"],
                     "country": ct[0] if ct else "", "country_name": ct[2] if ct else "", "category": overrides.category(sid) or cat or "", "game": g,
                     "size": size, "views": views, "vday": vday, "v7": v7, "growth": growth, "live": round(live),
                     "eng": (eng.get(sid) or (None,))[0], "likes": (eng.get(sid) or (None, None))[1],
                     "medv": (eng.get(sid) or (None, None, None))[2], "shorts_live": sid in shorts or (sid in shorts_g and (overrides.category(sid) or cat) == "Gaming")})
    # the month's other numbers (owner, 1 Dec: "in the month view why is there no views, avg views ..."): views and
    # subscribers / followers gained (the readings at the month's start and end, same checks as the periods), Kick /
    # Twitch past stream views, and the month's posts' engagement, like rate and typical views
    mx = {}
    for sid, A in mA.items():
        B = mB.get(sid) or mL.get(sid)
        if not B or B[2] <= A[2]:
            continue
        o = {}
        M = mM.get(sid)
        if A[0] is not None and B[0] is not None and \
                _gain_ok(A[0], M[0] if M and M[0] is not None and A[2] < M[2] < B[2] else None, B[0]):
            o["subs"] = B[0] - A[0]
        if A[1] and B[1] is not None and 0 <= B[1] - A[1] <= .6 * B[1]:
            o["views"] = B[1] - A[1]
        if o:
            mx[sid] = o
    for sid, v in mvod.items():
        mx.setdefault(sid, {})["views"] = v
    for sid, (e, lk, mv) in meng.items():
        mx.setdefault(sid, {}).update(eng=e, likes=lk, medv=mv)
    _PM["x"] = ((pm0, pm1), mx)
    # Channels the follower viewbot test left out (owner, 14 Dec: JioBLAST missing from the peak charts; "have you
    # missed many other channels as well?"): listed for the owner on /api/dropped, so real ones go in overrides "real".
    _R["dropped"] = sorted(({"sid": sid, "name": (chans.get(sid) or {}).get("name"), "platform": (chans.get(sid) or {}).get("platform"),
                             "country": (chans.get(sid) or {}).get("country"), "india": (chans.get(sid) or {}).get("india"),
                             "test": t, "count": n, "peak_30d": (pkp.get(sid) or {}).get("30d"),
                             "avg_30d": (avp.get(sid) or {}).get("30d"), "peak_all": (pkp.get(sid) or {}).get("all")}
                            for sid, (t, n) in drop.items() if sid in chans and not overrides.blocked(sid)),
                           key=lambda r: -(r["peak_30d"] or 0))
    _R["first_day"] = first_day
    _R["daily_from"] = daily_from               # the first day of daily viewer numbers (the Ask box: 'tracking began')
    return rows


STATUS = {}


# On the server the job runs in its own Python process (track.py sets this): inside the tracker it shared one CPU core
# (Python's GIL) with ~100 other threads, and on 23 Nov one read of channel stats took 12+ minutes there.
SEPARATE = False


def _child():
    """Entry point of the separate process: read-only work, then the result goes to the cache file."""
    from tracker import scene, ytextra, deep
    scene._SCHEMA_OK[store.DB_PATH] = True     # the tracker made the tables; the child never writes the database
    ytextra._ready = deep._ready = True
    before = os.path.getmtime(CACHE) if os.path.exists(CACHE) else 0
    n = _compute()
    if not os.path.exists(CACHE) or os.path.getmtime(CACHE) == before:
        raise SystemExit("rankings cache was not written")
    print(f"Ranks: {n} channels ranked (separate process)", flush=True)


def _compute_separate():
    import subprocess, sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-c", "from tracker import ranks; ranks._child()"], cwd=root,
                       timeout=4 * 3600, capture_output=True, text=True)
    for line in (r.stdout or "").splitlines()[-5:]:
        print(line)
    if r.returncode != 0:
        raise RuntimeError(f"rankings process failed: {(r.stderr or '').strip().splitlines()[-1:] or r.returncode}")
    if not load_cache():
        raise RuntimeError("rankings cache unreadable")
    return len(_R["rows"])


def compute():
    STATUS.update(started=time.time(), error=None)
    t0 = time.time()
    try:
        with store.protected():
            n = _compute_separate() if SEPARATE else _compute()
        STATUS.update(done=time.time(), took=round(time.time() - t0), rows=n)
        return n
    except Exception as e:
        STATUS.update(error=str(e)[:200], failed=time.time())
        raise


def _compute():
    rows = _rows()
    _clean({i: r for i, r in enumerate(rows)})
    rank, tot = {}, {}
    for m in METRICS:
        for scope in ("world", "country", "category", "game"):
            groups = {}
            for r in rows:
                if r[m] is None or (m in ("live", "views") and not r[m]) or (m in ("growth", "vday", "v7") and r[m] <= 0) \
                        or (m in RATE_METRICS and (r["size"] or 0) < RATE_MIN_SUBS):
                    continue
                key = {"world": "", "country": r["country"], "category": r["category"], "game": r["game"]}[scope]
                if scope != "world" and not key:
                    continue
                groups.setdefault((r["platform"], scope, key), []).append(r)
            for gk, L in groups.items():
                L.sort(key=lambda r: -r[m])
                tot[(m,) + gk] = len(L)
                for i, r in enumerate(L):
                    rank[(r["sid"], m, gk[1])] = i + 1
    with _lock:
        _R.update(at=time.time(), rank=rank, tot=tot, rows={r["sid"]: r for r in rows}, first_day=_R.get("first_day"),
                  dropped=_R.get("dropped") or [],
                  daily_from=_R.get("daily_from"),
                  month=_PM.get("v"), month_x=_PM.get("x"))   # last calendar month for the date view (own process)
    try:                                   # kept on disk so a restart (every update) serves rankings instantly
        tmp = CACHE + ".tmp"
        with open(tmp, "wb") as f:
            pickle.dump(dict(_R), f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, CACHE)
    except Exception as e:
        print(f"Ranks cache: {str(e)[:100]}")
    return len(rows)


CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "ranks_cache.pkl")
DAYS_KEPT = 62        # days of per-day sums kept by the rankings job (4 Dec: a week from 23 Nov read off sc_daily took
                      # 15+ minutes on the server; the rankings job reads every day anyway, in one straight pass)
_PD = {"mt": None, "v": None}
_PD_LOCK = threading.Lock()


def _days_path():
    return os.path.join(os.path.dirname(os.path.abspath(store.DB_PATH)), "ranks_days.pkl")   # beside the database


def _save_days(d0: str, d1: str, days: dict):
    try:
        DAYS = _days_path()
        tmp = DAYS + ".tmp"
        with open(tmp, "wb") as f:
            pickle.dump({"from": d0, "to": d1, "at": time.time(), "days": days}, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, DAYS)
    except Exception as e:
        print(f"Ranks days: {str(e)[:100]}")


def _days():
    """The rankings job's per-day sums ({from, to, at, days: {day: {sid: {game: (hw, peak, minutes)}}}}), or None."""
    DAYS = _days_path()
    try:
        mt = os.path.getmtime(DAYS)
    except OSError:
        return None
    if _PD["mt"] != mt:
        with _PD_LOCK:
            if _PD["mt"] != mt:
                try:
                    with open(DAYS, "rb") as f:
                        _PD["v"] = pickle.load(f)
                except Exception as e:
                    print(f"Ranks days: {str(e)[:100]}")
                    _PD["v"] = None
                _PD["mt"] = mt
    return _PD["v"]


def _clean(rows: dict) -> int:
    """Views gained can't be (nearly) the channel's lifetime views: that means the period's first reading was missing
    and the whole total was counted (22 Nov: Rajat khiladi +2.29B of 2.29B, MinevidZ +368M of 368M in 7 days).
    Cleans rankings saved by older code, so they are right the moment they load."""
    n = 0
    for r in rows.values():
        tot = r.get("views_all") or r.get("views") or 0
        for k in [k for k in r if k.startswith("views_") and k != "views_all"]:
            v = r.get(k)
            if v and r.get("platform") == "youtube" and (not tot or v > .6 * tot):
                r[k] = None
                n += 1
    return n


def load_cache() -> bool:
    try:
        with open(CACHE, "rb") as f:
            d = pickle.load(f)
        n = _clean(d.get("rows") or {})
        if n:
            print(f"Ranks cache: {n} impossible views-gained values removed")
        with _lock:                          # any age: last known rankings beat an empty page while they're recomputed
            _R.update(d)
        return True
    except Exception:
        pass
    return False


EVERY = 1800                              # seconds between runs
DAILY_AT = (0, 5)                         # and always a run at 00:05 India time, when the day's numbers roll over (owner, 23 Nov)


def _next_wait(now: float) -> float:
    """Seconds to the next run: EVERY from now, or 00:05 India time if that comes first."""
    t = datetime.fromtimestamp(now, events.REPORT_TZ)
    at = t.replace(hour=DAILY_AT[0], minute=DAILY_AT[1], second=0, microsecond=0)
    if at <= t:
        at += timedelta(days=1)
    return max(1.0, min(EVERY, at.timestamp() - now))


_WAKE = threading.Event()


def request_now():
    """Recompute the rankings now (owner tools: after marking a channel real / blocked)."""
    _WAKE.set()


def run_forever():
    load_cache()
    time.sleep(5 if _R["at"] else 20)
    while True:
        try:
            compute()
        except Exception as e:
            print(f"Ranks: {str(e)[:150]}")
        _WAKE.wait(_next_wait(time.time()))
        _WAKE.clear()


def start():
    threading.Thread(target=run_forever, daemon=True).start()


# A channel's place worldwide is its place on the Global rankings page: the same platform, measure and period, every
# country, no section filter (owner, 29 Nov: "snax ranked 30th in peak live viewership [globally] ... if im sharing
# peak live viewership from india, snax will be no.1, i want you to also show 30th entire world"; the YouTube Gaming
# filter had made him "#1 worldwide"). Top 100 shown. A place in a section or game across countries (CROSS_RANKS) stays
# off, except games only India plays (BGMI).
WORLD_RANKS = os.getenv("WORLD_RANKS", "1") == "1"
CROSS_RANKS = os.getenv("CROSS_RANKS", "") == "1"
WORLD_TOP = 100
INDIA_ONLY_GAMES = {"BGMI", "Battlegrounds Mobile India"}


def _scope_ok(scope: str, key: str) -> bool:
    return CROSS_RANKS or scope == "country" or (scope == "world" and WORLD_RANKS) or (scope == "game" and key in INDIA_ONLY_GAMES)


def for_channel(sid: str) -> list:
    """[{metric, scope, rank, of, where}] for one channel, best ranks first (see WORLD_RANKS for which scopes)."""
    with _lock:
        r = _R["rows"].get(sid)
        if not r:
            return []
        out = []
        for m in METRICS:
            for scope, key in (("world", ""), ("country", r["country"]), ("category", r["category"]), ("game", r["game"])):
                k = (sid, m, scope)
                if k in _R["rank"] and _scope_ok(scope, key):
                    where = {"world": "worldwide", "country": r["country_name"], "category": key, "game": key}[scope]
                    out.append({"metric": m, "scope": scope, "rank": _R["rank"][k],
                                "of": _R["tot"].get((m, r["platform"], scope, key), 0), "where": where})
    return out


def _keep(r, metric):
    v = r.get(metric)
    if v is None:
        return False
    base = metric.split("_")[0] if "_" in metric else metric
    if metric in ("growth", "vday", "v7") or (base in GAIN_BASES and "_" in metric and not metric.endswith("_all")):
        return v > 0
    if metric in ("live", "views") or base in ("live", "peak", "avg") or metric in ("views_all", "subs_all"):
        return bool(v)
    if metric in RATE_METRICS or base in ("eng", "likes"):
        return (r["size"] or 0) >= RATE_MIN_SUBS
    return True


def _streamed(r, metric) -> bool:
    """Kick / Twitch rows of a period list must have streamed in that period (owner, 29 Nov: "some channels have no
    live streams"): followers or past-stream views alone don't put a streamer in a week's rankings."""
    if r.get("platform") not in ("kick", "twitch"):
        return True
    per = metric.partition("_")[2]
    if not per or per == "all":
        return True
    return bool(r.get("live_" + per) or r.get("peak_" + per))


def _now_live(sid: str) -> int:
    """Watching this channel live right now (0 if not live), from the site-wide scan."""
    try:
        from tracker import scene
        x = scene._LIVE.get(sid)
        return int(x["viewers"]) if x else 0
    except Exception:
        return 0


_GS = {"at": 0, "games": []}


def _games_streamed() -> list:
    """Every game streamed in the last 30 days (for the game list), 10-minute cache."""
    if time.time() - _GS["at"] > 600:
        from tracker import scene
        d0 = (datetime.now(events.REPORT_TZ).date() - timedelta(days=30)).strftime("%Y-%m-%d")
        with store.reading():
            _GS.update(at=time.time(), games=[r[0] for r in scene._db().execute(
                "SELECT DISTINCT game FROM sc_daily WHERE day>=? AND game NOT IN ('','Other')", (d0,))])
    return _GS["games"]


_GL = {}      # game -> (ts, {sid: {metric: value}}) live numbers while streaming that game, 10-minute cache


GAME_SHARE = .25


def plays(sid: str, game: str, gv: dict = None, r: dict = None, period: str = "") -> bool:
    """Is `game` really what this channel streams? Its main game over 30 days, or a quarter or more of its hours
    watched over the last 7 or 30 days (owner, 25 Nov: channels that stream Free Fire / BGMI showed in GTA lists after
    one GTA stream; this replaces 18 Nov's 'one stream is enough')."""
    if r is None:
        r = _R["rows"].get(sid)
    if not r:
        return False
    if r.get("game") == game:
        return True
    if gv is None:
        gv = game_live(game).get(sid) or {}
    for p in dict.fromkeys([period, "7d", "30d"] if period else ["7d", "30d"]):     # the list's own period too
        tot, part = r.get("live_" + p), gv.get("live_" + p)
        if tot and part and part >= GAME_SHARE * tot:
            return True
    return False


def game_live(game: str) -> dict:
    """Peak / hours watched / average viewers of every channel WHILE STREAMING `game`, per period, from sc_daily's
    rows of that game only (its index): one stream of the game is enough to be counted (owner, 18 Nov 2026)."""
    hit = _GL.get(game)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    if hit:                                   # expired: answer with the last one, refresh once in the background
        if not _GLB.get(game):
            _GLB[game] = True
            threading.Thread(target=_gl_refresh, args=(game,), daemon=True).start()
        return hit[1]
    with _GLL.setdefault(game, threading.Lock()):  # first build: one thread builds, the others wait for it
        hit = _GL.get(game)
        if hit:
            return hit[1]
        return _gl_build(game)


_GLB, _GLL = {}, {}


def _gl_refresh(game):
    try:
        _gl_build(game)
    finally:
        _GLB[game] = False


def _gl_build(game: str) -> dict:
    from tracker import scene
    today = datetime.now(events.REPORT_TZ).date()
    pcols = [p for p in PERIODS if p != "all"]
    starts = [(period_start(p) if p != "24h" else today - timedelta(days=1)).strftime("%Y-%m-%d") for p in pcols]
    ok = "COALESCE(mins,0)>=10 AND NOT (mins>=30 AND hw>0 AND peak > 8*hw*60/mins)"     # the rankings' peak rule
    sums = ", ".join(f"SUM(CASE WHEN day>=? THEN hw END), MAX(CASE WHEN day>=? AND {ok} THEN peak END), SUM(CASE WHEN day>=? THEN mins END)"
                     for _ in pcols)
    out = {}
    with store.reading():
        for r in scene._db().execute(f"SELECT sid, {sums}, SUM(hw), MAX(CASE WHEN {ok} THEN peak END), SUM(mins) FROM sc_daily WHERE game=? GROUP BY sid",
                                     [d for d in starts for _ in range(3)] + [game]):
            v, d = list(r[1:]), {}
            for i, p in enumerate(pcols + ["all"]):
                h, pk, mn = v[3 * i], v[3 * i + 1], v[3 * i + 2]
                if h or pk:
                    d["live_" + p] = round(h) if h else None
                    d["peak_" + p] = pk or None
                    d["avg_" + p] = round(h * 60 / mn) if h and mn else None
            if d:
                out[r[0]] = d
    _GL[game] = (time.time(), out)
    return out


_NB = {"k": None, "v": set()}


def _blocked_sids(at) -> set:
    """Channels whose names are blocked (scene.name_blocked), worked out once per set of rankings and overrides."""
    from tracker import overrides, scene
    k = (at, id(overrides.get()))
    if _NB["k"] != k:
        with _lock:
            rs = [(r["sid"], r.get("name")) for r in _R["rows"].values()]
        _NB.update(k=k, v={sid for sid, n in rs if scene.name_blocked(n)})
    return _NB["v"]


_SUB = {"at": None, "v": {}}
_W50 = {}


def _subset(platform: str, country: str, at) -> list:
    """The channels of one platform (or all) in one country (or all), indexed once per set of rankings (29 Nov:
    every request went over all ~150k channels; a worldwide list took 30 seconds on the server)."""
    if _SUB["at"] != at:
        _SUB.update(at=at, v={})
    k = (platform, country)
    if k not in _SUB["v"]:
        ok_tw = _twitch_in_ok() if country == "IN" else None
        with _lock:
            _SUB["v"][k] = [r for r in _R["rows"].values() if (platform == "all" or r["platform"] == platform)
                            and (not country or r["country"] == country)
                            and (ok_tw is None or r["platform"] != "twitch" or r["sid"].lower() in ok_tw)]
    return _SUB["v"][k]


def _twitch_in_ok() -> set:
    """Twitch India lists only channels checked by hand (overrides.json 'india'; owner, 1 Dec: "the twitch rankings
    are sloppy, none of them are right except top 3"): Twitch gives no country, and the chat-language guess put
    PUBG MOBILE's global and CIS channels under India. More are added as they are checked."""
    try:
        from tracker import overrides
        return {x.lower() for x in overrides.india() if x.lower().startswith("twitch:")}
    except Exception:
        return set()


def twitch_in_candidates(limit: int = 500) -> list:
    """Twitch channels the site judges Indian (country IN) that the Twitch India lists leave out because they are not
    yet in overrides.json 'india' (owner, 20 Dec: "i want all indian twitch channels"): the daily review checks these
    and approves the real ones. Blocked, not_india and name-blocked channels are left out. Biggest 30-day peak first."""
    from tracker import overrides, scene
    ok_tw = _twitch_in_ok()
    try:
        bad = {s.lower() for s in scene.blocked()} | {s.lower() for s in scene.not_india_ids()}
    except Exception:
        bad = set()
    nb = _blocked_sids(_R["at"])
    with _lock:
        rows = [r for r in _R["rows"].values() if r["platform"] == "twitch" and r.get("country") == "IN"]
    out = []
    for r in rows:
        s = r["sid"].lower()
        if s in ok_tw or s in bad or r["sid"] in nb or overrides.blocked(r["sid"]):
            continue
        out.append({"sid": r["sid"], "name": r.get("name"), "category": r.get("category"), "game": r.get("game"),
                    "peak_30d": r.get("peak_30d"), "avg_30d": r.get("avg_30d"), "live_30d": r.get("live_30d"),
                    "peak_7d": r.get("peak_7d")})
    out.sort(key=lambda x: -(x["peak_30d"] or 0))
    return out[:max(1, min(int(limit or 500), 2000))]


def _world50(platform, metric, category, game, gl, by_game) -> dict:
    """Cached per set of rankings (the same list for every country page)."""
    k = (platform, metric, category, game, by_game, _R["at"])
    if k not in _W50:
        if len(_W50) > 300:
            _W50.clear()
        _W50[k] = _world50_build(platform, metric, category, game, gl, by_game)
    return _W50[k]


def _world50_build(platform, metric, category, game, gl, by_game) -> dict:
    """sid -> rank for the top 50 worldwide of the same list. Only the top values are sorted (heapq), not 100k rows
    (19 Nov: building the whole world list for every India request made cold loads hang)."""
    import heapq
    from tracker import scene
    cand = []
    nb = _blocked_sids(_R["at"])
    with _lock:
        for r in _R["rows"].values():
            if not (platform == "all" or r["platform"] == platform) or (category and r["category"] != category) or r["sid"] in nb:
                continue
            if not by_game and not _streamed(r, metric):
                continue
            if by_game:
                gv = gl.get(r["sid"]) or {}
                v = gv.get(metric) if gv and plays(r["sid"], game, gv, r) else None
            else:
                if not _keep(r, metric) or (game and not (r["game"] == game or (r["sid"] in gl and plays(r["sid"], game, gl[r["sid"]], r)))):
                    continue
                v = r.get(metric)
            if v:
                cand.append((v, r["sid"], r.get("name")))
    out = []
    for v, sid, name in heapq.nlargest(WORLD_TOP + 60, cand):
        if not scene.name_blocked(name) and not scene.not_in_game(name, game, sid):
            out.append({"sid": sid, "name": name, "platform": sid.split(":", 1)[0].replace("yt", "youtube"), metric: v})
    if platform == "all":                     # the same creator once, as in the list itself
        from tracker import ytextra
        out = ytextra.one_per_creator(out, metric, keys=_creator_keys(_R["at"]))
    return {x["sid"]: i + 1 for i, x in enumerate(out[:WORLD_TOP])}


_GLS = {}        # (platform, category, country, rankings time) -> the game list; _CK: the rankings time -> creator keys
_CK = {"at": None, "v": {}}


def _game_list(platform, category, country, at) -> list:
    """Games for the filter: real games only (not News, Music, Devotional, Cricket ...), of the chosen category. Once
    per set of rankings, not per request (29 Nov: going over every channel for it each time slowed the rankings)."""
    from tracker import scene
    k = (platform, category, country, at)
    if k not in _GLS:
        with _lock:
            pool = {r["game"] for r in _R["rows"].values() if (platform == "all" or r["platform"] == platform) and r["game"]
                    and (not category or r["category"] == category) and (not country or r["country"] == country)}
        pool |= set(_games_streamed())
        if len(_GLS) > 200:
            _GLS.clear()
        _GLS[k] = sorted({g for g in pool if scene.shown(g) and scene.section_of(g) in ("gaming", "esports")}, key=str.lower)
    return _GLS[k]


def _creator_keys(at) -> dict:
    """sid -> the keys that find the same creator on another platform, once per set of rankings."""
    if _CK["at"] != at:
        from tracker import ytextra
        with _lock:
            rs = list(_R["rows"].values())
        _CK.update(at=at, v={r["sid"]: ytextra.creator_keys(r["sid"], r.get("name")) for r in rs})
    return _CK["v"]


def _pick(rows: list, limit: int, want):
    """[(place, row)]: the first `limit` rows, or every row `want(row)` is true for (a name search: only those are built,
    not all ~150,000; 8 Dec: rankings search took 8 to 20 s)."""
    if want is None:
        return list(enumerate(rows[:limit], 1))
    return [(i, r) for i, r in enumerate(rows, 1) if want(r)][:limit]


def top(platform: str = "youtube", metric: str = "size", country: str = "", category: str = "", limit: int = 100, game: str = "",
        shorts: bool = False, want=None) -> dict:
    """shorts: include Shorts-feed lives (owner, 6 Dec: out of every list by default, with an 'Include Shorts lives' switch;
    always out of the views lists)."""
    from tracker import scene
    mk = (platform, metric, country, category, game, shorts, _R["at"], int(time.time() // 120) if game else 0)
    hit = _TOPM.get(mk)                       # the same list again (typing a name in the search box): kept 2 minutes
    if hit and time.time() - hit[0] < 120:
        d, rows, wr, game = hit[1], hit[2], hit[3], hit[4]
        return {**d, "rows": _top_rows(rows, limit, want, game, wr)}
    by_game = bool(game) and metric.split("_")[0] in ("peak", "avg", "live")
    gl = game_live(game) if game else {}
    at = _R["at"]
    base = _subset(platform, country, at)     # only this platform's / country's channels, not all ~150k
    with _lock:
        if by_game:                           # live metrics with a game: what each channel did while streaming it
            rows = []
            for r in base:
                gv = gl.get(r["sid"]) or {}
                if gv.get(metric) and (not category or r["category"] == category) and not (r.get("shorts_live") and not shorts) \
                        and plays(r["sid"], game, gv, r, metric.partition("_")[2]):
                    rows.append({**r, **gv})
        else:
            nov = metric.split("_")[0] in VIEWS_BASES or not shorts
            rows = [r for r in base if _keep(r, metric) and _streamed(r, metric) and (not category or r["category"] == category)
                    and not (nov and r.get("shorts_live"))
                    and (not game or r["game"] == game or (r["sid"] in gl and plays(r["sid"], game, gl[r["sid"]], r)))]
            if game:                          # one stream of the game is enough to be in its list (owner, 18 Nov)
                rows = [{**r, "game": game} for r in rows]
        cats = [] if platform == "all" else \
            sorted({r["category"] for r in _R["rows"].values() if r["platform"] == platform and r["category"]}, key=str.lower)
        ctrs = sorted({(r["country"], r["country_name"]) for r in _R["rows"].values() if (platform == "all" or r["platform"] == platform) and r["country"]},
                      key=lambda x: x[1])
        at = _R["at"]
    nb = _blocked_sids(at)
    rows = [r for r in rows if r["sid"] not in nb and not (game and scene.not_in_game(r.get("name"), game, r.get("sid", "")))]
    rows.sort(key=lambda r: -r[metric])
    if platform == "all":                     # the same creator on YouTube and Kick: once, with the other as 'also'
        from tracker import ytextra
        rows = ytextra.one_per_creator(rows, metric, keys=_creator_keys(at))
    wr = None
    if country and rows and WORLD_RANKS:      # each channel's place worldwide in the same list (off: see WORLD_RANKS)
        try:
            wr = _world50(platform, metric, "", game, gl, by_game)       # the Global page's list: no section filter
        except Exception as e:
            print(f"World ranks: {str(e)[:80]}")
    games = _game_list(platform, category, country, at)
    if category and category != "Gaming" and platform == "youtube":
        games = []
    d = {"platform": platform, "metric": metric, "total": len(rows), "updated": at, "games": games,
         "history_from": _R.get("first_day"), "categories": cats, "countries": [{"code": a, "name": b} for a, b in ctrs]}
    now_ = time.time()                        # only this set of rankings, only 2 minutes: an older list would keep a
    for k_ in [k_ for k_, v in list(_TOPM.items()) if k_[6] != _R["at"] or now_ - v[0] > 120]:   # whole old set alive
        _TOPM.pop(k_, None)
    if len(_TOPM) > 40:
        _TOPM.clear()
    _TOPM[mk] = (now_, d, rows, wr, game)
    return {**d, "rows": _top_rows(rows, limit, want, game, wr)}


_TOPM = {}


def _top_rows(rows, limit, want, game, wr):
    return [{**r, "game": game or r["game"], "rank": i, "now": _now_live(r["sid"]),
             **({"world_rank": wr.get(r["sid"]) if (wr.get(r["sid"]) or 999) <= WORLD_TOP else None} if wr is not None else {})}
            for i, r in _pick(rows, limit, want)]


# ---- any dates (owner, 29 Nov: "give an option to choose the dates") -------------------------------------------------

RANGE_BASES = ("peak", "avg", "live")
VIEWS_BASES = ("views", "vday", "v7", "growth")      # Shorts-feed lives left out of these
MONTH_BASES = ("views", "subs", "eng", "likes", "medv")      # whole months only (the rankings job's pass)


def month_x(d0: str, d1: str) -> dict:
    """{sid: {views, subs, eng, likes, medv}} when d0..d1 is the month the rankings job summed, else {}."""
    m = _R.get("month_x")
    return m[1] if m and tuple(m[0]) == (d0, d1) else {}
_RNG = {}          # (d0, d1) -> (built at, {sid: {game: (hours watched, peak, minutes)}})
_PM = {}           # "v": ((d0, d1), built at, {sid: {game: ...}}) the last month, summed by the rankings job
_RNG_LOCK = threading.Lock()
_RNG_BUSY = {}     # (d0, d1) -> Event: one build per range, everyone else waits for it
RNG_KEEP = int(os.getenv("RNG_KEEP", "12"))


def _rng_put(k, v):
    """Keep a range's sums: at most RNG_KEEP ranges and 6 hours each, newest kept. 9 Dec: only the slow path ever
    dropped old ranges, so every date anyone asked for (calendar, Ask, tests) stayed in memory, ~150,000 channels
    each, and the tracker grew ~100 MB a minute."""
    now = time.time()
    for kk in [kk for kk, x in list(_RNG.items()) if now - x[0] > 6 * 3600]:
        _RNG.pop(kk, None)
    _RNG[k] = (now, v)
    if len(_RNG) > RNG_KEEP:
        for kk, _ in sorted(list(_RNG.items()), key=lambda kv: kv[1][0])[:len(_RNG) - RNG_KEEP]:
            if kk != k:
                _RNG.pop(kk, None)


def _range_add(out, sid, g, h, pk, mn):
    per = out.get(sid)
    if per is None:
        per = out[sid] = {}
    x = per.get(g)
    if x is None:
        per[g] = (h or 0, pk, mn or 0)
    else:
        per[g] = (x[0] + (h or 0), pk if pk is not None and (x[1] is None or pk > x[1]) else x[1], x[2] + (mn or 0))


def _range_base(d0: str, d1: str) -> dict:
    """Each channel's hours watched, peak and minutes live per game from d0 to d1 (IST days, both included), with the
    same peak rule as the rankings (10+ minutes live, not 8x the day's average). One pass serves every game filter.
    One build per range at a time (1 Dec: three people opening November at once ran the same 2-minute query three
    times and all of them timed out). Cached 5 min while the range includes today, 6 hours for finished ranges."""
    from tracker import scene
    today = datetime.now(events.REPORT_TZ).strftime("%Y-%m-%d")
    k, ttl = (d0, d1), (300 if d1 >= today else 6 * 3600)
    m = _R.get("month")
    if m and m[0] == k and (not _RNG.get(k) or _RNG[k][0] < m[1]):
        _rng_put(k, m[2])                     # from the rankings job: refreshed with every set of rankings
    pd = _days()
    if pd and pd["from"] <= d0 and d1 <= pd["to"]:  # summed in memory from the rankings job's days: under a second
        hit = _RNG.get(k)
        if hit and hit[0] >= pd["at"] and time.time() - hit[0] < ttl:
            return hit[1]
        out = {}
        for day, per in pd["days"].items():
            if d0 <= day <= d1:
                for sid, gs in per.items():
                    for g, (h, pk, mn) in gs.items():
                        _range_add(out, sid, g, h, pk, mn)
        _rng_put(k, out)
        return out
    while True:
        hit = _RNG.get(k)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        with _RNG_LOCK:
            ev = _RNG_BUSY.get(k)
            mine = ev is None
            if mine:
                ev = _RNG_BUSY[k] = threading.Event()
        if not mine:
            ev.wait(600)
            if _RNG.get(k):
                return _RNG[k][1]
            continue
        try:
            # a straight read of the days' rows, summed here: GROUP BY made SQLite walk the (sid, day) index through
            # every day of every channel (1 Dec: November took 4+ minutes; the rankings job learned this 22 Nov)
            out = {}
            with store.reading():
                for sid, g, h, pk, mn in _tuples(scene._db(), "SELECT sid, game, hw, peak, mins FROM sc_daily INDEXED BY "
                                                 "sqlite_autoindex_sc_daily_1 WHERE day BETWEEN ? AND ? AND peak >= 10", (d0, d1)):
                    # by the day index (4 Dec: left to itself the server walked the channel index, every day of every
                    # channel: a week from 23 Nov still reading after 20 minutes)
                    if (mn is None or mn < 10) or (h and mn >= 30 and pk > 8 * h * 60 / mn):
                        pk = None             # the rankings' peak rule: 10+ minutes live, not 8x the day's average
                    _range_add(out, sid, g, h, pk, mn)
            _rng_put(k, out)
            return out
        finally:
            with _RNG_LOCK:
                _RNG_BUSY.pop(k, None)
            ev.set()


def _range_vals(d0: str, d1: str, game: str = "") -> dict:
    """{sid: (hours watched, peak, minutes)} from d0 to d1, all games or one."""
    base = _range_base(d0, d1)
    out = {}
    for sid, per in base.items():
        rows = [per[game]] if game and game in per else ([] if game else list(per.values()))
        if not rows:
            continue
        h = sum(r[0] or 0 for r in rows)
        pk = max((r[1] for r in rows if r[1]), default=None)
        mn = sum(r[2] or 0 for r in rows)
        out[sid] = (h, pk, mn)
    return out


WARM_STATUS = {}


def warm_days():
    """Right after each set of rankings: load the rankings job's day sums and sum today and yesterday, so a
    single-date question ('top streamer yesterday') answers at once. The first one after each build took 19 s, every
    morning (owner, 8 Dec)."""
    t0 = time.time()
    d = datetime.now(events.REPORT_TZ).date()
    pd = _days()
    for x in (d, d - timedelta(days=1)):
        s_ = x.strftime("%Y-%m-%d")
        _range_base(s_, s_)
    WARM_STATUS.update(at=time.time(), took=round(time.time() - t0, 1), days_loaded=bool(pd))


def warm_last_month():
    """The last calendar month (the monthly recap; the rankings job sums it in its own pass, so this is normally a
    cache hit) and the last 7 finished days, built ahead after each set of rankings so the date view answers at once.
    Other ranges read their days off the primary key: 30 days of a 7 GB table took minutes (1 Dec)."""
    d = datetime.now(events.REPORT_TZ).date()
    first = d.replace(day=1)
    prev_end = first - timedelta(days=1)
    for a, b in ((prev_end.replace(day=1), prev_end), (d - timedelta(days=7), d - timedelta(days=1))):
        with store.protected():
            _range_base(a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d"))


def _range_row(r, v, x=None):
    h, pk, mn = v or (0, None, 0)
    real = bool(pk)                           # same rule as the periods: no real stream in the dates, no average or hours
    out = {**r, "live_range": round(h) if h and real else None, "peak_range": pk or None,
           "avg_range": round(h * 60 / mn) if h and mn and real else None}
    for b in MONTH_BASES:
        out[b + "_range"] = (x or {}).get(b)
    return out


def top_range(platform: str, base: str, country: str, category: str, d0: str, d1: str, limit: int = 100,
              game: str = "", shorts: bool = False, want=None) -> dict:
    """The channel rankings for any dates: the same channels as the rankings (same exclusions: viewbots, blocked,
    not streamers), ranked by peak / average viewers / hours watched between d0 and d1. Rows carry peak_range,
    avg_range, live_range; world_rank is the place in the same list worldwide (top 50)."""
    from tracker import scene, ytextra
    mxx = month_x(d0, d1) if not game else {}
    base = base if base in RANGE_BASES or (base in MONTH_BASES and mxx) else "peak"
    metric = base + "_range"
    at = _R["at"]
    vals = _range_vals(d0, d1, game)
    nb = _blocked_sids(at)

    def ranked(ctry, cap=None, cat=category):
        rows = []
        for r in _subset(platform, ctry, at):
            v, xm = vals.get(r["sid"]), mxx.get(r["sid"])
            if not (v or (xm and base in MONTH_BASES)) or (cat and r["category"] != cat) or r["sid"] in nb \
                    or ((base in VIEWS_BASES or not shorts) and r.get("shorts_live")):
                continue
            x = _range_row(r, v, xm)
            if not x[metric] or (game and scene.not_in_game(r.get("name"), game, r["sid"])):
                continue
            rows.append({**x, "game": game or r["game"]} if game else x)
        rows.sort(key=lambda r: -r[metric])
        rows = rows[:cap] if cap else rows
        if platform == "all":
            rows = ytextra.one_per_creator(rows, metric, keys=_creator_keys(at))
        return rows
    rows = ranked(country)
    wr = None
    if country and rows and WORLD_RANKS:
        wr = {r["sid"]: i + 1 for i, r in enumerate(ranked("", cap=WORLD_TOP + 200, cat="")[:WORLD_TOP])}   # the Global page's list
    with _lock:
        cats = [] if platform == "all" else \
            sorted({r["category"] for r in _R["rows"].values() if r["platform"] == platform and r["category"]}, key=str.lower)
        ctrs = sorted({(r["country"], r["country_name"]) for r in _R["rows"].values()
                       if (platform == "all" or r["platform"] == platform) and r["country"]}, key=lambda x: x[1])
    games = _game_list(platform, category, country, at)
    if category and category != "Gaming" and platform == "youtube":
        games = []
    return {"platform": platform, "metric": metric, "from": d0, "to": d1, "total": len(rows), "updated": at, "month_x": bool(mxx),
            "games": games, "history_from": _R.get("first_day"),
            "rows": [{**r, "rank": i, "now": _now_live(r["sid"]), **({"world_rank": wr.get(r["sid"])} if wr is not None else {})}
                     for i, r in _pick(rows, limit, want)],
            "categories": cats, "countries": [{"code": a, "name": b} for a, b in ctrs]}


# ---- a channel's places in the all-platform live lists (owner, 29 Nov: "jonathan shows 5th in terms of average live
# viewers but why isnt it showing under his channel?") ------------------------------------------------------------

LIVE_RANK_LISTS = [(f"{b}_{p}", c) for p in ("7d", "30d") for b in ("avg", "peak", "live") for c in (("IN", "") if WORLD_RANKS else ("IN",))]
_LR = {"at": None, "v": {}}


def live_ranks_build(at=None) -> int:
    """The top 100 of the rankings page's all-platform lists (peak / average viewers / hours watched, 7 and 30 days,
    India and worldwide), as each channel's places. Built once per set of rankings (web._warm_rankings)."""
    at = at or _R["at"]
    out = {}
    for m, c in LIVE_RANK_LISTS:
        for r in top("all", m, c, limit=100)["rows"]:
            for s in [r["sid"]] + [a["sid"] for a in r.get("also") or []]:     # the same creator on another platform
                out.setdefault(s, []).append({"metric": m, "country": c, "rank": r["rank"]})
    _LR.update(at=at, v=out)
    return len(out)


def live_ranks(sid: str) -> list:
    """[{metric, country, rank}] for the current rankings, best first; [] until they're built."""
    if _LR["at"] != _R["at"]:
        return []
    return sorted(_LR["v"].get(sid) or [], key=lambda o: (o["rank"], o["country"] != "IN"))
