"""Key numbers as plain text in the page itself (owner, 29 Dec: AI search tools may read the main pages and finished
events). The pages draw their numbers in the browser from /api, which crawlers may not read, so a crawler saw a page with
no numbers. Each listed page now carries a short visible block: a snapshot with its time, only what every visitor
already gets (the free part of the rankings, the open top of an event page).

EVENTS: finished events a crawler may read. An event goes in only after step 3 of the watch-party rule (docs/HANDOFF.md):
every Indian channel live on its broadcast days checked against the tracker's own streams. Checked 29 Dec from
viewership-data (channels/daily-peaks, tournament-streams). Left out, and why: docs/HANDOFF.md, entry 190."""
import html
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

EVENTS = {"bmic": "BMIC 2026",                      # key: the name people search for
          "gpaff": "Google Play Arena Free Fire 2026",
          "lp-ffws-global-17ea": "FFWS Global Finals 2026",
          "lp-pgc-2026-4949": "PGC 2026"}
WAIT = 2.0                                          # a page never waits longer than this for its text block
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="plaintext")
_LAST = {}                                          # block -> (made at, html): the last good one, used while a read is slow
KEEP = 3600
E = lambda s: html.escape(str(s if s is not None else ""), quote=True)
PLAT = {"youtube": "YouTube", "kick": "Kick", "twitch": "Twitch", "tiktok": "TikTok"}

CSS = ("<style>.ptx{max-width:1100px;margin:18px auto 0;padding:0 16px;font:14px/1.6 system-ui,sans-serif;color:#c9c8d6}"
       ".ptx h2{font-size:17px;margin:0 0 6px;color:#fff}.ptx h3{font-size:14px;margin:12px 0 4px;color:#fff}.ptx p{margin:0 0 8px}"
       ".ptx ol,.ptx ul{margin:0;padding-left:22px}.ptx li{overflow-wrap:anywhere}.ptx a{color:#b6f23a}</style>")


def num(n) -> str:
    """Indian number format: 469200 -> 4,69,200"""
    s = str(int(n or 0))
    if len(s) <= 3:
        return s
    return re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", s[:-3]) + "," + s[-3:]


def _ist(ts=None) -> str:
    from tracker import events
    d = datetime.fromtimestamp(ts or time.time(), events.REPORT_TZ)
    return f"{d.day} {d:%b %Y}, {d:%I:%M %p} IST".replace(", 0", ", ")


def _safe(key, fn) -> str:
    """The block, the last good one if it takes over WAIT s or fails, or nothing. Never an error on the page."""
    def make():
        h = fn()
        if h:
            _LAST[key] = (time.time(), h)
        return h
    try:
        return _POOL.submit(make).result(timeout=WAIT) or ""
    except Exception as e:
        print(f"Plain text {key}: {type(e).__name__}: {str(e)[:100]}")
        t, h = _LAST.get(key, (0, ""))
        return h if time.time() - t < KEEP else ""


def _box(title, body) -> str:
    return f'{CSS}<section class="ptx" id="ptx"><h2>{title}</h2>{body}</section>'


def finished() -> str:
    """The finished events with a summary, linked: how a crawler finds their pages."""
    li = "".join(f'<li><a href="/e/{k}/">{E(n)} viewership</a></li>' for k, n in EVENTS.items() if _open(k))
    return f"<h3>Finished tournaments</h3><ul>{li}</ul>" if li else ""


def _hub(region) -> str:
    from tracker import scene
    d = scene.live_data("", region, "")
    k = d.get("kpis") or {}
    if not k.get("watching"):
        return ""
    where = "in India" if region == "in" else "worldwide"
    plats = ", ".join(f"{E(p['name'])} {num(p['viewers'])}" for p in d.get("platforms") or [] if p.get("viewers"))
    p = (f"<p>At {_ist(d.get('updated'))}, {num(k['watching'])} people were watching {num(k.get('live_channels'))} live channels "
         f"{where}{f' ({plats})' if plats else ''}.")
    if k.get("peak_today"):
        p += f" The peak in the last 24 hours was {num(k['peak_today'])} viewers at once."
    li = "".join(f"<li>{E(x['name'])} ({E(x.get('game') or 'Other')}, {PLAT.get(x['platform'], E(x['platform']))}): {num(x['viewers'])} watching</li>"
                 for x in (d.get("live") or [])[:10])
    how = ("<p>Counted by letsgrowesports from the live viewer counts YouTube, Kick and Twitch show. Totals cover the "
           "streams this site finds, so they are a minimum.</p>")
    return _box(f"Live streaming {where}: the numbers", p + "</p>" + (f"<h3>Most watched live streams</h3><ol>{li}</ol>" if li else "") + finished() + how)


def _ranks(region) -> str:
    from tracker import ranks
    d = ranks.top("all", "live_7d", "IN" if region == "in" else "", "", limit=10)
    rows = [x for x in (d.get("rows") or [])[:10] if x.get("live_7d")]
    if not rows:
        return ""
    where = "in India" if region == "in" else "worldwide"
    li = "".join(f"<li>{E(x.get('name'))} ({PLAT.get(x.get('platform'), E(x.get('platform')))}): {num(x['live_7d'])} hours watched"
                 + (f", peak {num(x['peak_7d'])} viewers" if x.get("peak_7d") else "") + "</li>" for x in rows)
    return _box(f"Top 10 live streamers {where}, last 7 days",
                f"<p>By hours watched live on YouTube, Kick and Twitch. Updated {_ist(d.get('updated'))}.</p><ol>{li}</ol>")


def _map() -> str:
    from tracker import scene
    d = scene.geo("global")
    rows = [c for c in (d.get("countries") or [])[:10] if c.get("viewers")]
    if not rows:
        return ""
    li = "".join(f"<li>{E(c['name'])}: {num(c['viewers'])} viewers on {num(c['channels'])} live channels</li>" for c in rows)
    return _box("Most watched countries right now",
                f"<p>Live viewers by the streamer's home country (not the viewer's) at {_ist(d.get('updated'))}.</p><ol>{li}</ol>")


def _open(key) -> bool:
    from tracker import events
    ev = events.get(key) if key in EVENTS else None
    return bool(ev and ev["key"] == key)


def listed() -> list:
    """Event pages crawlers may read (robots.txt, sitemap)."""
    try:
        return [f"/e/{k}/" for k in EVENTS if _open(k)]
    except Exception as e:
        print(f"Plain text events: {str(e)[:100]}")
        return []


def sentence(key, d) -> str:
    """One quotable sentence or two from the open part of an event's numbers. No average: only the peak was checked."""
    pk, when = d.get("peak"), d.get("peak_when")
    if not pk or not when:
        return ""
    m = re.fullmatch(r"\w{3} (\d\d) (\w{3})(?:, (.+))?", when)
    if m:
        when = f"{int(m[1])} {m[2]} 2026" + (f" at {m[3].lstrip('0')}" if m[3] else "")
    s = (f"{EVENTS[key]} peaked at {num(pk)} viewers watching at once on {when}, counting the official streams and watch "
         "parties together.")
    if d.get("peak_official") and d.get("peak_watch"):
        s += (f" At their own highest points, the official streams reached {num(d['peak_official'])} viewers and watch parties "
              f"{num(d['peak_watch'])}.")
    return s


def _event(key) -> str:
    from tracker import access, eventpage, events
    s = sentence(key, access.lock(eventpage.data(key)))
    if not s:
        return ""
    g = events.preset(key).get("game") or (events.get(key) or {}).get("game") or ""
    return _box(f"{E(EVENTS[key])} viewership", f"<p>{E(s)}</p><p>{'Game: ' + E(g) + '. ' if g else ''}Counted live by letsgrowesports from "
                "the viewer counts the platforms show, for the streams this site found.</p>")


def add(path, h):
    """The page with its block, above the legal line at the end of the page."""
    if isinstance(h, bytes):
        h = h.decode()
    fn = {"/": lambda: _hub("global"), "/india": lambda: _hub("in"), "/global/rankings": lambda: _ranks("global"),
          "/india/rankings": lambda: _ranks("in"), "/map": _map}.get(path)
    key = path[3:-1] if path.startswith("/e/") else ""
    if key and _open(key):
        fn = lambda: _event(key)
    b = _safe(path, fn) if fn else ""
    i = h.rfind("</body>")
    return h[:i] + b + h[i:] if b and i > 0 else h
