"""Public, read-only live dashboard for the tracked events (only public stream numbers, nothing about users).

/            the home event (preset "home": True, or `track.py home <key>`)
/e/<key>/    any event's own dashboard (same page; its relative fetches resolve under /e/<key>/)
/events      every event, with links

Runs on its own port (EVENT_WEB_PORT, default 8092, this computer only) so the owner dashboard on 8090 is never
exposed. core/tunnel.py gives it a public https link that opens on any device.
"""
import gzip
import hmac
import json
import logging
import os
import sqlite3
import sys
import threading
import time
import traceback
import queue
import re
from urllib.parse import quote, urlparse

from flask import Flask, Response, got_request_exception, redirect, request

from tracker import eventpage, predict, predictpage, store, visitors

PORT = int(os.getenv("EVENT_WEB_PORT", "8092"))
app = Flask(__name__)
from tracker import access as _access     # who sees tracked events in full (owner, 17 Dec): tracker/access.py
from tracker import auth as _auth          # Sign in with Google (off until its keys are in .env): tracker/auth.py
_auth.setup(app)


def _gate(key, ttl, build, trim, mimetype="application/json"):
    """A locked API: signed-in people asking with auth=1 get the full answer (never cached by Cloudflare); everyone
    else the visitor version (trim), cached under its own key."""
    if _auth.full():
        return _memo(key, ttl, _jdump(build), mimetype)

    def vis():                             # trimmed from the full answer: one build serves both (single-flight in _memo)
        hit = _memo_full(key, ttl, _jdump(build))
        if hit:
            try:
                return trim(json.loads(gzip.decompress(hit[1]) if hit[1][:2] == b"\x1f\x8b" else hit[1]))
            except Exception:
                pass
        return trim(build())
    return _memo(key + ":visitor", ttl, _jdump(vis), mimetype)


class _GlobalPaths:
    """Worldwide pages live under /global, like India's under /india: /global/categories is served by the
    /categories handler. Old worldwide links (/categories, /c/bgmi, /ch/yt:...) redirect to their /global address."""
    OLD = ("/categories", "/rankings", "/moments", "/compare", "/china")    # /map stays: it shows the whole world
    OLD_PRE = ("/c/", "/ch/", "/s/", "/kit/", "/t/")

    def __init__(self, wsgi):
        self.wsgi = wsgi

    def __call__(self, environ, start):
        p = environ.get("PATH_INFO", "")
        if p == "/global/":
            environ["PATH_INFO"] = "/global"
        elif p.startswith("/global/"):
            environ["PATH_INFO"] = p[len("/global"):]
        elif environ.get("REQUEST_METHOD") in ("GET", "HEAD") and (p in self.OLD or p.startswith(self.OLD_PRE)):
            qs = environ.get("QUERY_STRING", "")
            start("301 Moved Permanently", [("Location", "/global" + p + ("?" + qs if qs else "")),
                                            ("Cache-Control", "public, max-age=3600"), ("Content-Length", "0")])
            return [b""]
        return self.wsgi(environ, start)


app.wsgi_app = _GlobalPaths(app.wsgi_app)


CACHE = {"/events": 60, "/api/events": 60, "/global": 5, "/china": 300, "/api/china": 60, "/api/cats": 60, "/api/catmonths": 600, "/categories": 300, "/india/categories": 300, "/privacy": 3600, "/terms": 3600, "/api/chlive": 2, "/badge": 1800, "/api/badges": 600, "/api/home": 120, "/api/compare": 30, "/compare": 300, "/india/compare": 300, "/api/topch": 120, "/api/videos": 300, "/api/lookup": 600, "/api/moments": 20, "/moments": 300, "/india/moments": 300, "/api/ytsearch": 600, "/api/past": 300, "/api/rank": 30, "/rankings": 300, "/india/rankings": 300, "/api/channel": 20, "/map": 300, "/api/geo": 5, "/api/search": 30, "/india": 30, "/india/data": 20, "/api/scene": 20, "/api/scene/live": 2, "/": 5, "/data": 2, "/series": 60, "/predict": 30, "/predict/api/board": 5, "/predict/og.png": 3600}   # seconds Cloudflare (or any CDN) may reuse a response



_RL = {}            # ip -> [window start, requests]
RL_MAX = int(os.getenv("API_RATE_MAX", "300"))     # API requests per IP per minute that reach this server


@app.before_request
def _rate_limit():
    """Owner, 14 Dec: "i dont want anyone to copy this". Bulk copying means thousands of API calls (every channel,
    every day); a person's tabs make a few dozen a minute, and most are answered by Cloudflare's cache before they
    get here. Past RL_MAX in a minute from one address: 429. The owner and /api/health are never limited."""
    p = request.path
    if not p.startswith("/api/") or p == "/api/health":
        return None
    ip = request.headers.get("CF-Connecting-IP") or request.remote_addr or ""
    now = time.time()
    w = _RL.get(ip)
    if not w or now - w[0] >= 60:
        if len(_RL) > 20000:
            _RL.clear()
        _RL[ip] = [now, 1]
        return None
    w[1] += 1
    if w[1] > RL_MAX:
        try:
            if _owner():
                return None
        except Exception:
            pass
        return Response(json.dumps({"error": "Too many requests. Try again in a minute."}), status=429,
                        mimetype="application/json", headers={"Retry-After": "60", "Cache-Control": "no-store"})
    return None


@app.before_request
def _predict_closed():
    # Predict & Win is off the public site unless PREDICT_OPEN=1. Players' data stays in the database and the
    # 10-minute exports (exports/predict, exports/private); only the pages and API are hidden.
    if request.path == "/predict/bmsd" and request.method == "GET":     # BMSD 2026 results, frozen when BMIC began
        from tracker import crowdpage
        snap = __import__("tracker").store.kv_get("pw_bmsd_crowd")
        if not snap:
            return Response("Not found", status=404, mimetype="text/plain")
        r = _memo("/predict-bmsd", 3600, lambda: crowdpage.build_html(snap), "text/html")
        r.headers["Cache-Control"] = "public, max-age=600, s-maxage=600"
        return r
    if request.path.startswith(("/predict/pmgc", "/predict/season")):   # PMGC games and the season: their own switch
        return None
    if request.path.startswith("/predict") and not eventpage.predict_open():
        if os.getenv("PREDICT_SPLIT", "1") == "1" and request.method == "GET":
            if request.path in ("/predict", "/predict/"):      # the game is closed: show what the community predicted
                from tracker import crowdpage
                try:
                    r = _memo("/predict-results", 60, crowdpage.build_html, "text/html")
                except Exception as e:
                    print(f"Predict results page failed: {str(e)[:150]}")
                    return Response("Not found", status=404, mimetype="text/plain")
                r.headers["Cache-Control"] = "public, max-age=30, s-maxage=30"
                return r
            if request.path == "/predict/og.png":
                return None
        return Response("Not found", status=404, mimetype="text/plain")

@app.after_request
def _headers(resp):
    path = request.path
    if path.startswith("/admin") and _auth.ENABLED:  # the owner on an admin page: remember this browser for good
        try:
            if not _auth.owner_device() and (_key_ok() or _auth.admin_google()):
                _auth.remember_owner(resp)
        except Exception as e:
            print(f"Owner device: {str(e)[:100]}")
    if path.startswith("/e/"):                       # /e/<key>/data caches like /data
        parts = path.split("/", 3)                   # ['', 'e', key, rest]
        path = "/" + (parts[3] if len(parts) > 3 else "")
    elif path.startswith(("/ch/", "/india/ch/")):
        path = "/map"
    elif path.startswith("/badge/"):
        path = "/badge"
    elif path.startswith(("/c/", "/s/", "/india/c/", "/india/s/")):
        path = "/india"
    secs = CACHE.get(path)
    if resp.headers.pop("X-Short-Cache", None):
        secs = 3
    if resp.headers.get("X-Partial"):
        secs = None
    if request.path.startswith("/predict/api/profile/") and request.method == "GET":
        secs = 15
    if request.method != "GET" or resp.status_code >= 400 or request.args.get("auth") == "1":
        secs = None                       # POSTs, signed-in (auth=1), personal and error responses are never cached
    if request.path.startswith(("/elogo/", "/tlogo/", "/pimg/", "/tmark/", "/gameart/", "/pmgc/logo/", "/pmgc/flag/", "/brand/", "/imgp", "/sk.js")):
        return resp
    swr = min(600, max(30, secs * 10)) if secs else 0      # an expired copy is shown at once while a fresh one loads
    resp.headers["Cache-Control"] = f"public, max-age={secs}, s-maxage={secs}, stale-while-revalidate={swr}" if secs else "no-store"
    if secs:   # Cloudflare's Browser Cache TTL can override max-age; this one it passes through for its own cache
        resp.headers["CDN-Cache-Control"] = f"max-age={secs}, stale-while-revalidate={swr}"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Access-Control-Allow-Origin"] = "*"
    if (resp.status_code == 200 and not resp.direct_passthrough and "Content-Encoding" not in resp.headers and "gzip" in request.headers.get("Accept-Encoding", "")
            and len(resp.get_data()) > 1024):
        resp.set_data(gzip.compress(resp.get_data(), 5))
        resp.headers["Content-Encoding"] = "gzip"
        resp.headers["Vary"] = "Accept-Encoding"
    return resp


# ---- in-memory response cache: thousands of viewers poll the same numbers, so each response is built once
# per TTL (one thread builds it, the rest wait for that copy) and handed out as ready-made gzip bytes.
_MEMO, _MLOCK = {}, {}


_STALE_MAX = 600      # live responses (ttl under 30 s): an expired copy is served, and rebuilt in the background, this long
_STALE_PAGE = 1800    # page data (ttl 10-29 s, e.g. /api/scene, a 20-40 s build): served this old while it rebuilds
_STALE_LONG = 6 * 3600   # everything else: a page or API answer up to 6 hours old is shown at once while it rebuilds
_MEMO_TTL = {}
_MSIZE = [0]
_MEMO_BYTES = int(os.getenv("MEMO_MB", "500")) * 1024 * 1024
_MEMO_FILE = os.path.join(os.path.dirname(os.path.abspath(store.DB_PATH)), "memo_cache.pkl")


_CODE = {}


def _code() -> str:
    """The running code's git commit (cached)."""
    if "sha" not in _CODE:
        import subprocess
        try:
            _CODE["sha"] = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5,
                                          cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).stdout.strip()
        except Exception:
            _CODE["sha"] = ""
    return _CODE["sha"]


def _memo_save():
    """Every 10 minutes: the built pages and API answers (not the live ones) to disk, so after a restart or deploy
    visitors get them instantly (and they rebuild in the background) instead of every page being cold."""
    import pickle
    n = 0
    while True:
        time.sleep(60)
        n += 1
        try:                                  # every minute: page data (/api/scene ...), so a restart never shows blanks
            now, out = time.time(), []
            for k, (ts, body, gz) in list(_MEMO.items()):
                if 10 <= _MEMO_TTL.get(k, 0) < 30 and now - ts < _STALE_PAGE:
                    out.append((k, ts, body, gz, _MEMO_TTL[k]))
            with open(_MEMO_FILE + ".live.tmp", "wb") as f:
                pickle.dump({"code": _code(), "rows": out}, f, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(_MEMO_FILE + ".live.tmp", _MEMO_FILE + ".live")
        except Exception as e:
            print(f"Memo save (live): {str(e)[:120]}")
        if n % 10:
            continue
        try:
            now, out, size = time.time(), [], 0
            for k, (ts, body, gz) in sorted(list(_MEMO.items()), key=lambda kv: -kv[1][0]):
                if _MEMO_TTL.get(k, 0) < 30 or now - ts > _STALE_LONG:
                    continue
                size += len(body) + len(gz or b"")
                if size > 200 * 1024 * 1024:
                    break
                out.append((k, ts, body, gz, _MEMO_TTL.get(k, 60)))
            tmp = _MEMO_FILE + ".tmp"
            with open(tmp, "wb") as f:
                pickle.dump({"code": _code(), "rows": out}, f, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, _MEMO_FILE)
        except Exception as e:
            print(f"Memo save: {str(e)[:120]}")


def _memo_load():
    import pickle
    for path, age in ((_MEMO_FILE + ".live", _STALE_PAGE), (_MEMO_FILE, _STALE_LONG)):
        try:
            with open(path, "rb") as f:
                saved = pickle.load(f)
            rows = saved.get("rows", []) if isinstance(saved, dict) else saved
            same = isinstance(saved, dict) and saved.get("code") == _code()
            now, n = time.time(), 0
            for k, ts, body, gz, ttl in rows:
                if not same and not k.startswith("/api/"):
                    continue                  # a page built by older code: never show the old page after a deploy
                if now - ts < age and k not in _MEMO:   # (23 Nov: removed buttons kept showing on CarryisLive's page)
                    _MEMO[k], _MEMO_TTL[k] = (ts, body, gz), ttl
                    n += 1
            print(f"Memo: {n} of {len(rows)} saved responses loaded from {os.path.basename(path)}")
        except FileNotFoundError:
            pass
        except Exception as e:
            print(f"Memo load: {str(e)[:120]}")


def _memo_build(key, build):
    t0 = time.time()
    body = build()
    took = time.time() - t0
    if took > 2:
        print(f"Slow page build: {took:.1f}s {key[:120]}")
    if isinstance(body, str):
        body = body.encode()
    hit = (time.time(), body, gzip.compress(body, 5) if len(body) > 1024 else None)
    if len(_MEMO) > 6000:                     # search keys are open-ended: drop stale entries
        for k in [k for k, v in list(_MEMO.items()) if time.time() - v[0] > (_STALE_MAX if _MEMO_TTL.get(k, 0) < 30 else _STALE_LONG)
                  or k.startswith("/api/search:") and time.time() - v[0] > 120]:
            _MEMO.pop(k, None)
            _MLOCK.pop(k, None)
    _MEMO[key] = hit
    _MSIZE[0] += len(body) + len(hit[2] or b"")
    if _MSIZE[0] > _MEMO_BYTES:               # memory: 9 GB RSS on 19 Nov left no page cache for the database
        tot, keep = 0, {}
        for k, v in sorted(list(_MEMO.items()), key=lambda kv: -kv[1][0]):
            tot += len(v[1]) + len(v[2] or b"")
            if tot > _MEMO_BYTES * 0.7 and _MEMO_TTL.get(k, 0) >= 10:
                _MEMO.pop(k, None)
                _MLOCK.pop(k, None)
        _MSIZE[0] = sum(len(v[1]) + len(v[2] or b"") for v in list(_MEMO.values()))
    return hit


# Instant page changes: Chrome/Edge prerender a link when you hover or press it (speculation rules); other browsers
# (Safari) fetch the page early on touch/hover, so the click finds it ready.
FASTNAV = """<script type="speculationrules">{"prerender":[{"where":{"and":[{"href_matches":"/*"},{"not":{"href_matches":"/api/*"}},{"not":{"href_matches":"/e/*"}}]},"eagerness":"moderate"}]}</script>
<script>(function(){var done={};function pf(e){var a=e.target.closest&&e.target.closest('a[href^="/"]');if(!a||a.target||done[a.href]||HTMLScriptElement.supports&&HTMLScriptElement.supports('speculationrules'))return;done[a.href]=1;var l=document.createElement('link');l.rel='prefetch';l.href=a.href;document.head.appendChild(l)}
document.addEventListener('touchstart',pf,{passive:true});document.addEventListener('mouseover',pf,{passive:true})})()</script>
<script>(function(){var p=location.pathname.replace(/\\/+$/,'')||'/',bar=document.querySelector('.top .in')||document.querySelector('.bar .in');
if(p==='/'||p==='/india'||/[?&]embed=/.test(location.search)||!bar)return;
var home=p.indexOf('/predict/pmgc')===0?'/e/pmgc/':p.indexOf('/predict/season')===0?'/predict/pmgc':p.indexOf('/predict')===0?'/india':(p.indexOf('/india')===0||p.indexOf('/e/')===0)?'/india':'/',st=document.createElement('style');
st.textContent='.bk{display:inline-flex;align-items:center;gap:6px;flex:none;height:32px;padding:0 10px 0 6px;margin-right:2px;border:1px solid #262636;background:#13131c;color:#eeeef5;text-decoration:none;font:600 12px "Barlow Condensed",sans-serif;letter-spacing:.06em}.bk:hover{border-color:#b6f23a;color:#b6f23a}.bk svg{flex:none}@media(max-width:640px){.bk{padding:0 7px}.bk span{display:none}}@media(max-width:420px){.top .beta{display:none}.top .in{gap:8px!important}.top .rg a{padding-left:7px!important;padding-right:7px!important}.top .upd{display:none!important}}';
document.head.appendChild(st);var a=document.createElement('a');a.className='bk';a.href=home;a.setAttribute('aria-label','Back');
a.innerHTML='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg><span>BACK</span>';
a.onclick=function(e){var r=document.referrer;if(r&&r.indexOf(location.origin+'/')===0&&history.length>1){e.preventDefault();history.back()}};
bar.insertBefore(a,bar.firstChild)})()</script>
<script>(function(){if(/[?&]embed=/.test(location.search)||location.pathname.indexOf('/e/')===0)return;var k;try{k=sessionStorage.getItem('lge_s');if(!k){k=Math.random().toString(36).slice(2)+Date.now().toString(36);sessionStorage.setItem('lge_s',k)}}catch(e){k=Math.random().toString(36).slice(2)}
var r=document.referrer&&document.referrer.indexOf(location.origin)!==0?document.referrer:'';
function ping(){if(document.hidden)return;try{fetch('/hit',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json'},body:JSON.stringify({sid:k,ref:r,w:innerWidth,p:location.pathname})}).catch(function(){})}catch(e){}}
ping();setInterval(ping,30000);document.addEventListener('visibilitychange',ping);
document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('.rg a');if(!a)return;var h=a.getAttribute('href')||'';try{localStorage.setItem('lge_region',h.indexOf('/india')===0?'in':'global')}catch(x){}},true)})()</script>"""
# Site-wide notice while the data is still being built up (owner, 29 Oct). Hidden in embeds.
WIP = """<div id="wip" style="background:#ffd23f;color:#0b0b12;font:600 11px/1.2 'Barlow',system-ui,sans-serif;text-align:center;padding:3px 10px;position:relative;z-index:80;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"><b style="font-family:'Barlow Condensed',sans-serif;letter-spacing:.08em">BETA</b> &middot; Live numbers are exact. History and rankings still filling in.</div><script>if(/[?&]embed=/.test(location.search)){var w=document.getElementById('wip');w&&w.remove()}</script>"""

SITE = "https://live.letsgrowesports.com"
ICONS = '<link rel="icon" href="/favicon.ico?v=2" sizes="48x48"><link rel="icon" type="image/png" href="/icon.png?v=2" sizes="192x192"><link rel="apple-touch-icon" href="/icon.png?v=2">'


LEGAL = """<div id="legal" style="max-width:1100px;margin:0 auto;padding:14px 16px 64px;font:12px/1.6 system-ui,sans-serif;color:#8d8ca3;text-align:center">Uses <a href="https://www.youtube.com/t/terms" style="color:inherit">YouTube API Services</a> &middot; <a href="/terms" style="color:inherit">Terms</a> &middot; <a href="/privacy" style="color:inherit">Privacy</a> &middot; <a href="https://policies.google.com/privacy" style="color:inherit">Google Privacy Policy</a> &middot; Not affiliated with YouTube, Twitch or Kick</div><script>if(/[?&]embed=/.test(location.search)){var l=document.getElementById('legal');l&&l.remove()}</script>"""

# India visitors land on /india (device time zone = India, unless they chose Global on the site). Runs before the page
# draws, and works with the CDN cache (the same cached page for everyone; the choice is made in the browser).
REGIONJS = """<script>(function(){try{if(location.pathname==='/'&&!location.search&&history.replaceState)history.replaceState(null,'','/global'+location.hash)}catch(e){}})()</script><script>(function(){try{if(location.pathname!=='/global'||location.search||localStorage.getItem('lge_region')||(document.referrer||'').indexOf(location.host)>-1)return;
var z=Intl.DateTimeFormat().resolvedOptions().timeZone||'';if(z==='Asia/Kolkata'||z==='Asia/Calcutta')location.replace('/india')}catch(e){}})()</script>"""


# Search and share text for the listed pages, the owner's wording (25 Dec)
META = {
    "/": ("YouTube, Twitch & Kick Channel and Live Stats | letsgrowesports",
          "Subscribers, views gained, rankings and live viewer counts for YouTube, Twitch and Kick channels. See who's growing and who's live right now."),
    "/india": ("India's YouTube, Kick & Twitch Stats | letsgrowesports",
               "Top Indian YouTube, Kick and Twitch channels by subscribers gained, views, Super Chats and hours watched, plus who's live and how many are watching right now."),
    "/global/rankings": ("Top YouTube, Twitch & Kick Channels | letsgrowesports",
                         "Rank channels by subscribers gained, views gained, hours watched, peak and average viewers and Super Chats. By day, week or month, worldwide or by country."),
    "/india/rankings": ("Top Indian YouTube, Kick & Twitch Channels | letsgrowesports",
                        "India's top channels by subscribers gained, views gained, hours watched, peak viewers and Super Chats. By day, week or month."),
    "/map": ("Live Viewers Around the World, Right Now | letsgrowesports",
             "A live 3D globe of where streams are coming from right now, with viewer counts by country across YouTube, Twitch and Kick."),
}


def _meta(path, h):
    """Swap the page's own title, description and Open Graph tags for META's, with the canonical address and share image."""
    import html as _h
    import re as _re
    if isinstance(h, bytes):
        h = h.decode()
    cut = h.find("</head>")
    head = _re.sub(r'<title>[^<]*</title>|<meta (?:name="description"|property="og:[a-z:_]+"|name="twitter:[a-z:_]+")[^>]*>', "", h[:cut])
    t, d = (_h.escape(x, quote=True).replace("&#x27;", "'") for x in META[path])
    url, img = SITE + path, SITE + "/og.png"
    return (head + f'<title>{t}</title><meta name="description" content="{d}"><link rel="canonical" href="{url}">'
            f'<meta property="og:type" content="website"><meta property="og:site_name" content="letsgrowesports"><meta property="og:url" content="{url}">'
            f'<meta property="og:title" content="{t}"><meta property="og:description" content="{d}"><meta property="og:image" content="{img}">'
            '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
            f'<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{t}">'
            f'<meta name="twitter:description" content="{d}"><meta name="twitter:image" content="{img}">' + h[cut:])


def _event_page(key):
    """An event page; the finished ones crawlers may read also get their address and a plain-text summary."""
    from tracker import plaintext
    h, path = eventpage.build_html(key, live=True), f"/e/{key}/"
    if path in plaintext.listed():
        h = plaintext.add(path, h.replace("</head>", f'<link rel="canonical" href="{SITE}{path}"></head>', 1))
    return h


def _html(build):
    def b():
        h = build()
        if isinstance(h, bytes):
            h = h.decode()
        if "<head>" in h:
            h = h.replace("<head>", "<head>" + REGIONJS + ("" if 'rel="icon"' in h else ICONS), 1)
        if "</head>" in h and 'id="lgepolish"' not in h:
            from tracker import polish
            h = h.replace("</head>", polish.head() + _auth.page_js() + "</head>", 1)
        h = __import__("re").sub(r"(<body[^>]*>)", lambda m: m.group(1) + WIP, h, count=1)
        from tracker import polish as _p
        legal = LEGAL.replace(" &middot; Not affiliated", _p.THEME_LINK + " &middot; Not affiliated", 1)
        return h.replace("</body>", legal + FASTNAV + _iconblink.JS + "</body>", 1) if "</body>" in h else h
    return b


from tracker import iconblink as _iconblink
from concurrent.futures import ThreadPoolExecutor as _TPE
_LIVE_POOL = _TPE(max_workers=6, thread_name_prefix="memo-live")
_FAST_POOL = _TPE(max_workers=4, thread_name_prefix="memo-fast")      # 2-second answers never queue behind page builds
_SLOW_POOL = _TPE(max_workers=4, thread_name_prefix="memo-slow")      # pages visitors asked for
_WARM_POOL = _TPE(max_workers=3, thread_name_prefix="memo-warm")      # the background warm-up


def _is_warm() -> bool:
    try:
        return request.headers.get("X-Warm") == "1"
    except Exception:
        return False


_MV = {}


def _memo_val(key, ttl, fn):
    """A small value kept for ttl seconds (health page extras)."""
    hit = _MV.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        v = fn()
    except Exception as e:
        v = {"error": str(e)[:120]}
    _MV[key] = (time.time(), v)
    return v


_SWR, _SWRB = {}, set()


def _swr(key, ttl, fn, keep=900):
    """A value served at once even when old (up to `keep` s), rebuilt by one background thread once older than ttl.
    For the owner's pages (11 Dec: the admin portal took seconds to open while the server was busy)."""
    hit = _SWR.get(key)
    now = time.time()
    if hit and now - hit[0] < ttl:
        return hit[1]
    if hit and now - hit[0] < keep:
        if key not in _SWRB:
            _SWRB.add(key)
            def run():
                try:
                    _SWR[key] = (time.time(), fn())
                except Exception as e:
                    print(f"Admin cache {key}: {str(e)[:120]}")
                finally:
                    _SWRB.discard(key)
            threading.Thread(target=run, daemon=True).start()
        return hit[1]
    v = fn()
    _SWR[key] = (time.time(), v)
    return v


def _warm_admin():
    """Owner, 14 Dec: "the admin site takes a lot of time to load". Health, visitors and the overview are rebuilt
    every 20 s from startup, so opening /admin never waits for them (it used to build them on the first visit after
    every restart)."""
    from tracker import adminpage
    time.sleep(20)
    while True:
        try:
            h = _health()
            _SWR["health"] = (time.time(), h)
            v = visitors.stats()
            _SWR["visitors"] = (time.time(), v)
            _SWR["admin:/"] = (time.time(), adminpage.overview(h, v, None, ""))
        except Exception as e:
            print(f"Admin warm: {str(e)[:120]}")
        time.sleep(20)


def _swr_drop(prefix: str):
    for k in [k for k in _SWR if str(k).startswith(prefix)]:
        _SWR.pop(k, None)


PAGE_ERR = {}          # path -> [when, what failed and where]: the last error 500 of each page (health page, update guard)


def _note_error(sender, exception=None, **_):
    """2 Jan: an update was rolled back for '/api/scene/live answered 500' and nothing said what had failed."""
    try:
        fr = [f for f in traceback.extract_tb(exception.__traceback__) if "/tracker/" in f.filename][-3:]
        at = " < ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in reversed(fr))
        msg = f"{type(exception).__name__}: {re.sub(r'https?://[^ ]+', 'url', str(exception))[:160]} at {at}"
        if len(PAGE_ERR) > 200:
            PAGE_ERR.clear()
        PAGE_ERR[request.path[:100]] = [int(time.time()), msg]
        print(f"Page error {request.path[:80]}: {msg}", flush=True)
    except Exception:
        pass


got_request_exception.connect(_note_error, app)


def _memo(key, ttl, build, mimetype):
    """Stale-while-revalidate: a fresh copy is served as is; an expired one is served immediately while one
    background thread rebuilds it, so nobody waits on a slow build except the very first visitor."""
    if mimetype == "text/html":
        build = _html(build)
    hit = _MEMO.get(key)
    now = time.time()
    _MEMO_TTL[key] = ttl
    stale_max = _STALE_MAX if ttl < 10 else _STALE_PAGE if ttl < 30 else _STALE_LONG
    if hit and now - hit[0] >= ttl and now - hit[0] < stale_max:
        lock = _MLOCK.setdefault(key, threading.Lock())
        warm = _is_warm()
        if warm and _WARM_POOL._work_queue.qsize() > 20:
            pass                              # the warm-up is behind: don't pile up more (visitors' rebuilds go first)
        elif lock.acquire(blocking=False):
            def bg():
                try:
                    _memo_build(key, build)
                except Exception as e:
                    print(f"Rebuild {key[:60]}: {str(e)[:120]}")
                finally:
                    lock.release()
            # Bounded pools: after a restart every cached page is stale at once, and one thread per page (hundreds)
            # made every build take minutes (420 s), freezing live pages like the CEGC tracker. Live answers have
            # their own pool so they never queue behind channel pages.
            # Pages a visitor asked for and the background warm-up have separate pools, so a long warm-up queue
            # (hundreds of channel pages) never leaves a visitor's page hours old.
            (_FAST_POOL if ttl < 10 else _LIVE_POOL if ttl < 30 else _WARM_POOL if warm else _SLOW_POOL).submit(bg)
    elif not hit or now - hit[0] >= ttl:
        lock = _MLOCK.setdefault(key, threading.Lock())
        with lock:
            hit = _MEMO.get(key)
            if not (hit and time.time() - hit[0] < ttl):
                try:
                    hit = _memo_build(key, build)
                except sqlite3.OperationalError as e:      # a read the checkpointer stopped, or a busy database: once more
                    print(f"Page build {key[:60]}: {str(e)[:80]}, trying once more")
                    time.sleep(0.5)
                    hit = _memo_build(key, build)
    _, body, gz = hit
    if gz is not None and "gzip" in request.headers.get("Accept-Encoding", ""):
        r = Response(gz, mimetype=mimetype)
        r.headers["Content-Encoding"] = "gzip"
        r.headers["Vary"] = "Accept-Encoding"
        return r
    return Response(body, mimetype=mimetype)


def _memo_full(key, ttl, build):
    """The full answer behind a visitor copy, up to date and without a response (29 Dec: _memo needs a visitor's request
    to answer, so in the background rebuild it raised, and visitor copies stayed up to 6 hours old). When someone else
    is already rebuilding the full answer, the copy at hand is used: waiting for a queued rebuild could fill the pool."""
    _MEMO_TTL[key] = ttl
    hit = _MEMO.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit
    lock = _MLOCK.setdefault(key, threading.Lock())
    if not lock.acquire(blocking=False):
        if hit and time.time() - hit[0] < _STALE_LONG:
            return hit
        lock.acquire()
    try:
        hit = _MEMO.get(key)
        return hit if hit and time.time() - hit[0] < ttl else _memo_build(key, build)
    finally:
        lock.release()


QUICK_WAIT = float(os.getenv("QUICK_WAIT", "1.5"))


def _memo_quick(key, ttl, build, quick):
    """_memo for a slow JSON answer: when there is no copy under 30 minutes old the build goes to the background and,
    if it isn't done in QUICK_WAIT seconds, quick(old copy or None) answers. That answer is never cached."""
    hit = _MEMO.get(key)
    if _is_warm() or hit and time.time() - hit[0] < _STALE_PAGE:
        return _memo(key, ttl, build, "application/json")
    _MEMO_TTL[key] = ttl
    lock = _MLOCK.setdefault(key, threading.Lock())
    if lock.acquire(blocking=False):
        def bg():
            try:
                _memo_build(key, build)
            except Exception as e:
                print(f"Build {key[:60]}: {str(e)[:120]}")
            finally:
                lock.release()
        _SLOW_POOL.submit(bg)
    t0 = time.time()
    while time.time() - t0 < QUICK_WAIT:
        new = _MEMO.get(key)
        if new and new is not hit:
            return _memo(key, ttl, build, "application/json")
        time.sleep(0.05)
    old = None
    if hit:
        try:
            old = json.loads(hit[1])
        except ValueError:
            pass
    body = json.dumps(quick(old), separators=(",", ":")).encode()
    gz = "gzip" in request.headers.get("Accept-Encoding", "")
    r = Response(gzip.compress(body, 3) if gz else body, mimetype="application/json", headers={"X-Partial": "1"})
    if gz:
        r.headers["Content-Encoding"] = "gzip"
        r.headers["Vary"] = "Accept-Encoding"
    return r


def _jdump(fn):
    return lambda: json.dumps(fn(), separators=(",", ":"))


def _file(path):
    return lambda: open(path, "rb").read()


def _json(obj):
    return Response(json.dumps(obj, separators=(",", ":")), mimetype="application/json")


@app.route("/")
def index():
    """The worldwide hub, unless `track.py home <event>` made an event the front page (e.g. on a tournament day).
    India lives under /india (/india/s/<section>, /india/c/<game>)."""
    from tracker import events, store
    home = store.kv_get("site_home") or "hub"
    if home != "hub" and events.get(home):
        return _memo("/:" + home, 5, lambda: eventpage.build_html(live=True), "text/html")
    return global_hub()          # same page as /global; the address bar is switched to /global in the browser


@app.route("/global")
def global_home():
    return global_hub()


@app.route("/data")
def data():
    r = _memo("/data", 1, _jdump(eventpage.live_data), "application/json")
    if _ev_open(_home_key()):
        return r
    try:                                         # the default event: visitors get the top only (tracker/access.py)
        return Response(json.dumps(_access.lock(json.loads(_MEMO["/data"][1])), separators=(",", ":"), default=str), mimetype="application/json")
    except Exception as e:
        print(f"Data lock: {str(e)[:120]}")
        return Response('{"locked":true}', mimetype="application/json")


def _home_key() -> str:
    from tracker import events
    ev = events.get(None)
    return ev["key"] if ev else ""


@app.route("/daystreams/<date>")
def daystreams(date):
    import re as _re
    from tracker import events
    if not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return Response(status=404)
    if not _ev_open(_home_key()):
        return Response('{"locked":true}', mimetype="application/json")
    ev = events.get(None)
    if not ev:
        return _json({})
    r = _memo("/daystreams/" + date, 30, _jdump(lambda: events.day_streams(ev["key"], date)), "application/json")
    r.headers["Cache-Control"] = "public, max-age=30, s-maxage=30"
    return r


@app.route("/series")
def series():
    if not _ev_open(_home_key()):
        return Response('{"locked":true}', mimetype="application/json")
    return _memo("/series", 20, _jdump(eventpage.series_data), "application/json")


_KEY = __import__("re").compile(r"[a-z0-9_-]{1,20}")


def _ev(key):
    from tracker import events
    return events.get(key) if _KEY.fullmatch(key or "") else None


@app.route("/e/<key>")
def ev_bare(key):
    from flask import redirect
    return redirect(f"/e/{key}/", code=301) if _ev(key) else Response("Not found", status=404, mimetype="text/plain")


@app.route("/e/<key>/")
def ev_index(key):
    if not _ev(key):
        return Response("Not found", status=404, mimetype="text/plain")
    return _memo(f"/e/{key}/", 5, lambda: _event_page(key), "text/html")


_EVD, _EVDL = {}, {}


@app.route("/e/<key>/data")
def ev_data(key):
    """Live numbers for an event page (full stats cached and rebuilt in the background, live numbers from memory;
    code: open pages reload after a deploy). 11 Dec, PMGC finals: the answer (~300 KB) was made again for every
    request, and with every Cloudflare location asking every 2 seconds the busy server took up to a minute. Now it is
    made at most every 1.5 s, once, and every other request gets those bytes as they are."""
    if not _ev(key):
        return Response(status=404)
    hit = _ev_full(key)
    if _ev_open(key):
        return Response(hit[1], mimetype="application/json")
    return Response(_ev_locked(key, hit), mimetype="application/json")   # visitors: the page's top only (access.lock)


_EVLK = {}


def _ev_open(key) -> bool:
    """Full numbers for this event? Asked with auth=1 (never cached at Cloudflare) by the owner or someone on the
    access list (tracker/access.py)."""
    if request.args.get("auth") != "1":
        return False
    try:
        return _owner() or _access.allowed(key)
    except Exception as e:
        print(f"Access check {key}: {str(e)[:100]}")
        return False


def _ev_locked(key, hit):
    lk = _EVLK.get(key)
    if lk and lk[0] == hit[0] and lk[1] == id(hit):
        return lk[2]
    try:
        body = json.dumps(_access.lock(json.loads(hit[1])), separators=(",", ":"), default=str)
    except Exception as e:
        print(f"Event data lock {key}: {str(e)[:150]}")
        body = json.dumps({"locked": True})
    _EVLK[key] = (hit[0], id(hit), body)
    return body


def _ev_full(key):
    """(made at, the full /data answer as JSON) for an event."""
    hit = _EVD.get(key)
    if not hit or time.time() - hit[0] >= 1.5:
        lk = _EVDL.setdefault(key, threading.Lock())
        if lk.acquire(timeout=3) if not hit else lk.acquire(blocking=False):   # someone is making it: the last copy
            try:
                hit = _EVD.get(key)
                if not hit or time.time() - hit[0] >= 1.5:
                    hit = (time.time(), json.dumps({**eventpage.live_data(key), "code": _code()}, separators=(",", ":")))
                    _EVD[key] = hit
            finally:
                lk.release()
        else:
            hit = _EVD.get(key) or hit or _evd_base(key)   # nothing yet (just restarted): last full stats + memory
            if time.time() - hit[0] > 5:             # the full answer is stuck being made: the live numbers from memory
                hit = _evd_light(key, hit)
    return hit


_EVLIGHT = {}


def _evd_base(key):
    """The full stats already in memory (or saved on disk), without building anything."""
    try:
        c = eventpage._cache.get(key)
        d = c[1] if c else eventpage._disk_load(key)
        if d:
            return (0, json.dumps({k: v for k, v in d.items() if k not in eventpage.HEAVY}, default=str))
    except Exception as e:
        print(f"Event data base {key}: {str(e)[:150]}")
    return (0, "{}")


def _evd_light(key, hit):
    """13 Dec, PMGC final: one slow build of the full answer kept every visitor on an 8-minute-old copy (only one
    request builds; the rest get the last copy). Past 5 s the last copy is served with the live counter's numbers."""
    lt = _EVLIGHT.get(key)
    if lt and time.time() - lt[0] < 1.5:
        return lt
    try:
        out = eventpage.light_live(json.loads(hit[1]), key)
        out["code"] = _code()
        lt = (time.time(), json.dumps(out, separators=(",", ":")))
        _EVLIGHT[key] = lt
        return lt
    except Exception as e:
        print(f"Event data light {key}: {str(e)[:150]}")
        return hit


@app.route("/e/<key>/now")
def ev_now(key):
    """Watching now + peak, a few bytes (the home banner polls it; cached 5 s at Cloudflare)."""
    if not _ev(key):
        return Response(status=404)
    r = Response(json.dumps(eventpage.now_total(key)), mimetype="application/json")
    r.headers["Cache-Control"] = "public, max-age=5, s-maxage=5, stale-while-revalidate=30"
    return r


@app.route("/e/<key>/series")
def ev_series(key):
    if not _ev(key):
        return Response(status=404)
    if not (_ev_open(key)):
        return Response('{"locked":true}', mimetype="application/json")
    return _memo(f"/e/{key}/series", 20, _jdump(lambda: eventpage.series_data(key)), "application/json")


@app.route("/e/<key>/daystreams/<date>")
def ev_daystreams(key, date):
    import re as _re
    from tracker import events
    if not _ev(key) or not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return Response(status=404)
    if not (_ev_open(key)):
        return Response('{"locked":true}', mimetype="application/json")
    r = _memo(f"/e/{key}/daystreams/{date}", 30, _jdump(lambda: events.day_streams(key, date)), "application/json")
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/e/<key>/hit", methods=["POST"])
def ev_hit(key):
    return hit()


@app.route("/e/<key>/elogo/<name>")
def ev_elogo(key, name):
    return elogo(name)


@app.route("/india")
def india():
    from tracker import plaintext, scenepage
    return _memo("/india", 300, lambda: plaintext.add("/india", _meta("/india", scenepage.build_html())), "text/html")


def global_hub():
    """Everything live worldwide on YouTube, Kick and Twitch (the front page)."""
    from tracker import plaintext, scenepage
    return _memo("/global", 300, lambda: plaintext.add("/", _meta("/", scenepage.build_html(region="global"))), "text/html")          # "/" and "/global" are one page


def _cat_page(cat, region):
    from tracker import scene, scenepage
    if not __import__("re").fullmatch(r"[a-z0-9-]{1,40}", cat or ""):
        return Response("Not found", status=404, mimetype="text/plain")
    name = scene.category_name(cat)
    if not name or not scene.shown(name):
        return Response("Not found", status=404, mimetype="text/plain")
    return _memo(f"/c/{region}/{cat}", 300, lambda: scenepage.build_html(cat, name, region), "text/html")


@app.route("/c/<cat>")
def category(cat):
    """One game or category worldwide: /c/bgmi, /c/free-fire, /c/news ..."""
    return _cat_page(cat, "global")


@app.route("/india/c/<cat>")
def category_india(cat):
    return _cat_page(cat, "in")


def _tour_page(sl: str, region: str):
    from tracker import scene, tourpage
    if not __import__("re").fullmatch(r"[a-z0-9-]{1,80}", sl or ""):
        return Response("Not found", status=404, mimetype="text/plain")
    name = scene.tour_name(sl)
    if not name or not scene.named_tour(name):
        return Response("Not found", status=404, mimetype="text/plain")
    try:
        ev = scene._tour_tracker(name, region)
    except Exception:
        ev = None
    if ev and ev.get("url"):                        # tracked: its tracker page (locked below the top for visitors)
        from flask import redirect
        return redirect(ev["url"], code=302)
    return _memo(f"/t/{region}/{sl}", 15, lambda: tourpage.build_html(name, region), "text/html")


@app.route("/t/<sl>")
def tour_global(sl):
    """One esports tournament worldwide, every channel streaming it together: /global/t/ffws-global-finals-2026"""
    return _tour_page(sl, "global")


@app.route("/india/t/<sl>")
def tour_india(sl):
    return _tour_page(sl, "in")


@app.route("/api/tour")
def api_tour():
    """/api/tour?region=global|in&t=<slug>: one tournament (see scene.tour_data)."""
    from tracker import scene
    sl, region = request.args.get("t", ""), request.args.get("region", "global")
    region = region if region in ("global", "in") else "global"
    name = scene.tour_name(sl) if __import__("re").fullmatch(r"[a-z0-9-]{1,80}", sl or "") else None
    if not name:
        return Response("{}", status=404, mimetype="application/json")
    r = _memo(f"/api/tour:{region}:{sl}", 10, _jdump(lambda: scene.tour_data(name, region)), "application/json")
    try:
        d = json.loads(_MEMO[f"/api/tour:{region}:{sl}"][1])
        trk = (d.get("tracker") or {}).get("url") or ""
        tk = trk.strip("/").split("/")[-1] if trk.startswith("/e/") else ""
        if tk and not (_ev_open(tk)):
            r = Response(json.dumps(_access.lock_tour(d), default=str), mimetype="application/json")
    except Exception as e:
        print(f"Tour lock {sl}: {str(e)[:120]}")
    return r


class _Tee:
    """Keeps the last warning lines the tracker prints (slow locks, slow scans, failures) for the health page."""
    PAT = ("Slow write lock", "Scan took", "WAL checkpoint", "failed", "Traceback", "Error", "repair", "Slow page build: ",
           "Ranks", "Profiles", "Twitch", "Rankings warm", "Live ranks", "Slow compare", "Event peaks")

    def __init__(self, out):
        self.out, self.lines = out, __import__("collections").deque(maxlen=120)

    def write(self, s):
        if any(p in s for p in self.PAT) and not s.startswith("Slow page build: 2") and not s.startswith("Slow page build: 3"):
            self.lines.append((time.time(), s.strip()[:220]))
        return self.out.write(s)

    def flush(self):
        return self.out.flush()

    def __getattr__(self, k):
        return getattr(self.out, k)


if not isinstance(sys.stdout, _Tee):
    sys.stdout = _Tee(sys.stdout)


def _twitch_sample() -> list:
    """The stored profile of the biggest Twitch channels in India's rankings (public numbers): is the follower count in?"""
    from tracker import ranks
    with ranks._lock:
        top = sorted((r for r in ranks._R["rows"].values() if r["platform"] == "twitch" and r.get("country") == "IN"),
                     key=lambda r: -(r.get("peak_7d") or 0))[:6]
    out = []
    with store.reading():
        for r in top:
            p = store.conn().execute("SELECT followers, btype, checked, COALESCE(gone,0) FROM ch_profile WHERE sid=?", (r["sid"],)).fetchone()
            out.append({"sid": r["sid"], "peak_7d": r.get("peak_7d"), "followers": p[0] if p else "no row", "type": p[1] if p else None,
                        "checked_min_ago": round((time.time() - (p[2] or 0)) / 60) if p else None, "gone": p[3] if p else None})
    return out


def _twitch_login_state() -> dict:
    """Is the owner's Twitch login connected, and how many Twitch channels have a follower count (the viewbot test)."""
    try:
        u = store.kv_get("twitch_user") or {}
        u = json.loads(u) if isinstance(u, str) else u
        with store.reading():
            n, f, t = store.conn().execute("SELECT COUNT(*), SUM(followers IS NOT NULL), SUM(btype IS NOT NULL) FROM ch_profile "
                                           "WHERE sid LIKE 'twitch:%'").fetchone()
        from tracker import profiles
        return {"connected": bool((u or {}).get("refresh")), "device": _TWDEV.get("status"), "profiles": n or 0,
                "with_followers": f or 0, "with_type": t or 0, "reader": profiles.STATUS, "sample": _twitch_sample()}
    except Exception as e:
        return {"error": str(e)[:80]}


def _health() -> dict:
    """Where the tracker is right now: scans, the write lock, the database log, disk, memory, what each busy thread is
    doing, and the latest warnings. No secrets and no data."""
    import shutil, threading as th
    from tracker import scene as sc_
    now = time.time()
    db = store.DB_PATH
    wal = os.path.getsize(db + "-wal") if os.path.exists(db + "-wal") else 0
    du = shutil.disk_usage(os.path.dirname(db) or ".")
    mem = {}
    try:
        for ln in open("/proc/meminfo"):
            k, v = ln.split(":")
            if k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
                mem[k] = int(v.split()[0]) // 1024
    except Exception:
        pass
    cyc = dict(sc_.CYCLE)
    frames, names = sys._current_frames(), {t.ident: t.name for t in th.enumerate()}
    busy, minute_at, fast_at = [], [], []
    for tid, f in frames.items():
        stack, g = [], f
        while g:
            fn = g.f_code.co_filename
            if "/tracker/" in fn:
                stack.append(f"{os.path.basename(fn)}:{g.f_lineno} {g.f_code.co_name}")
            g = g.f_back
        if stack and not any(w in stack[0] for w in ("sleep", "_health")):
            busy.append({"thread": names.get(tid, str(tid)), "at": stack[:4]})
        if names.get(tid, "") == "live-counter":
            fast_at = stack[:8]
        if "(minutely)" in names.get(tid, ""):        # the minute loop's whole path (30 Nov: sat in 'event checks'
            minute_at = stack[:12]                      # for hours; the 40 busy threads above didn't include it)
    h = dict(store.HOLDER)
    return {
        "code": api_version().get_json().get("code"), "up_min": round((now - _STARTED) / 60),
        "scan": {"last_saved_min_ago": round((now - (sc_._SCANMEM.get("saved") or sc_._SCANMEM.get("ts") or 0)) / 60, 1),
                 "running_for_s": round(now - cyc["started"]) if cyc.get("running") else 0,
                 "last_took_s": cyc.get("took"), "live": cyc.get("live"), "fetch_s": cyc.get("fetch_s"),
                 "store_s": cyc.get("store_s"), "parts": cyc.get("parts"), "overloaded": sc_.overloaded()},
        "write_lock": {"held_s": round(now - h["at"], 1), "by": h.get("where"), "thread": h.get("thread")} if h.get("at") else "free",
        "wal_emergency": __import__("tracker.store", fromlist=["x"]).EMERG,
        "wal_mb": round(wal / 1e6), "db_mb": round(os.path.getsize(db) / 1e6) if os.path.exists(db) else 0,
        "disk_free_gb": round(du.free / 1e9, 1), "disk_used_pct": round(100 * du.used / du.total), "disk_guard": __import__("tracker.backup", fromlist=["x"])._GUARD,
        "disk_use_mb": __import__("tracker.backup", fromlist=["x"]).usage(),
        "memory_mb": mem, "load": os.getloadavg(), "open_files": _open_files(),
        "youtube_2s": sc_._YTF.get("last"),
        "video_index": __import__("tracker.vsearch", fromlist=["x"]).health(),
        "coverage": __import__("tracker.coverage", fromlist=["x"]).health(),
        "search_index": {"channels": len(__import__("tracker.scene", fromlist=["x"])._SIDX.get("rows") or []),
                         "built_min_ago": round((now - (__import__("tracker.scene", fromlist=["x"])._SIDX.get("ts") or 0)) / 60),
                         "failed": __import__("tracker.scene", fromlist=["x"])._SIDX.get("failed", 0),
                         "busy": __import__("tracker.scene", fromlist=["x"])._SIDX.get("busy"),
                         "read": __import__("tracker.scene", fromlist=["x"])._SIDX.get("read", 0)},
        "game_hw": __import__("tracker.scene", fromlist=["x"]).GAME_HW_STATUS,
        "tracker_memory": __import__("tracker.scene", fromlist=["x"]).MEM_STATUS,
        "restarts": __import__("tracker.autoupdate", fromlist=["x"]).RESTARTS,   # why it restarted, newest first
        "mem_restart": store.kv_get("mem_restart_last"),          # the last restart for low memory, and what held it
        "cat_timing": __import__("tracker.scene", fromlist=["x"]).CAT_TIMING,
        "refile": __import__("tracker.scene", fromlist=["x"]).REFILE_STATUS,
        "rank_days_warm": __import__("tracker.ranks", fromlist=["x"]).WARM_STATUS,
        "rankings": {"updated_min_ago": round((now - (__import__("tracker.ranks", fromlist=["x"])._R.get("at") or 0)) / 60),
                     **{k: (round((now - v) / 60) if k in ("started", "done", "failed") and v else v)
                        for k, v in __import__("tracker.ranks", fromlist=["x"]).STATUS.items()}},
        "chat_lang": _chat_lang(),
        "twitch_login": _twitch_login_state(),
        "daily_csv": store.kv_get("ev_csv_last"),
        "report_zip": store.kv_get("report_zip_last"),
        "datarepo": _datarepo_status(),
        "ranks_dropped": _dropped_counts(),
        "orgs": __import__("tracker.orgs", fromlist=["x"]).health(),
        "minutely": dict(__import__("tracker.events", fromlist=["x"]).MINUTE),
        "autoupdate": dict(__import__("tracker.autoupdate", fromlist=["x"]).LAST),
        "fixes": {"scene_sync": store.kv_get("ev_scene_sync_last"), "scene_sync_err": store.kv_get("ev_scene_sync_err"),
                  "lp_dates": _memo_val("lp_dates", 600, __import__("tracker.events", fromlist=["x"]).lp_dates_check),
                  "ffws_plan": store.kv_get(__import__("tracker.scanfix", fromlist=["x"]).PLAN),
                  "ffws_done": store.kv_get(__import__("tracker.scanfix", fromlist=["x"]).DONE),
                  "cegc": store.kv_get("fix_cegc_3nov_v1"), "error": store.kv_get("fix_err"),
                  "cegc_clean": store.kv_get("fix_cegc_clean_plan2"), "cegc_clean_done": store.kv_get("fix_cegc_clean_v1"), "gpaff_add": store.kv_get("fix_gpaff_add_v1"), "evfix": __import__("tracker.evfix", fromlist=["x"]).health(), "cegc_clean_progress": store.kv_get("fix_cegc_clean_plan2:progress"),
                  "jobs": __import__("tracker.scanfix", fromlist=["x"]).jobs_status()},
        "lifetime_videos": __import__("tracker.deep", fromlist=["x"]).LIFE,
        "platform_probe": store.kv_get("plat_probe"),
        "tiktok": __import__("tracker.tiktok", fromlist=["x"]).status(),
        "liquipedia": {w: v for w, v in __import__("tracker.liquipedia", fromlist=["x"]).STATUS.items()
                       if w in ("crossfire", "deltaforce") or v.get("error")},
        "tour_lists_rest_h": round(__import__("tracker.liquipedia", fromlist=["x"]).cool_left() / 3600, 1),
        "tour_search": __import__("tracker.scene", fromlist=["x"])._TOURQ["stats"],     # channels found per tournament
        "tour_fix": store.kv_get("scene_fix_tours_28nov_c") or store.kv_get("scene_fix_tours_err"),   # one-time tournament clean-up   # channels whose every past video is in   # the last weekly / monthly data zip: size, parts, result   # the last daily CSV to the owner's Telegram bot: file and result
        "on_air": [{"event": k, "vid": v, "channel": x.get("channel"), "title": (x.get("title") or "")[:80]}   # what
                   for k, d in list(__import__("tracker.events", fromlist=["x"])._LIVE.items())      # holds the
                   for v, x in list(d.items()) if x.get("kind") == "official"][:10],                 # auto-update
        "minutely_at": minute_at,
        "live_counter": (lambda e: {**e.FASTLOOP, "beat": round(now - e.FASTLOOP["beat"], 1) if e.FASTLOOP["beat"] else None,
                                    "at": fast_at})(__import__("tracker.events", fromlist=["x"])),   # beat: seconds since
        "busy_threads": busy[:40],
        "page_errors": dict(sorted(list(PAGE_ERR.items()), key=lambda kv: -kv[1][0])[:10]),
        "recent": [f"{time.strftime('%H:%M:%S', time.gmtime(t))}Z {s}" for t, s in list(sys.stdout.lines)[-40:]]
                  if isinstance(sys.stdout, _Tee) else [],
    }


def _datarepo_status():
    try:
        from tracker import datarepo
        return datarepo.status()
    except Exception as e:
        return {"error": str(e)[:150]}


@app.route("/api/health")
def api_health():
    from tracker import events as ev_
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo
    d = _dt.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
    used = ev_._YTQ["n"] if ev_._YTQ["day"] == d else (ev_.store.kv_get("ytq") or {}).get(d, 0)
    fresh = sum(1 for x in list(ev_._APIL.values()) if time.time() - x[0] < ev_.API_LIVE_TTL and isinstance(x[1], int))
    return _json({**_swr("health", 10, _health), "yt_quota": {"used": used, "limit": ev_.YT_QUOTA, "api_live_counts": fresh}})


@app.route("/admin/health")
def admin_health():
    """Owner, 14 Dec: "why the health page looking like shit". The status in plain words (tracker/tools.py); the old
    technical page is /admin/health/raw. Anyone else gets the raw page as before (it reads the public /api/health)."""
    if _owner():
        from tracker import tools
        k = "" if _auth.is_admin() else request.args.get("key", "")
        from tracker import adminpage
        me = _auth.user() if _auth.ENABLED else None
        return _admin_page(Response(adminpage.page("health", "Health", tools.health_page(_swr("health", 15, _health, 10 ** 9), k), me, k),
                                    mimetype="text/html"))
    return Response(_HEALTH_PAGE, mimetype="text/html")


@app.route("/admin/health/raw")
def admin_health_raw():
    r = Response(_HEALTH_PAGE, mimetype="text/html")
    return _admin_bar(r, "health") if _owner() else r


def _admin_bar(r, tab):
    """The portal's top bar on the older owner pages (Traffic, Health, Predict & Win), so they are one place."""
    from tracker import adminpage
    key = "" if _auth.is_admin() else request.values.get("key", "")
    bar = adminpage.page(tab, "", "", _auth.user() if _auth.ENABLED else None, key)
    top = bar[bar.index('<div class="top">'):bar.index("<main>")]
    css = ("<style>.lgeadm{all:initial;display:block;font:14px/1.5 Figtree,system-ui,sans-serif;margin:0 0 16px}"
           ".lgeadm .top{border-bottom:1px solid #1d1d28;background:#0a0a10}.lgeadm .in{max-width:1160px;margin:0 auto;padding:12px 20px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}"
           ".lgeadm .brand{color:#b6f23a;font-weight:800;letter-spacing:.05em;text-decoration:none;text-transform:uppercase}.lgeadm .tag{font-size:11px;font-weight:700;color:#0b0b12;background:#b6f23a;padding:2px 6px;border-radius:4px}"
           ".lgeadm .tabs{display:flex;gap:4px;overflow-x:auto}.lgeadm .tabs a{padding:7px 12px;border-radius:8px;text-decoration:none;color:#8d8ca3;font-weight:600;white-space:nowrap}"
           ".lgeadm .tabs a.on{color:#0b0b12;background:#b6f23a}.lgeadm .who{margin-left:auto;color:#8d8ca3;font-size:13px;display:flex;gap:10px;align-items:center}.lgeadm .who img{width:26px;height:26px;border-radius:50%}"
           ".lgeadm .btn{background:#15151e;border:1px solid #2a2a38;color:#fff;border-radius:9px;padding:6px 12px;text-decoration:none;font-weight:600;font-size:13px}"
           "@media(max-width:600px){.lgeadm .hide{display:none}}</style>")
    h = r.get_data(as_text=True)
    i = h.find("<body")
    if i >= 0:
        j = h.find(">", i) + 1
    else:                                       # a page with no <body> tag (Health): after its styles
        j = h.find("</style>") + 8 if "</style>" in h else 0
    r.set_data(h[:j] + css + f'<div class="lgeadm">{top}</div>' + h[j:])
    return r


_HEALTH_PAGE = r"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Tracker health</title><style>body{background:#0e0e14;color:#e8e8f0;font:14px/1.45 system-ui;margin:16px;max-width:1000px}
h1{font-size:20px}.k{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:10px}.c{background:#16161f;border:1px solid #2a2a3a;
border-radius:10px;padding:10px}.c b{display:block;font-size:22px}.bad{border-color:#ff5d5d}.bad b{color:#ff5d5d}.ok b{color:#b6f23a}
pre{background:#16161f;border:1px solid #2a2a3a;border-radius:10px;padding:10px;white-space:pre-wrap;font-size:12px}</style>
<h1>Tracker health <span id=t style="font-size:13px;color:#8d8ca3"></span></h1><div class=k id=k></div><h3>Busy threads</h3><pre id=b></pre>
<h3>Recent warnings (UTC)</h3><pre id=r></pre><script>
const card=(n,v,bad)=>`<div class="c ${bad?'bad':'ok'}">${n}<b>${v}</b></div>`;
async function go(){try{const d=await fetch('/api/health',{cache:'no-store'}).then(r=>r.json());const s=d.scan,w=d.write_lock;
document.getElementById('k').innerHTML=card('Last scan saved',s.last_saved_min_ago+' min ago',s.last_saved_min_ago>8)
+card('Scan running for',s.running_for_s+' s',s.running_for_s>480)+card('Last scan took',(s.last_took_s??'-')+' s',s.last_took_s>400)
+card('Write lock',w==='free'?'free':w.held_s+' s · '+w.by,w!=='free'&&w.held_s>5)+card('Database log (WAL)',d.wal_mb+' MB',d.wal_mb>1500)
+card('Disk free',d.disk_free_gb+' GB',d.disk_free_gb<5)+card('Memory free',(d.memory_mb.MemAvailable||0)+' MB',(d.memory_mb.MemAvailable||0)<2000)
+card('Load (1 min)',d.load[0].toFixed(1),d.load[0]>6)+card('YouTube 2s round',d.youtube_2s?d.youtube_2s.took+' s · '+d.youtube_2s.errs+' errors':'-',d.youtube_2s&&d.youtube_2s.errs>5)
+card('Code',d.code+' · up '+d.up_min+' min',false);
document.getElementById('b').textContent=d.busy_threads.map(x=>x.thread+'\n   '+x.at.join('\n   ')).join('\n');
document.getElementById('r').textContent=d.recent.slice().reverse().join('\n');document.getElementById('t').textContent='updated '+new Date().toLocaleTimeString()}
catch(e){document.getElementById('t').textContent='no answer: '+e}}go();setInterval(go,5000)</script>"""


@app.route("/api/version")
def api_version():
    """Which code is running and which one-time repairs have finished (public: no secrets, no data)."""
    sha = _code()
    rep = {k: bool(store.kv_get(k)) for k in ("g6_peaks_v2", "g6_peaks_v1", "g6_unnews_v1", "g6_unfile_v1", "g6_cards_v1")}
    return _json({"code": sha, "started": _STARTED, "repairs": rep})


_STARTED = time.time()


def _open_files() -> dict:
    """Open file handles now and the limit (28 Nov: the site stopped answering at the limit)."""
    try:
        import resource
        return {"n": len(os.listdir("/proc/self/fd")), "limit": resource.getrlimit(resource.RLIMIT_NOFILE)[0]}
    except Exception:
        return {}


@app.route("/api/sweep")
def api_sweep():
    """Launch sweep status: which games are swept and how many streams each source found (no secrets)."""
    from tracker import scene
    return _json({**scene.sweep_status(), "yt_fast": scene._YTF.get("last"),
                  "yt_fast_set": {"global": scene.YT_FAST_N, "india": scene.YT_FAST_IN, "mid": scene.YT_MID_N}})


@app.route("/api/tours")
def api_tours():
    """/api/tours?region=global|in: tournaments on now (this site's trackers, Liquipedia's, all channels together)."""
    from tracker import scene
    region = request.args.get("region", "global")
    region = region if region in ("global", "in") else "global"
    return _memo(f"/api/tours:{region}", 15, _jdump(lambda: scene.tours_overview(region)), "application/json")


def _scene_args():
    from tracker import scene
    cat = request.args.get("cat", "")
    cat = cat if __import__("re").fullmatch(r"[a-z0-9-]{1,40}", cat) and scene.category_name(cat) else ""
    region = request.args.get("region", "in")
    sec = request.args.get("sec", "")
    return cat, region if region in scene.REGIONS else "in", sec if sec in scene.SECTION_NAMES else ""


def _sec_page(sec, region):
    from tracker import scene, scenepage
    if sec not in scene.SECTION_NAMES:
        return Response("Not found", status=404, mimetype="text/plain")
    return _memo(f"/s/{region}/{sec}", 300, lambda: scenepage.build_html(region=region, sec=sec), "text/html")


@app.route("/s/<sec>")
def section(sec):
    """A section worldwide: /s/gaming, /s/esports, /s/irl, /s/just-chatting, /s/news ..."""
    return _sec_page(sec, "global")


@app.route("/india/s/<sec>")
def section_india(sec):
    return _sec_page(sec, "in")


_LSTAT = {}         # (region, section, category) -> {sid: (what a row shows besides its numbers, since when)}
LIVE_STATIC = ("platform", "name", "url", "logo", "game", "title", "section")
LITE_FULL_S = 90     # a stream new or changed in the last 90 s comes whole; the rest as numbers only


def _live_lite(key, d: dict) -> dict:
    """Owner, 24 Dec: "site takes too long to load". The 2-second poll sent 300 streams whole every time (173 KB,
    56 KB gzipped: titles 40 KB, logos 37 KB, almost never changing): ~1.7 MB a minute and a 173 KB parse on a phone
    every 2 s. lite=1: numbers only for streams the page already has (it keeps their name, title and logo)."""
    now = time.time()
    seen = _LSTAT.setdefault(key, {})
    out = []
    for r in d.get("live") or []:
        st = tuple(r.get(k) for k in LIVE_STATIC)
        was = seen.get(r["sid"])
        if not was or was[0] != st:
            was = seen[r["sid"]] = (st, now, now)
        else:
            seen[r["sid"]] = (st, was[1], now)
        out.append(r if now - was[1] < LITE_FULL_S else {k: v for k, v in r.items() if k not in LIVE_STATIC})
    if len(seen) > 3000:
        for sid in [s for s, v in seen.items() if now - v[2] > 3600]:
            seen.pop(sid, None)
    return {**d, "live": out, "lite": 1}


@app.route("/api/scene/live")
def scene_live():
    """The 2-second part: totals, platforms, live categories, tournaments, live streams (lite=1: see _live_lite)."""
    from tracker import scene
    cat, region, sec = _scene_args()
    if request.args.get("lite") == "1":
        key = (region, sec, cat)
        return _memo(f"/api/scene/live:{region}:{sec}:{cat}:lite", 1.5,
                     _jdump(lambda: _live_lite(key, scene.live_data(cat, region, sec))), "application/json")
    return _memo(f"/api/scene/live:{region}:{sec}:{cat}", 1.5, _jdump(lambda: scene.live_data(cat, region, sec)),
                 "application/json")


@app.route("/api/scene")
@app.route("/india/data")
def india_data():
    from tracker import scene
    per = request.args.get("period", "today")
    per = per if per in scene.PERIODS else "today"
    cat, region, sec = _scene_args()
    return _memo_quick(f"/api/scene:{region}:{sec}:{per}:{cat}", 20, _jdump(lambda: scene.data(per, cat, region, sec)),
                       lambda old: scene.quick_data(per, cat, region, sec, old))


@app.route("/api/search")
def scene_search():
    """Any streamer ever seen live, plus games/categories: /api/search?q=mortal&region=global"""
    from tracker import scene
    q = (request.args.get("q") or "").strip().lower()[:60]
    region = request.args.get("region", "global")
    region = region if region in scene.REGIONS else "global"
    kind = request.args.get("type", "all")
    kind = kind if kind in ("all", "channels", "live", "videos", "shorts", "recent") else "all"
    when = request.args.get("when", "")
    when = when if when in scene.WHEN else ""
    prio = "popularity" if request.args.get("prio") == "popularity" else "relevance"
    return _memo(f"/api/search:{region}:{q}:{kind}:{when}:{prio}", 20,
                 _jdump(lambda: scene.search(q, region, kind=kind, when=when, prio=prio)), "application/json")


# ---------- media kits, shortlist, data API (tracker/kit.py) ----------

def _sid_ok(sid):
    return bool(__import__("re").fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid or ""))


def _maker() -> bool:
    """Who may make share cards and media kits: the owner (admin), or everyone when sign-in is off."""
    return not _auth.ENABLED or _auth.is_admin() or _key_ok()


@app.route("/kit/<path:sid>")
@app.route("/india/kit/<path:sid>")
def kit_page(sid):
    from tracker import kit, scene
    if not _sid_ok(sid):
        return Response("Not found", status=404, mimetype="text/plain")
    with __import__("tracker").store.reading():
        row = scene._db().execute("SELECT name FROM sc_channels WHERE sid=?", (sid,)).fetchone()
    if not row:
        return Response("Not found", status=404, mimetype="text/plain")
    if not _maker():                          # media kits are made by the team on request (owner, 29 Nov)
        r = Response(_ask_page(sid, row[0] or sid, "Media kit"), mimetype="text/html")
        r.headers["Cache-Control"] = "private, no-store"
        return r
    return _memo(f"/kit/{sid}", 300, lambda: kit.kit_html(sid, row[0] or sid), "text/html")


def _ask_page(sid: str, name: str, what: str) -> str:
    """The media kit's place for everyone but the owner: request it (signed in) or sign in / DM."""
    import html as _h
    u = _auth.user() if _auth.ENABLED else None
    nx = _h.escape(request.full_path.rstrip("?"))
    act = (f'<button class="b p" id="rq">Request the {_h.escape(what.lower())}</button><p class="m" id="ok"></p>' if u else
           f'<a class="b p" href="/signin?next={nx}">Sign in to request it</a>')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>{_h.escape(name)} media kit | {_h.escape(eventpage_brand())}</title>
<style>body{{margin:0;background:#0b0b12;color:#eeeef5;font:16px/1.5 "Barlow",system-ui,sans-serif}}.w{{max-width:520px;margin:0 auto;padding:48px 20px}}
h1{{font:700 30px/1.1 "Barlow Condensed",sans-serif;letter-spacing:.02em;margin:0 0 10px;text-transform:uppercase}}.k{{color:#b6f23a;font:700 13px "Barlow Condensed",sans-serif;letter-spacing:.12em}}
.b{{display:block;text-align:center;padding:14px;margin:12px 0 0;font:700 16px "Barlow Condensed",sans-serif;letter-spacing:.08em;text-decoration:none;border:1px solid #2a2a38;color:#eeeef5;background:#15151e;cursor:pointer;width:100%;box-sizing:border-box}}
.p{{background:#b6f23a;border-color:#b6f23a;color:#0b0b12}}.m{{color:#a9a8be;font-size:14px}}a{{color:#b6f23a}}</style></head><body><div class="w">
<div class="k">{_h.escape(what.upper())}</div><h1>{_h.escape(name)}</h1>
<p class="m">Media kits and share cards are made by the letsgrowesports team. {"Tap below and we'll send it to your email." if u else "Sign in and request it, or DM us on Instagram and we'll send it to you."}</p>
{act}<a class="b" href="https://ig.me/m/letsgrowesports" target="_blank" rel="noopener">DM @letsgrowesports</a>
<a class="b" href="/india/ch/{_h.escape(sid)}">Back to the channel</a></div>
<script>var b=document.getElementById('rq');if(b)b.onclick=function(){{b.disabled=true;fetch('/api/statreq',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{sid:{json.dumps(sid)},name:{json.dumps(name)},what:{json.dumps(what)},page:location.pathname}})}})
.then(function(r){{return r.json()}}).then(function(j){{document.getElementById('ok').textContent=j.ok?"Requested. We'll email it to "+j.email+" soon.":(j.error||'Try again later.');b.style.display=j.ok?'none':''}}).catch(function(){{b.disabled=false}})}}</script></body></html>"""


def eventpage_brand():
    from tracker import eventpage
    return eventpage.BRAND


@app.route("/api/statreq", methods=["POST"])
def api_statreq():
    """A signed-in person asks for a share card / media kit (they can't make them: owner, 29 Nov)."""
    from tracker import statreq
    u = _auth.user() if _auth.ENABLED else None
    if not u or not u["email"]:
        return Response('{"ok":false,"error":"Sign in first."}', status=401, mimetype="application/json")
    j = request.get_json(silent=True) or {}
    sid = str(j.get("sid") or "")
    sid = sid if __import__("re").fullmatch(SID_RX, sid) else ""
    ok = statreq.add(u["email"], u["name"] or "", sid, str(j.get("name") or "")[:160], str(j.get("what") or "Share card")[:60],
                     str(j.get("page") or "")[:300])
    return _json({"ok": ok, "email": u["email"]} if ok else {"ok": False, "error": "That's a lot of requests today. DM @letsgrowesports."})


@app.route("/admin/requests")
def admin_requests():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import statreq
    return _admin_page(Response(statreq.page_html(_auth.user() if _auth.ENABLED else None,
                                                  "" if _auth.is_admin() else request.args.get("key", "")), mimetype="text/html"))


@app.route("/admin/requests/done", methods=["POST"])
def admin_requests_done():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import statreq
    try:
        statreq.mark(int(request.form.get("id", "0")), request.form.get("done") == "1")
    except ValueError:
        pass
    k = request.args.get("key", "")
    return redirect("/admin/requests" + (f"?key={k}" if k and not _auth.is_admin() else ""))


@app.route("/shortlist")
def shortlist_page():
    from tracker import kit
    return _memo("/shortlist", 3600, kit.shortlist_html, "text/html")


@app.route("/api/docs")
def api_docs():
    from tracker import kit
    return _memo("/api/docs", 3600, kit.docs_html, "text/html")


@app.route("/api/kit")
def api_kit():
    from tracker import kit
    sid = request.args.get("sid", "")
    if not _sid_ok(sid):
        return Response('{"error":"bad sid"}', status=400, mimetype="application/json")
    if not _maker():
        return _json({"locked": {"what": "kit"}})
    return _memo(f"/api/kit:{sid}", 600, _jdump(lambda: kit.data(sid)), "application/json")


def _v1(build):
    """Data API: key check, daily limit, JSON."""
    from tracker import kit
    key = request.headers.get("X-API-Key") or request.args.get("key") or ""
    ok, used, limit, _ = kit.key_check(key)
    if not ok:
        msg = "daily limit reached" if limit else "missing or invalid API key (see /api/docs)"
        return Response(json.dumps({"error": msg}), status=429 if limit else 401, mimetype="application/json")
    try:
        body = json.dumps(build(), separators=(",", ":"))
    except ValueError as e:
        return Response(json.dumps({"error": str(e)}), status=400, mimetype="application/json")
    r = Response(body, mimetype="application/json")
    r.headers["X-Calls-Today"], r.headers["X-Calls-Limit"] = str(used), str(limit)
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/v1/creator")
def v1_creator():
    from tracker import kit
    sid = request.args.get("sid", "")

    def build():
        if not _sid_ok(sid):
            raise ValueError("bad sid")
        return kit.data(sid) or {"error": "not found"}
    return _v1(build)


@app.route("/api/v1/rankings")
def v1_rankings():
    from tracker import ranks
    g = request.args.get

    def build():
        plat = g("platform", "youtube")
        if plat not in ("youtube", "twitch", "kick") or g("metric", "vday") not in ranks.METRICS + ranks.PMETRICS:
            raise ValueError("bad platform or metric")
        return ranks.top(plat, g("metric", "vday"), (g("country", "") or "")[:2].upper(), g("category", "")[:60],
                         limit=max(1, min(1000, int(g("limit") or 100))), game=g("game", "")[:60])
    return _v1(build)


@app.route("/api/v1/streamers")
def v1_streamers():
    from tracker import scene
    g = request.args.get
    re_ = __import__("re")

    def build():
        return scene.rankings(region=g("region", "global"), metric=g("metric", "hw"), period=g("period", "day"),
                              date=g("date", "") if re_.fullmatch(r"\d{4}-\d{2}-\d{2}", g("date", "")) else "",
                              cat=g("cat", "") if re_.fullmatch(r"[a-z0-9-]{0,40}", g("cat", "")) else "",
                              country=(g("country", "") or "")[:2].upper(),
                              platform=g("platform", "") if g("platform", "") in ("youtube", "kick", "twitch", "tiktok") else "")
    return _v1(build)


@app.route("/api/v1/live")
def v1_live():
    from tracker import scene
    region = request.args.get("region", "global")
    region = region if region in scene.REGIONS else "global"
    return _v1(lambda: scene.data("today", "", region, ""))


@app.route("/api/v1/search")
def v1_search():
    from tracker import scene
    q = (request.args.get("q") or "").strip().lower()[:60]
    return _v1(lambda: scene.search(q, "global"))


@app.route("/api/deep")
def api_deep():
    """A channel's metrics and where it stands among peers, history by month since January, best-performing
    recent videos and top comments: /api/deep?sid=yt:UC..."""
    import re as _re
    from tracker import deep
    sid = request.args.get("sid", "")
    if not _re.fullmatch(r"yt:UC[\w-]{22}", sid):
        return Response('{"error":"bad sid"}', status=400, mimetype="application/json")

    def build():
        perf = deep.performance(sid)
        with __import__("tracker").store.reading():
            vids = {r[0]: dict(r) for r in deep._db().execute(
                "SELECT vid, title, ts, views, likes, comments FROM yt_videos WHERE sid=? AND ts>?", (sid, time.time() - 90 * 86400))}
        best = sorted(((v, p) for v, p in perf.items() if v in vids), key=lambda x: -x[1])[:5]
        return {"standing": deep.standing(sid), "monthly": deep.monthly(sid), "since": deep.BACKFILL_FROM,
                "best": [{**vids[v], "index": p} for v, p in best], "comments": deep.top_comments(sid)}
    return _gate(f"/api/deep:{sid}", 600, build, lambda d: {"locked": _auth.lock_info("history", _auth.FREE_DAYS)})


def _dropped_counts():
    """Counts only (no names): channels the follower viewbot test leaves out, all and India, and how many peaked 1K+."""
    try:
        from tracker import ranks
        L = ranks._R.get("dropped") or []
        ind = [r for r in L if r.get("india") or r.get("country") == "IN"]
        return {"all": len(L), "india": len(ind), "india_1k": sum(1 for r in ind if (r.get("peak_30d") or 0) >= 1000),
                "india_10k": sum(1 for r in ind if (r.get("peak_30d") or 0) >= 10000)}
    except Exception as e:
        return {"error": str(e)[:80]}


@app.route("/api/dropped")
def ranks_dropped():
    """Channels the follower viewbot test leaves out of the rankings, biggest 30-day peak first. Owner only (not
    public: the site never calls a channel fake). Real ones: Mark real in /admin/tools/channel. ?india=1 for India only."""
    if not _owner():
        return Response('{"error":"locked"}', status=403, mimetype="application/json")
    from tracker import ranks
    L = ranks._R.get("dropped") or []
    if request.args.get("india"):
        L = [r for r in L if r.get("india") or r.get("country") == "IN"]
    return _json({"at": ranks._R.get("at"), "n": len(L), "rows": L})


@app.route("/api/audit")
def scene_audit():
    """Every broadcast day of an audited tournament against the site's own scan (scanfix.AUDIT). Full access only."""
    if not _auth.full():
        return Response('{"error":"locked"}', status=403, mimetype="application/json")
    from tracker import scanfix
    return _json(scanfix.audit_status())


def _ask_who():
    from tracker import ask
    u = _auth.user() if _auth.ENABLED else None
    return ask.ident(u, request.cookies.get("lge_ask", ""), _auth._net(), admin=_owner())


def _ask_cookie(r, who):
    if who.get("cookie"):
        r.set_cookie("lge_ask", who["cookie"], max_age=400 * 86400, httponly=True, secure=True, samesite="Lax")
    r.headers["Cache-Control"] = "no-store, private"
    return r


@app.route("/api/ask/state")
def ask_state():
    """The Ask box before a question: on / off, questions left, the locked message (per person: never cached)."""
    from tracker import ask
    who = _ask_who()
    return _ask_cookie(Response(json.dumps(ask.state(who)), mimetype="application/json"), who)


@app.route("/api/ask", methods=["POST"])
def ask_post():
    """A question: JSON {q, region, history}. Server-sent events: status (a lookup), delta (reply text), reset (clear
    text shown before a lookup), done ({kind, text, left} or {locked} or {error})."""
    from tracker import ask
    if not request.is_json:                       # a form on another site can't post JSON without asking first
        return Response('{"error":"json only"}', status=415, mimetype="application/json")
    j = request.get_json(silent=True) or {}
    who = _ask_who()
    q, region = str(j.get("q") or "")[:400], "in" if j.get("region") == "in" else "global"
    hist = j.get("history") if isinstance(j.get("history"), list) else []
    pick = j.get("pick") if isinstance(j.get("pick"), dict) else None     # a channel tapped from "Which one did you mean?"

    def gen():
        qq = queue.Queue()
        who["abandoned"] = threading.Event()   # set when the box gives up: the answer, if it comes, isn't counted

        def work():
            try:
                fin = ask.ask(q, region, hist, who, lambda ev, d: qq.put((ev, d)), pick=pick)
            except Exception as e:
                print(f"Ask: {str(e)[:200]}")
                fin = {"error": ask.MSG_ERROR}
            qq.put(("done", fin))
        threading.Thread(target=work, daemon=True).start()
        t0, last_tool, texting = time.time(), "", False
        while True:
            # No reply text after ASK_TIMEOUT seconds: give up with a page to open instead of a frozen box (owner,
            # 8 Dec). Once text is coming, it gets up to 150 s to finish.
            wait = (150 if texting else ask.ASK_TIMEOUT) - (time.time() - t0)
            try:
                ev, d = qq.get(timeout=max(0.1, wait))
            except queue.Empty:
                who["abandoned"].set()
                url, label = ask.timeout_page(last_tool, region)
                yield f"event: done\ndata: {json.dumps({'timeout': True, 'error': ask.MSG_TIMEOUT, 'url': url, 'label': label})}\n\n"
                return
            if ev == "status":
                last_tool = d
            elif ev == "delta":
                texting = True
            yield f"event: {ev}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n"
            if ev == "done":
                return
    r = Response(gen(), mimetype="text/event-stream")
    r.headers["X-Accel-Buffering"] = "no"
    return _ask_cookie(r, who)


@app.route("/admin/ask")
def admin_ask():
    """Owner-only: the Ask box's switch, spend, usage, accuracy test and question log. 404 for anyone else."""
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import adminpage, askeval
    key = "" if _auth.is_admin() else request.values.get("key", "")
    rid = request.args.get("run", "")
    body = askeval.admin_body(key, int(rid) if rid.isdigit() else None, request.args.get("only") == "failed",
                              request.args.get("region", "in"))
    return _admin_page(Response(adminpage.page("ask", "Ask", body, _auth.user() if _auth.ENABLED else None, key),
                                mimetype="text/html"))


@app.route("/admin/ask/eval", methods=["POST"])
def admin_ask_eval():
    """Owner-only: start the accuracy test on one model in the background."""
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import askeval, ask
    mdl = request.form.get("model", "")
    file = "holdout" if request.form.get("file") == "holdout" else "main"
    if mdl in ask.PRICES and askeval.start(mdl, file) and file == "holdout":
        for hh, mm in ((0, 30), (5, 0)):      # date-05 'top streamer yesterday' again at 00:30 and 05:00 IST (owner, 7 Dec)
            askeval.schedule(mdl, "holdout", ["date-05"], askeval._next_ist(hh, mm))
    key = request.form.get("key", "")
    return redirect("/admin/ask" + (f"?key={quote(key)}" if key and not _auth.is_admin() else ""))


@app.route("/api/memdiag")
def api_memdiag():
    """What holds the tracker's memory (full access only): ?types=1 adds object counts by type (slow: seconds)."""
    if not _auth.full():
        return Response("{}", status=403, mimetype="application/json")
    from tracker import memdiag, scene
    out = {"memory": scene.mem_guard(), "sizes": memdiag.sizes()}
    if request.args.get("types"):
        out["types"] = memdiag.types()
    if request.args.get("big"):
        out["big"] = memdiag.big()
        out["row_owners"] = memdiag.row_owners()
    if request.args.get("stacks"):
        out["stacks"] = memdiag.stacks()
    return _json(out)


@app.route("/api/india/titles")
def api_india_titles():
    """Channels counted as Indian only from their titles, for review (full access only)."""
    if not _auth.full():
        return Response("{}", status=403, mimetype="application/json")
    sc_ = __import__("tracker.scene", fromlist=["x"])
    if request.args.get("sort"):
        return _json(sc_.title_hold_sort())
    if request.args.get("window"):
        a, b = (request.args.get("window") + ",").split(",")[:2]
        return _json(sc_.india_window(int(a) if a.isdigit() else 0, int(b) if b.isdigit() else int(time.time())))
    return _json(sc_.title_only_india())


@app.route("/api/india/twitch_candidates")
def api_india_twitch_candidates():
    """Twitch channels judged Indian but not yet approved for the Twitch India lists, for the daily review (full
    access only): ?limit=500."""
    if not _auth.full():
        return Response("{}", status=403, mimetype="application/json")
    lim = request.args.get("limit", "500")
    rows = __import__("tracker.ranks", fromlist=["x"]).twitch_in_candidates(int(lim) if lim.isdigit() else 500)
    return _json({"count": len(rows), "rows": rows})


@app.route("/api/refile/log")
def api_refile_log():
    """What a refile job moved (?job=pubg_india&days=30): channel, day, games, hours (full access only)."""
    if not _auth.full():
        return Response("{}", status=403, mimetype="application/json")
    d = request.args.get("days", "30")
    return _json(__import__("tracker.scene", fromlist=["x"]).refile_log(request.args.get("job", "pubg_india")[:30],
                                                                       int(d) if d.isdigit() else 30))


@app.route("/admin/refile/undo", methods=["POST"])
def admin_refile_undo():
    """Owner-only: put a refile job's logged moves back (one run, one channel, or all of the job)."""
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    run, sid = request.form.get("run", ""), request.form.get("sid", "")[:120] or None
    n = __import__("tracker.scene", fromlist=["x"]).undo_refile(request.form.get("job", "pubg_india")[:30],
                                                               int(run) if run.isdigit() else None, sid)
    return _json({"undone": n})


@app.route("/api/ask/evalrun")
def api_ask_evalrun():
    """A test run's questions, replies and the lookups' results, for checking them against the site (full access only;
    test questions only, nothing about people)."""
    if not _auth.full():
        return Response("{}", status=403, mimetype="application/json")
    from tracker import askeval
    rid = request.args.get("run", "")
    rs = askeval.runs(30)
    if not rid.isdigit():
        return _json({"runs": rs})
    return _json({"run": next((r for r in rs if r["id"] == int(rid)), None), "results": askeval.results(int(rid), tools=True)})


@app.route("/admin/ask/alias", methods=["POST"])
def admin_ask_alias():
    """Owner-only: which channel a colliding name means (Ask uses it from then on)."""
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import ask
    typed, sid = request.form.get("typed", "")[:60], request.form.get("sid", "")[:120]
    if typed and __import__("re").fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid):
        ask.set_alias(typed, sid, "owner")
    key = request.form.get("key", "")
    return redirect("/admin/ask" + (f"?key={quote(key)}" if key and not _auth.is_admin() else ""))


@app.route("/admin/ask/names", methods=["POST"])
def admin_ask_names():
    """Owner-only: count how names resolve with the current thresholds (background, a minute or two)."""
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import askeval
    askeval.name_check_start()
    key = request.form.get("key", "")
    return redirect("/admin/ask" + (f"?key={quote(key)}" if key and not _auth.is_admin() else ""))


@app.route("/api/ask/lookup")
def ask_lookup():
    """One Ask-box lookup on the live data, no model: /api/ask/lookup?tool=rankings&args={"metric":"peak"}. For checking
    the lookups against the pages (full access only; public numbers only)."""
    if not _auth.full():
        return Response('{"error":"locked"}', status=403, mimetype="application/json")
    from tracker import ask_tools
    try:
        args = json.loads(request.args.get("args") or "{}")
    except ValueError:
        return Response('{"error":"args must be JSON"}', status=400, mimetype="application/json")
    tool = (request.args.get("tool") or "")[:40]
    return _memo(f"/api/ask/lookup:{tool}:{json.dumps(args, sort_keys=True)[:500]}", 20,
                 _jdump(lambda: ask_tools.run(tool, args if isinstance(args, dict) else {})), "application/json")


@app.route("/api/syncdays")
def scene_syncdays():
    """What the tracker-to-rankings sync did each day (raised / capped / added) and the scan peaks above the tracker's it
    kept (sid, game, peak, peak_at, tracker peak, tracker first / last reading, tracker minutes). Full access only."""
    if not _auth.full():
        return Response('{"error":"locked"}', status=403, mimetype="application/json")
    from tracker import events as _ev
    from datetime import datetime as _dt, timedelta as _td
    today = _dt.now(_ev.REPORT_TZ).date()
    days = [(today - _td(days=k)).strftime("%Y-%m-%d") for k in range(1, 41)]
    return _json({d: store.kv_get(f"ev_scene_sync3:{d}") for d in days})


@app.route("/api/chdays")
def scene_chdays():
    """A channel's stored daily rows as the rankings read them (sc_daily: day, game, peak, minutes, hours watched) and
    whether each peak counts (the rankings drop a peak from under 10 minutes live, or 8x+ the row's average). Cheap:
    /api/channel builds the whole page and took over 100 s for Snax (1 Dec). Visitors: the last 7 days."""
    sid = (request.args.get("sid") or "").strip()
    if not sid or ":" not in sid:
        return Response('{"error":"sid"}', status=400, mimetype="application/json")
    from tracker import events as _ev
    from datetime import datetime as _dt, timedelta as _td
    n = 60 if (request.args.get("auth") == "1" and _auth.full()) else 7
    since = (_dt.now(_ev.REPORT_TZ) - _td(days=n)).strftime("%Y-%m-%d")
    with store.reading():
        rows = store.conn().execute("SELECT day, game, peak, peak_at, mins, hw FROM sc_daily WHERE sid=? AND day>=? "
                                    "ORDER BY day DESC, hw DESC", (sid, since)).fetchall()
    out = []
    for day, game, pk, pa, mn, hw in rows:
        avg = round(hw * 60 / mn) if hw and mn else None
        why = "under 10 minutes" if (mn is not None and mn < 10) else \
              "over 8x the row's average" if (hw and mn and mn >= 30 and pk and pk > 8 * hw * 60 / mn) else ""
        out.append({"day": day, "game": game, "peak": pk, "peak_at": pa, "mins": round(mn or 0), "hw": round(hw or 0),
                    "avg": avg, "counts": not why, "why": why})
    res = {"sid": sid, "days": n, "rows": out}
    td = (request.args.get("tday") or "")[:10]
    if td and n == 60:                         # the tournament tracker's own readings of this channel that day
        det = {"sid": sid}
        t = _ev._day_series(td, det).get(sid)
        res["tracker"] = {"day": td, "merged": {k: v for k, v in (t or {}).items() if k != "spans"} if t else None,
                          "streams": det.get("streams", []), "sync": store.kv_get(f"ev_scene_sync3:{td}")}
    return _json(res)


@app.route("/api/channel")
def scene_channel():
    """One channel's analytics: /api/channel?sid=yt:UC..."""
    from tracker import scene
    sid = (request.args.get("sid") or "")[:120]
    if not __import__("re").fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid):
        return Response("{}", status=404, mimetype="application/json")
    def build():
        try:
            return scene.channel(sid)
        except Exception as e:                # never leave the page on "Loading...": send what the database has
            print(f"Channel {sid}: {str(e)[:150]}")
            with __import__("tracker").store.reading():
                r = scene._db().execute("SELECT sid, platform, name, url, logo, title, game FROM sc_channels WHERE sid=?", (sid,)).fetchone()
            return {**dict(r), "now": 0, "periods": {}, "days": [], "recent": [], "ranks": [], "linked": []} if r else {}
    return _gate(f"/api/channel:{sid}", 30, build, _auth.trim_channel)   # 30 s: served stale up to 6 h while it rebuilds, kept across restarts


@app.route("/api/chlive")
def scene_chlive():
    """A live channel's viewers for its page, every 2 seconds: /api/chlive?sid="""
    from tracker import scene
    sid = (request.args.get("sid") or "")[:120]
    if not __import__("re").fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid):
        return Response("{}", status=404, mimetype="application/json")
    return _memo(f"/api/chlive:{sid}", 1.5, _jdump(lambda: scene.live_now(sid)), "application/json")


@app.route("/api/cats")
def scene_cats():
    """Games and categories, player-chart style: /api/cats?region=global|in"""
    from tracker import scene
    region = request.args.get("region", "global") if request.args.get("region") in scene.REGIONS else "global"
    rng = request.args.get("range", "24h") if request.args.get("range") in scene.CAT_RANGES else "24h"
    return _memo(f"/api/cats:{region}:{rng}", 60, _jdump(lambda: scene.categories(region, limit=200, rng=rng)), "application/json")


@app.route("/api/catmonths")
def scene_catmonths():
    """One category by month: /api/catmonths?cat=<slug>&region="""
    from tracker import scene
    region = request.args.get("region", "global") if request.args.get("region") in scene.REGIONS else "global"
    cat = request.args.get("cat", "")
    game = scene.category_name(cat) if __import__("re").fullmatch(r"[a-z0-9-]{1,60}", cat or "") else None
    if not game:
        return Response("{}", status=404, mimetype="application/json")
    return _memo(f"/api/catmonths:{region}:{game}", 600, _jdump(lambda: scene.category_months(game, region)), "application/json")


@app.route("/caticon/<sec>.svg")
def caticon_svg(sec):
    from tracker import caticon
    return Response(caticon.svg(sec), mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=604800"})


@app.route("/categories")
@app.route("/india/categories")
def categories_page():
    from tracker import catpage
    region = "in" if request.path.startswith("/india") else "global"
    return _memo(f"/categories:{region}", 300, lambda: catpage.build_html(region), "text/html")


@app.route("/sk.js")
def sharekit_js():
    """The share studio used by every page's SHARE button (tracker/sharekit.js)."""
    from tracker import sharekit
    r = Response(sharekit.JS, mimetype="text/javascript")
    r.headers["Cache-Control"] = "public, max-age=31536000, immutable" if request.args.get("v") == sharekit.VERSION else "public, max-age=300"
    return r


@app.route("/china")
def china_page():
    """China's biggest live rooms on Huya and Douyu, by each platform's popularity score: /global/china"""
    from tracker import chinapage
    return _memo("/china", 300, chinapage.build_html, "text/html")


@app.route("/api/china")
def china_api():
    """The latest Huya / Douyu read (tracker/china.py): platforms, games, esports rooms, today's biggest"""
    from tracker import china
    return _memo("/api/china", 30, _jdump(china.api), "application/json")


@app.route("/api/rank")
def scene_rank():
    """Leaderboards: /api/rank?region=global&metric=hw|peak|avg|hours&period=day|week|month&date=&cat=&country=&platform=&sec="""
    from tracker import scene
    g = request.args.get
    re_ = __import__("re")
    args = dict(region=g("region", "global"), metric=g("metric", "hw"), period=g("period", "day"),
                date=g("date", "") if re_.fullmatch(r"\d{4}-\d{2}-\d{2}", g("date", "")) else "",
                cat=g("cat", "") if re_.fullmatch(r"[a-z0-9-]{0,40}", g("cat", "")) else "",
                country=(g("country", "") or "")[:2].upper() if re_.fullmatch(r"[A-Za-z]{0,2}", g("country", "")) else "",
                platform=g("platform", "") if g("platform", "") in ("youtube", "kick", "twitch") else "",
                sec=g("sec", "") if g("sec", "") in scene.SECTION_NAMES else "")
    key = "/api/rank:" + ":".join(f"{k}={v}" for k, v in sorted(args.items()))
    if not _auth.full():                         # visitors: the channel rankings' default view only (/api/topch)
        return _json({"rows": [], "locked": _auth.lock_info("filters")})
    return _gate(key, 25, lambda: scene.rankings(**args), lambda d: _auth.trim_rows(d))


def _rank_page(region):
    from tracker import plaintext, rankpage
    path = "/india/rankings" if region == "in" else "/global/rankings"
    return _memo(f"/rankings:{region}", 300, lambda: plaintext.add(path, _meta(path, rankpage.build_html(region))), "text/html")


@app.route("/rankings")
def rankings_page():
    return _rank_page("global")


@app.route("/india/rankings")
def rankings_page_india():
    return _rank_page("in")


@app.route("/api/titles")
def api_titles():
    """Every title Indian live streams had (full access): /api/titles?q=google play arena&from=2026-12-15&to=2026-12-20"""
    from tracker import coverage
    if not _auth.full():
        return Response('{"locked":true}', mimetype="application/json")
    return _json({"titles": coverage.titles(request.args.get("q", ""), request.args.get("from", ""), request.args.get("to", ""),
                                            int(request.args.get("limit", "500") or 500))})


@app.route("/api/coverage/audit")
def api_cov_audit():
    """What a tracked event may have missed (full access): /api/coverage/audit?key=gpa (run=1: now)"""
    from tracker import coverage
    if not _auth.full():
        return Response('{"locked":true}', mimetype="application/json")
    key = request.args.get("key", "")
    a = coverage.audit(key) if request.args.get("run") == "1" else (store.kv_get(f"cov_audit:{key}") or coverage.audit(key))
    return _json(a)


@app.route("/api/lookup")
def scene_lookup():
    """Channels on YouTube, Twitch and Kick for a name, for channels this site hasn't seen live: /api/lookup?q="""
    from tracker import scene, ytextra
    q = (request.args.get("q") or "").strip()[:60]
    if len(q) < 3:
        return Response('{"youtube":[],"twitch":[],"kick":[]}', mimetype="application/json")

    def build():
        res = ytextra.keep_real(q, ytextra.lookup(q))   # no throwaway accounts, and only those get followed
        allsids = [x["sid"] for L in res.values() for x in L]
        with __import__("tracker").store.reading():
            known = {r[0] for r in scene._db().execute(
                f"SELECT sid FROM sc_channels WHERE sid IN ({','.join('?' * len(allsids)) or 'NULL'})", allsids)}
        def follow():                         # every channel found is followed from now on (daily stats); in the
            try:                              # background: it waits for the database writer (8 Dec: up to 30 s)
                ytextra.track_found(res)
            except Exception as e:
                print(f"Track found: {str(e)[:100]}")
        threading.Thread(target=follow, daemon=True, name="track-found").start()
        return {k: [{**x, "known": x["sid"] in known} for x in L] for k, L in res.items()}
    return _memo(f"/api/lookup:{q.lower()}", 600, _jdump(build), "application/json")


@app.route("/api/ytsearch")
def scene_ytsearch():
    """YouTube's channel search, for channels this site hasn't seen live: /api/ytsearch?q=garena free fire india"""
    from tracker import scene, ytextra
    q = (request.args.get("q") or "").strip()[:60]
    if len(q) < 3:
        return Response('{"channels":[]}', mimetype="application/json")

    def build():
        try:
            res = ytextra.yt_channel_search(q)
        except Exception as e:
            return {"channels": [], "error": str(e)[:80]}
        with __import__("tracker").store.reading():
            known = {r[0] for r in scene._db().execute(
                f"SELECT sid FROM sc_channels WHERE sid IN ({','.join('?' * len(res)) or 'NULL'})", [x["sid"] for x in res])}
        return {"channels": [{**x, "known": x["sid"] in known} for x in res]}
    return _memo(f"/api/ytsearch:{q.lower()}", 600, _jdump(build), "application/json")


@app.route("/api/moments")
def api_moments():
    """Sudden viewer jumps: /api/moments?region=global|in&period=today|7d|30d&game=&sid="""
    from tracker import scene as _sc
    if not _sc.MOMENTS_ON:
        return _json({"moments": [], "removed": True})   # Moments off (owner, 21 Nov); MOMENTS=1 in .env restores it
    from tracker import moments, scene
    g = request.args.get
    region = g("region", "global") if g("region") in scene.REGIONS else "global"
    period = g("period", "7d") if g("period") in ("today", "7d", "30d") else "7d"
    game, sid = (g("game") or "")[:60], (g("sid") or "")[:120]
    sort = g("sort", "views") if g("sort") in ("views", "jump", "hype", "new") else "views"
    return _memo(f"/api/moments:{region}:{period}:{game}:{sid}:{sort}", 10,
                 _jdump(lambda: moments.recent(region, period, game, sid, sort=sort)), "application/json")


def _vid_resp(body, ttl, status=200, mt="text/html"):
    r = Response(body, status=status, mimetype=mt)
    r.headers["Cache-Control"] = f"public, max-age=60, s-maxage={ttl}"
    return r


@app.route("/v/<vid>")
def video_page_root(vid):
    return redirect("/india/v/" + vid, 302)


@app.route("/global/v/<vid>")
@app.route("/india/v/<vid>")
def video_page(vid):
    """A page for every video: views over time, live viewers, where it ranks that day (owner, 12 Dec)."""
    from tracker import vidpage
    region = "in" if request.path.startswith("/india") else "global"
    vid = vid[:90]
    page, ok = vidpage._memo(f"vhtml:{region}:{vid}", 120, lambda: vidpage.video_html(vid, region))
    return _vid_resp(page, 300 if ok else 60, 200 if ok else 404)


@app.route("/api/v/<vid>")
def video_api(vid):
    from tracker import vidpage
    d = vidpage._memo("vapi:" + vid[:90], 60, lambda: vidpage.video(vid[:90]))
    return _vid_resp(json.dumps(d or {}, separators=(",", ":"), default=str), 60, 200 if d else 404, "application/json")


def _chart_day(day):
    from tracker import events as _ev
    from datetime import datetime as _dt
    today = _dt.now(_ev.REPORT_TZ).strftime("%Y-%m-%d")
    if not day:
        return today
    try:
        _dt.strptime(day, "%Y-%m-%d")
    except ValueError:
        return None
    return day if "2026-10-01" <= day <= today else None


@app.route("/charts")
def charts_root():
    return redirect("/india/charts", 302)


@app.route("/global/charts")
@app.route("/india/charts")
@app.route("/global/charts/<day>")
@app.route("/india/charts/<day>")
def charts_page(day=None):
    """Daily charts: most viewed posts, live peaks, hours watched, channel growth; every date keeps its page."""
    from tracker import vidpage
    region = "in" if request.path.startswith("/india") else "global"
    d = _chart_day(day)
    if not d:
        return redirect(("/india" if region == "in" else "/global") + "/charts", 302)
    plat = request.args.get("p", "all") if request.args.get("p") in ("all", "youtube", "twitch", "kick") else "all"
    return _vid_resp(vidpage.charts_html(d, region, plat), 120)


@app.route("/api/charts")
def charts_api():
    from tracker import vidpage
    region = "in" if request.args.get("region") == "in" else "global"
    d = _chart_day(request.args.get("day") or "")
    if not d:
        return Response('{"error":"day is YYYY-MM-DD"}', status=400, mimetype="application/json")
    plat = request.args.get("p", "all") if request.args.get("p") in ("all", "youtube", "twitch", "kick") else "all"
    data = vidpage.charts_cached(d, region, plat)
    return _vid_resp(json.dumps(data, separators=(",", ":"), default=str), 600, mt="application/json")


@app.route("/moments")
@app.route("/global/moments")
def moments_page():
    from tracker import scene as _sc
    if not _sc.MOMENTS_ON:
        return redirect("/global", 302)      # Moments off (owner, 21 Nov)
    from tracker import momentpage
    return _memo("/moments:global", 300, lambda: momentpage.build_html("global"), "text/html")


@app.route("/india/moments")
def moments_page_india():
    from tracker import scene as _sc
    if not _sc.MOMENTS_ON:
        return redirect("/india", 302)
    from tracker import momentpage
    return _memo("/moments:in", 300, lambda: momentpage.build_html("in"), "text/html")


@app.route("/api/videos")
def api_videos():
    """A YouTube channel's uploads and past live streams in a range: /api/videos?sid=yt:UC...&range=1w|1m|3m|6m|ytd|1y&kind=all|uploads|live"""
    from tracker import ytextra
    sid = (request.args.get("sid") or "")[:60]
    rng = request.args.get("range", "30d") if request.args.get("range") in ytextra.RANGES else "30d"
    vis_lock = not _auth.full()
    if vis_lock and rng not in _auth.FREE_RANGES:
        rng = "7d"                                # visitors: their last 3 videos / streams (the answer says so)
    kind = request.args.get("kind", "all") if request.args.get("kind") in ("all", "uploads", "shorts", "live") else "all"
    if not __import__("re").fullmatch(r"(yt:UC[\w-]{22}|(twitch|kick):[a-z0-9_-]{2,40})", sid):
        return Response("{}", status=404, mimetype="application/json")
    key = f"/api/videos:{sid}:{rng}:{kind}" + (":visitor" if vis_lock else "")
    r = _memo(key, 8, _jdump(lambda: _auth.trim_videos(ytextra.videos_summary(sid, rng, kind)) if vis_lock
                             else ytextra.videos_summary(sid, rng, kind)), "application/json")
    body = (_MEMO.get(key) or (0, b""))[1]
    if b'"loading":true' in body or b'"oldest":null' in body:
        r.headers["X-Short-Cache"] = "1"        # still reading the channel: don't let the CDN keep this copy
    return r


def _chat_lang() -> dict:
    """Chat-language check of Kick / Twitch channels (is the chat Indian?): reader status and how many are decided."""
    try:
        from tracker import chat, langsig
        with langsig._L:
            sids = list(langsig._C)
        v = [langsig.verdict(s_) for s_ in sids]
        return {"twitch": chat.STATUS.get("twitch"), "kick": chat.STATUS.get("kick"), "watching": len(langsig.WANT),
                "indian": v.count(True), "not_indian": v.count(False), "undecided": v.count(None)}
    except Exception as e:
        return {"error": str(e)[:100]}


@app.route("/api/topch")
def api_topch():
    """Top channels: /api/topch?platform=youtube|twitch|kick&metric=size|views|vday|v7|growth|live&country=IN&category=Gaming&game=BGMI"""
    from tracker import ranks
    g = request.args.get
    plat = g("platform", "youtube") if g("platform") in ("youtube", "twitch", "kick", "all") else "youtube"
    metric = g("metric", "size") if g("metric") in ranks.METRICS + ranks.PMETRICS else "size"
    country = (g("country") or "")[:2].upper()
    category, game = (g("category") or "")[:40], (g("game") or "")[:60]
    try:
        limit = max(10, min(1000, int(g("limit") or 100)))
    except ValueError:
        limit = 100
    d0, d1 = g("from") or "", g("to") or ""
    q = (g("q") or "").strip().lower()[:60]
    sh = g("shorts") == "1"                   # include Shorts-feed lives (owner, 6 Dec: out by default)
    if q:                                     # a channel by name, at its place in this ranking (owner, 1 Dec)
        return _topch_search(plat, (g("metric") or "peak") if d0 or d1 else metric, country, category, game, d0, d1, q, sh)
    if d0 or d1:                              # any dates (owner, 29 Nov): peak / average / hours watched only
        return _topch_range(plat, (g("metric") or "peak").split("_")[0], country, category, game, limit, d0, d1, sh)
    if not _auth.full() and not _auth.default_ranking(plat, metric, country, category, game):
        return _json({"platform": plat, "metric": metric, "rows": [], "updated": int(ranks._R.get("at") or 1), "total": 0,
                      "categories": [], "countries": [], "locked": _auth.lock_info("filters")})   # visitors: the default view only
    from tracker import scene as sc_
    # the rankings' own time is in the key: new rankings are served the moment they exist, never a copy of the old ones
    # (23 Nov: fresh rankings were ready but the page kept the pre-restart copy while the rebuild queue was busy)
    key = _topch_key(plat, metric, country, category, game, limit) + (":shorts" if sh else "")
    if not sh and len(_TOPCH_USED) < 2000 or (plat, metric, country, category, game, limit) in _TOPCH_USED:
        _TOPCH_USED[(plat, metric, country, category, game, limit)] = time.time()   # rebuilt ahead after new rankings
    hit = _MEMO.get(key)
    if hit and b'"updated":0,' in hit[1] and ranks._R["at"]:
        _MEMO.pop(key, None)                  # built before the rankings loaded: never serve that empty answer again
    r = _gate(key, 1800, lambda: ranks.top(plat, metric, country, category, limit=limit, game=game, shorts=sh),   # the key changes
                                                                                                    # with new rankings
              lambda d: _auth.trim_rows(d))
    if b'"updated":0,' in (_MEMO.get(key) or (0, b""))[1]:
        _MEMO.pop(key, None)                  # rankings not loaded yet: don't keep it here or at Cloudflare (22 Nov: 0 channels for hours)
        r.headers["X-Short-Cache"] = "1"
    return r


def _topch_search(plat, metric, country, category, game, d0, d1, q, sh=False):
    """The whole ranking, then the channels whose name (or id) has q, with their real place. Members only."""
    from tracker import ranks
    if not _auth.full():
        return _json({"platform": plat, "metric": metric, "rows": [], "total": 0, "updated": int(ranks._R.get("at") or 1),
                      "categories": [], "countries": [], "locked": _auth.lock_info("filters")})
    if d0 or d1:
        from tracker import events
        from datetime import datetime as _dt
        b = min(d1, _dt.now(events.REPORT_TZ).strftime("%Y-%m-%d"))
        base = (metric or "peak").split("_")[0]
        base = base if base in ranks.RANGE_BASES + ranks.MONTH_BASES else "peak"
    want = lambda r: q in (r.get("name") or "").lower() or q in r["sid"].lower()   # only the matches are built
    if d0 or d1:
        d = ranks.top_range(plat, base, country, category, d0, b, limit=200, game=game, shorts=sh, want=want)
    else:
        d = ranks.top(plat, metric, country, category, limit=200, game=game, shorts=sh, want=want)
    hits = d.get("rows") or []
    other = []                                # the same name elsewhere, and why it isn't in this list
    if len(hits) < 5:
        from tracker import scene
        seen = {r["sid"] for r in hits}
        with store.reading():
            known = scene._db().execute("SELECT sid, name, platform FROM sc_channels WHERE LOWER(name) LIKE ? LIMIT 8",
                                        (f"%{q}%",)).fetchall()
        for sid, name, pf in known:
            if sid in seen:
                continue
            r = ranks._R["rows"].get(sid)
            if not r:
                why = "not in the rankings: no live stream to 10+ viewers on record (the rankings are streamers only)"
            elif plat != "all" and r["platform"] != plat:
                why = f"on {r['platform'].title()}"
            elif country and r["country"] != country:
                why = f"ranked under {r['country_name'] or 'no country'}"
            elif category and r["category"] != category:
                why = f"ranked under {r['category'] or 'no category'}"
            elif r.get("shorts_live") and not sh:
                why = "streams in the YouTube Shorts feed: shown with 'Include Shorts lives'"
            else:
                why = "no number for this metric in this period"
            other.append({"sid": sid, "name": name, "platform": pf, "why": why})
    return _json({**d, "rows": hits[:50], "matches": len(hits), "q": q, "elsewhere": other})


def _topch_range(plat, base, country, category, game, limit, d0, d1, sh=False):
    from tracker import ranks, events
    from datetime import datetime as _dt
    today = _dt.now(events.REPORT_TZ).date()
    try:
        a, b = _dt.strptime(d0, "%Y-%m-%d").date(), _dt.strptime(d1, "%Y-%m-%d").date()
    except ValueError:
        return Response('{"error":"dates are YYYY-MM-DD"}', status=400, mimetype="application/json")
    b = min(b, today)
    if a > b or (b - a).days > 400:
        return Response('{"error":"pick a start before the end, at most 400 days"}', status=400, mimetype="application/json")
    base = base if base in ranks.RANGE_BASES + ranks.MONTH_BASES else "peak"
    if not _auth.full():                      # visitors: the default view only
        return _json({"platform": plat, "metric": base + "_range", "rows": [], "updated": int(ranks._R.get("at") or 1),
                      "total": 0, "categories": [], "countries": [], "locked": _auth.lock_info("filters")})
    a, b = a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d")
    key = f"/api/topch:range:{plat}:{base}:{country}:{category}:{game}:{limit}:{a}:{b}:{int(ranks._R['at'])}:{int(sh)}"
    return _memo(key, 300 if b >= today.strftime("%Y-%m-%d") else 1800,
                 _jdump(lambda: ranks.top_range(plat, base, country, category, a, b, limit=limit, game=game, shorts=sh)), "application/json")


def _topch_key(plat, metric, country, category, game, limit):
    from tracker import ranks, scene as sc_
    return f"/api/topch:{plat}:{metric}:{country}:{category}:{game}:{limit}:{sc_.RULES_V}:{int(ranks._R['at'])}"


_TOPCH_USED = {}       # (platform, metric, country, category, game, limit) -> last asked


def _topch_views():
    """The channel-ranking views to have ready: every tab of India's rankings page (each platform, its metrics, 24 h /
    7 / 30 days) and the world's default ones, plus any view someone opened in the last 3 days."""
    out = []
    for c in ("IN", ""):
        for plat, cat, bases in (("all", "", ("peak", "avg", "live")), ("youtube", "Gaming", ("views", "subs", "peak", "avg", "live")),
                                 ("kick", "", ("peak", "avg", "live", "views", "subs")), ("twitch", "", ("peak", "avg", "live", "views", "subs"))):
            for b in bases:
                for p in (("24h", "7d", "30d") if c else ("7d",)):
                    out.append((plat, f"{b}_{p}", c, cat, "", 100))
    now = time.time()
    out += [v for v, t in sorted(_TOPCH_USED.items(), key=lambda kv: -kv[1]) if now - t < 3 * 86400 and v not in out][:300]
    return out


def _warm_rankings_once(at, wait=20) -> int:
    """Build every view of the rankings `at` that isn't built yet and drop the older rankings' copies. -1 when newer
    rankings arrived meanwhile (start over), else how many views were built."""
    from tracker import ranks, scene
    n = 0
    for v in _topch_views():
        if int(ranks._R.get("at") or 0) != at:
            return -1                             # newer rankings arrived: start over with those
        while wait and scene.overloaded():
            time.sleep(wait)
        key = _topch_key(*v)
        lock = _MLOCK.setdefault(key, threading.Lock())
        try:
            with lock:
                if key not in _MEMO:
                    plat, metric, country, category, game, limit = v
                    _MEMO_TTL[key] = 1800
                    _memo_build(key, _jdump(lambda: ranks.top(plat, metric, country, category, limit=limit, game=game)))
                    n += 1
        except Exception as e:
            print(f"Rankings warm {v[:3]}: {str(e)[:100]}")
            continue
        old = key.rsplit(":", 1)[0] + ":"
        for k in [k for k in list(_MEMO) if k.startswith(old) and not k.startswith(key)]:
            _MEMO.pop(k, None)                    # the previous rankings' copy (and its visitor version)
            _MLOCK.pop(k, None)
        if wait:
            time.sleep(0.3)
    return n


def _warm_rankings():
    """Owner, 29 Nov: "the rankings or change of tabs takes a lot of time to load". Each new set of rankings (about
    every 30 minutes) gets new cache keys, so every tab was built from scratch the first time someone opened it.
    Now each view is built in the background right after new rankings exist, one at a time, pausing while the
    server is behind; the old copies are dropped as their new ones are ready."""
    from tracker import ranks
    time.sleep(60)
    done_at = None
    while True:
        try:
            at = int(ranks._R.get("at") or 0)
            if at and at != done_at:
                t0 = time.time()
                try:                                  # today's and yesterday's rankings (Ask: 'top streamer yesterday')
                    ranks.warm_days()
                except Exception as e:
                    print(f"Day warm: {str(e)[:120]}")
                try:                                  # Ask's most asked rankings lists
                    __import__("tracker.ask_tools", fromlist=["x"]).warm_top()
                except Exception as e:
                    print(f"Ask rankings warm: {str(e)[:120]}")
                n = _warm_rankings_once(at)
                if n >= 0:
                    done_at = at
                    try:                              # channel pages' and share cards' live-list ranks
                        ranks.live_ranks_build(at)
                    except Exception as e:
                        print(f"Live ranks: {str(e)[:120]}")
                    try:                              # last month for the date view (monthly recaps)
                        ranks.warm_last_month()
                    except Exception as e:
                        print(f"Range warm: {str(e)[:120]}")
                    if n:
                        print(f"Rankings warm: {n} views built in {time.time() - t0:.0f}s")
        except Exception as e:
            print(f"Rankings warm: {str(e)[:120]}")
        time.sleep(15)


SID_RX = r"(yt:UC[\w-]{22}|(twitch|kick):[a-z0-9_-]{2,40})"


@app.route("/api/home")
def api_home():
    """Top channels today (views gained, YouTube), trending videos (last 3 days), biggest channels, for a region and
    one game (?cat=<slug>) or one YouTube category (?topic=People%20%26%20Blogs)"""
    from tracker import scene, ytextra
    region = request.args.get("region", "global") if request.args.get("region") in scene.REGIONS else "global"
    cat = request.args.get("cat", "")
    topic = request.args.get("topic", "") if request.args.get("topic") in ytextra.CATEGORIES else ""
    game = None if topic else scene.category_name(cat) if __import__("re").fullmatch(r"[a-z0-9-]{1,40}", cat or "") else None
    return _memo_quick(f"/api/home:{region}:{game}:{topic}", 120, _jdump(lambda: {
        **ytextra.home_lists(region, game or "", 50, topic), "topics": ytextra.CATEGORIES,
        "channels": ytextra.category_channels(game or "", region, 50, topic) if (game or topic) else []}),
        lambda old: {**(old or {}), "topics": ytextra.CATEGORIES, "building": True, "have": bool(old)})


@app.route("/badge/<path:sid>.svg")
def badge_svg(sid):
    """Creator badge image: /badge/yt:UC....svg?m=size&s=game (default: the channel's best rank)."""
    from tracker import badge
    re_ = __import__("re")
    if not re_.fullmatch(SID_RX, sid):
        return Response("Not found", status=404, mimetype="text/plain")
    m, s_ = (request.args.get("m") or "")[:10], (request.args.get("s") or "")[:10]
    return _memo(f"/badge:{sid}:{m}:{s_}", 1800, lambda: badge.svg(sid, m, s_), "image/svg+xml")


@app.route("/api/badges")
def api_badges():
    """The ranks a channel can show on a badge: /api/badges?sid="""
    from tracker import badge
    sid = request.args.get("sid") or ""
    if not __import__("re").fullmatch(SID_RX, sid):
        return Response("[]", mimetype="application/json")
    return _memo(f"/api/badges:{sid}", 600, _jdump(lambda: badge.options(sid)), "application/json")


@app.route("/api/compare")
def api_compare():
    """Channels side by side: /api/compare?c=yt:UC...,kick:slug&range=90d"""
    from tracker import ytextra
    re_ = __import__("re")
    sids = [x for x in (request.args.get("c") or "").split(",") if re_.fullmatch(SID_RX, x)][:4]
    if not _auth.full():                          # comparing needs a free account
        return Response(json.dumps({"locked": _auth.lock_info("compare")}), mimetype="application/json")
    if request.args.get("ranges") == "all":       # every range at once, per channel: the page switches range instantly
        return _memo(f"/api/compare-all:{','.join(sids)}", 20, _jdump(lambda: ytextra.compare_all(sids)), "application/json")
    rng = request.args.get("range", "90d") if request.args.get("range") in ytextra.RANGES else "90d"
    return _memo(f"/api/compare:{','.join(sids)}:{rng}", 30, _jdump(lambda: ytextra.compare(sids, rng)), "application/json")


@app.route("/compare")
@app.route("/india/compare")
def compare_page():
    from tracker import comparepage
    region = "in" if request.path.startswith("/india") else "global"
    return _memo(f"/compare:{region}", 300, lambda: comparepage.build_html(region), "text/html")


@app.route("/api/chevents")
def api_chevents():
    """Tournaments this channel broadcast officially, and BGMI's history for BGMI organisers: /api/chevents?sid=yt:UC..."""
    from tracker import eventpage
    sid = request.args.get("sid", "")
    if not __import__("re").fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid):
        return Response("Not found", status=404, mimetype="text/plain")
    return _memo(f"/api/chevents:{sid}", 300, _jdump(lambda: eventpage.channel_events(sid)), "application/json")


@app.route("/api/streamday")
def api_streamday():
    """A channel's live day (all its streams) for the share card: /api/streamday?sid=yt:UC...&day=2026-11-12"""
    from tracker import ytextra
    sid, day = request.args.get("sid", ""), request.args.get("day", "")
    if not __import__("re").fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid) or not __import__("re").fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return Response("Not found", status=404, mimetype="text/plain")
    return _memo(f"/api/streamday:{sid}:{day}", 120, _jdump(lambda: ytextra.stream_day(sid, day)), "application/json")


_LOGO = {}          # sid -> (time, fresh picture url or "")


def fresh_logo(sid: str) -> str:
    """A channel's current profile picture, read from the platform now (an avatar changed since we stored it leaves
    a dead link: 25 Nov, Princess Gaming showed initials). Kept a day, and written back to sc_channels."""
    from tracker import events, platforms
    hit = _LOGO.get(sid)
    if hit and time.time() - hit[0] < 86400:
        return hit[1]
    u = ""
    try:
        if sid.startswith("yt:"):
            r = events._http.get(f"https://www.youtube.com/channel/{sid[3:]}", timeout=8,
                                 headers={"User-Agent": events._UA, "Accept-Language": "en"})
            m = __import__("re").search(r'<meta property="og:image" content="([^"]+)"', r.text)
            u = __import__("re").sub(r"=s\d+.*$", "=s88-c-k-c0x00ffffff-no-rj", m.group(1)) if m else ""
        elif sid.startswith("twitch:") and platforms._keys("twitch"):
            platforms._logos.pop(sid, None)
            platforms._tw_logos([sid[7:]])
            u = platforms.logo(sid)
        elif sid.startswith("kick:"):
            platforms._logos.pop(sid, None)
            platforms._kick_page(sid[5:])
            u = platforms.logo(sid)
    except Exception as e:
        print(f"Fresh logo {sid}: {str(e)[:80]}")
    _LOGO[sid] = (time.time(), u)
    if u:
        try:
            store.write_slices("UPDATE sc_channels SET logo=? WHERE sid=?", [(u, sid)])
        except Exception:
            pass
    return u


@app.route("/api/logo")
def api_logo():
    """/api/logo?sid=yt:UC...: redirects to the channel's current picture (pages use it when a stored one fails)."""
    sid = (request.args.get("sid") or "")[:120]
    if not __import__("re").fullmatch(SID_RX, sid):
        return Response(status=404)
    u = fresh_logo(sid)
    if not u:
        return Response(status=404)
    r = redirect(u, code=302)
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


@app.route("/api/past")
def scene_past():
    """A channel's streams in the last 30 days from the platform itself: /api/past?sid=yt:UC..."""
    from tracker import ytextra
    sid = (request.args.get("sid") or "")[:120]
    if not __import__("re").fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid):
        return Response("{}", status=404, mimetype="application/json")
    return _gate(f"/api/past:{sid}", 300, lambda: ytextra.past_streams(sid), _auth.trim_past)


def _ch_page(sid, region):
    from tracker import chpage, scene
    if not __import__("re").fullmatch(r"(yt|kick|twitch|tiktok):[A-Za-z0-9_.-]{1,100}", sid or ""):
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import ytextra
    with __import__("tracker").store.reading():
        row = scene._db().execute("SELECT name FROM sc_channels WHERE sid=?", (sid,)).fetchone()
    if not row and ytextra.ensure_any(sid):           # a channel found through YouTube / Twitch / Kick lookup
        with __import__("tracker").store.reading():
            row = scene._db().execute("SELECT name FROM sc_channels WHERE sid=?", (sid,)).fetchone()
    if not row:
        return Response("Not found", status=404, mimetype="text/plain")
    threading.Thread(target=ytextra.ensure_any, args=(sid,), daemon=True).start()   # follow it daily from now on
    return _memo(f"/ch/{region}/{sid}", 120, lambda: chpage.build_html(sid, row[0] or sid, region), "text/html")


@app.route("/ch/<path:sid>")
def channel_page(sid):
    return _ch_page(sid, "global")


@app.route("/india/ch/<path:sid>")
def channel_page_india(sid):
    return _ch_page(sid, "in")


@app.route("/api/geo")
def scene_geo():
    """Live viewers by streamer country, for the globe."""
    from tracker import scene
    return _memo("/api/geo", 4, _jdump(lambda: scene.geo("global")), "application/json")


@app.route("/map")
def world_map():
    from tracker import mappage, plaintext
    embed = request.args.get("embed") == "1"
    return _memo(f"/map:{embed}", 300, lambda: plaintext.add("" if embed else "/map", _meta("/map", mappage.build_html(embed))), "text/html")


@app.route("/india/map")
def world_map_india():
    from flask import redirect
    return redirect("/map", code=302)


@app.route("/events")
def events_index():
    """Every event tracked, by game: /events, /events?game=BGMI, /events?region=global."""
    from tracker import pastpage
    region = "global" if request.args.get("region") == "global" else "in"
    return _memo(f"/events:{region}", 60, lambda: pastpage.build_html(region), "text/html")


@app.route("/api/events")
def api_events():
    """/api/events?region=global|in: every event tracked, finished and running (scene.past_events)."""
    from tracker import scene
    region = "global" if request.args.get("region") == "global" else "in"
    return _memo(f"/api/events:{region}", 60, _jdump(lambda: scene.past_events(region)), "application/json")


@app.route("/privacy")
def privacy_page():
    from tracker import legalpage
    return _memo("/privacy", 3600, legalpage.privacy_html, "text/html")


@app.route("/terms")
def terms_page():
    from tracker import legalpage
    return _memo("/terms", 3600, legalpage.terms_html, "text/html")


def _key_ok() -> bool:
    want = os.getenv("ADMIN_KEY", "")
    return len(want) >= 16 and hmac.compare_digest(want, request.values.get("key", ""))


def _admin_page(r):
    r.headers["X-Robots-Tag"] = "noindex"
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/admin")
@app.route("/admin/")
def admin_home():
    """The owner's portal (tracker/adminpage.py). Signed in with an admin Google account it just opens; the first
    time, /admin?key=<ADMIN_KEY> while signed in makes your account an admin. Anyone else: 404."""
    from tracker import adminpage
    if _auth.ENABLED and _key_ok():
        me = _auth.user()
        if not me:
            return redirect("/signin?next=" + quote("/admin?key=" + request.args.get("key", ""), safe=""))
        _auth.make_admin(me["email"])
        return redirect("/admin")              # the key leaves the address bar
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    me, k = (_auth.user() if _auth.ENABLED else None), ("" if _auth.is_admin() else request.args.get("key", ""))
    if not k and _SWR.get("admin:/"):           # kept built by _warm_admin: opens at once
        html = _SWR["admin:/"][1]
    else:
        html = _swr(f"admin:/:{k}", 30, lambda: adminpage.overview(_swr("health", 15, _health, 10 ** 9),
                                                                   _swr("visitors", 15, visitors.stats, 10 ** 9), me, k), 10 ** 9)
    return _admin_page(Response(html, mimetype="text/html"))


@app.route("/admin/people")
def admin_people():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import adminpage
    return _admin_page(Response(adminpage.people_page(request.args.get("q", "")[:80], _auth.user() if _auth.ENABLED else None,
                                                      "" if _auth.is_admin() else request.args.get("key", "")), mimetype="text/html"))


@app.route("/admin/people.csv")
def admin_people_csv():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import adminpage
    r = Response(adminpage.people_csv(request.args.get("weekly") == "1"), mimetype="text/csv")
    r.headers["Content-Disposition"] = "attachment; filename=" + ("weekly-report-list.csv" if request.args.get("weekly") == "1" else "accounts.csv")
    return _admin_page(r)


@app.route("/admin/trackers")
def admin_trackers():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import adminpage
    return _admin_page(Response(adminpage.trackers_page(_auth.user() if _auth.ENABLED else None,
                                                        "" if _auth.is_admin() else request.args.get("key", "")), mimetype="text/html"))


@app.route("/admin/trackers/<tk>")
def admin_tracker(tk):
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import adminpage
    return _admin_page(Response(adminpage.tracker_page(tk[:40], _auth.user() if _auth.ENABLED else None,
                                                       "" if _auth.is_admin() else request.args.get("key", ""),
                                                       request.args.get("msg", "")[:200]), mimetype="text/html"))


@app.route("/admin/trackers/<tk>/act", methods=["POST"])
def admin_tracker_act(tk):
    """Count a stream the watch-party check left out, or stop counting one."""
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import events
    f = request.form
    vid = (f.get("vid") or "")[:80]
    a = f.get("action")
    ok = a in ("include", "exclude") and events.set_stream(tk[:40], vid, a == "include")
    msg = ("Counted. It is on the counter now." if a == "include" else "Excluded. It is off the counter now.") if ok else "Not changed."
    key = "" if _auth.is_admin() else f.get("key", "")
    return redirect(f"/admin/trackers/{quote(tk[:40])}?" + "&".join(x for x in (f"key={quote(key)}" if key else "", "msg=" + quote(msg)) if x))


def _pg_game(gk: str):
    """Predict & Win games on the pmgc.py code: 'pmgc' = Grand Finals (tracker/pmgcf.py), 'pmgc-gauntlet' = Gauntlet."""
    if gk == "pmgc":
        from tracker import pmgcf
        return pmgcf.G
    from tracker import pmgc
    return pmgc


@app.route("/admin/<any(pmgc, 'pmgc-gauntlet'):gk>")
def admin_pmgc(gk):
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import adminpage
    me, k = (_auth.user() if _auth.ENABLED else None), ("" if _auth.is_admin() else request.args.get("key", ""))
    q, msg = request.args.get("q", "")[:60], request.args.get("msg", "")[:200]
    build = lambda: adminpage.pmgc_page(me, k, q, msg, gk=gk)
    html = build() if (q or msg) else _swr(f"admin:{gk}:{(me or {}).get('email')}:{k}", 30, build)
    return _admin_page(Response(html, mimetype="text/html"))


@app.route("/admin/season")
def admin_season():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import adminpage
    return _admin_page(Response(adminpage.season_page(_auth.user() if _auth.ENABLED else None,
                                                      "" if _auth.is_admin() else request.args.get("key", "")), mimetype="text/html"))


@app.route("/admin/<any(pmgc, 'pmgc-gauntlet'):gk>.csv")
def admin_pmgc_csv(gk):
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    r = Response(_pg_game(gk).csv_text(), mimetype="text/csv")
    r.headers["Content-Disposition"] = f"attachment; filename={'pmgc-finals' if gk == 'pmgc' else 'pmgc-gauntlet'}-predict.csv"
    return _admin_page(r)


@app.route("/admin/<any(pmgc, 'pmgc-gauntlet'):gk>/act", methods=["POST"])
def admin_pmgc_act(gk):
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    g = _pg_game(gk)
    f = request.form
    msg = "Saved."
    try:
        a = f.get("action")
        if a == "answers":
            g.set_answers(f)
            msg = "Results saved. Points are updated."
        elif a == "settings":
            from datetime import datetime as _dt
            lock = _dt.strptime(f.get("lock", ""), "%Y-%m-%dT%H:%M").replace(tzinfo=g.IST).timestamp()
            g.save(lock=lock, show_lb=f.get("show_lb") == "1", prize=f.get("prize", "")[:200])
            for k in [k for k in _MEMO if k.startswith(("/predict/pmgc", "/e/pmgc"))]:
                _MEMO.pop(k, None)
            msg = f"Settings saved. Picks lock {g.fmt_ist(lock)}."
        elif a == "logos":
            urls = {t[1]: f.get("logo_" + t[1], "").strip() for t in g.TEAMS}
            urls = {k: v for k, v in urls.items() if v.startswith("https://")}
            g.save(logo_urls={**(g.settings().get("logo_urls") or {}), **urls})
            threading.Thread(target=g.fetch_logos, daemon=True).start()
            msg = "Fetching logos in the background. Refresh in a minute or two."
        elif a in ("hide", "unhide", "delete"):
            g.entry_action(int(f.get("uid", "0")), a)
        elif a in ("ref_confirm", "ref_reject", "ref_pending"):
            from tracker import season
            season.set_ref(g.GAME, int(f.get("uid", "0")), a[4:].replace("confirm", "confirmed").replace("reject", "rejected"))
            msg = "Referral updated."
        elif a == "ref_all":
            from tracker import season
            season.confirm_valid(g.GAME, f.get("ref", ""))
            msg = f"Confirmed every valid, unflagged friend of @{f.get('ref', '')}."
        else:
            msg = "Unknown action."
    except (g.GameError, ValueError) as e:
        msg = f"Not saved: {e}"
    except Exception as e:                       # never a blank error page: say what failed
        msg = f"Not saved (server error): {str(e)[:150]}"
    _swr_drop(f"admin:{gk}:")
    key = "" if _auth.is_admin() else f.get("key", "")
    return redirect(f"/admin/{gk}?" + "&".join(x for x in (f"key={quote(key)}" if key else "", "msg=" + quote(msg)) if x))


def _tools_out(body: str, title: str):
    from tracker import adminpage
    me = _auth.user() if _auth.ENABLED else None
    return _admin_page(Response(adminpage.page("tools", title, body, me, "" if _auth.is_admin() else request.args.get("key", "")),
                                mimetype="text/html"))


@app.route("/admin/tools")
@app.route("/admin/tools/<any(cards, reports, numbers, channel, events, orgs, access):pg>")
def admin_tools(pg="home"):
    """Owner tools (tracker/tools.py): status, share cards, reports, final numbers, channel check, events. Admin only."""
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import tools
    k = "" if _auth.is_admin() else request.args.get("key", "")
    msg = request.args.get("msg", "")[:300]
    if pg == "home":
        body = tools.home_page(_swr("health", 15, _health), k)
    elif pg == "cards":
        body = tools.cards_page(k)
    elif pg == "reports":
        body = tools.reports_page(k)
    elif pg == "numbers":
        body = tools.numbers_page(k, msg)
    elif pg == "channel":
        body = tools.channel_page(k, request.args.get("q", "")[:300], msg)
    elif pg == "orgs":
        body = tools.orgs_page(k, request.args, msg)
    elif pg == "access":
        body = tools.access_page(k, msg, request.args.get("mail", "")[:200])
    else:
        body = tools.events_page(k, msg)
    return _tools_out(body, "Tools")


@app.route("/admin/tools/api")
def admin_tools_api():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import tools
    return _admin_page(Response(json.dumps(tools.api(request.args), default=str), mimetype="application/json"))


@app.route("/admin/tools/report")
def admin_tools_report():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import tools
    return _admin_page(Response(tools.report_html(tools.stats_for(request.args)), mimetype="text/html"))


@app.route("/admin/tools/data.xlsx")
def admin_tools_xlsx():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import tools
    d = tools.stats_for(request.args)
    if not d:
        return Response("Not found", status=404, mimetype="text/plain")
    r = Response(tools.xlsx_bytes(d), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    fn = re.sub(r"[^A-Za-z0-9]+", "_", d.get("name") or "report").strip("_") + "_viewership.xlsx"
    r.headers["Content-Disposition"] = f"attachment; filename={fn}"
    return _admin_page(r)


@app.route("/admin/tools/org.xlsx")
def admin_tools_org_xlsx():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import tools, orgs
    o, d0, d1 = tools.org_args(request.args)
    r_ = orgs.report(o, d0, d1) if o else {}
    if not r_:
        return Response("Not found", status=404, mimetype="text/plain")
    r = Response(orgs.xlsx(r_), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r.headers["Content-Disposition"] = f"attachment; filename={o}_{d0}_to_{d1}.xlsx"
    return _admin_page(r)


@app.route("/admin/tools/act", methods=["POST"])
def admin_tools_act():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    o = request.headers.get("Origin") or request.headers.get("Referer") or ""
    if o and urlparse(o).netloc not in (request.host, ""):
        return Response("Bad origin", status=403, mimetype="text/plain")   # another site posting with the owner's cookie
    from tracker import tools
    try:
        back, msg = tools.act(request.form)
    except Exception as e:
        back, msg = "", f"Failed: {str(e)[:200]}"
    if back.startswith("numbers") or back.startswith("events"):
        for kk in list(_EVD):
            _EVD.pop(kk, None)
    key = "" if _auth.is_admin() else request.form.get("key", "")
    base, _, q = back.partition("?")
    from urllib.parse import parse_qsl, urlencode
    parts = ([urlencode(parse_qsl(q, keep_blank_values=True))] if q else []) + ([f"key={quote(key)}"] if key else []) + ["msg=" + quote(msg)]
    return redirect("/admin/tools" + ("/" + base if base else "") + "?" + "&".join(parts))


@app.route("/admin/visitors")
def admin_visitors():
    """Owner-only traffic page (admin Google account, or ?key=<ADMIN_KEY>). 404 for anyone else."""
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import visitorspage
    from tracker import events as ev_
    used = ev_._YTQ["n"] if ev_._YTQ["day"] else 0
    from tracker import scene as sc_
    with sc_._lock:
        by = {}
        for x in sc_._LIVE.values():
            z = by.setdefault(x["platform"], [0, 0])
            z[0] += 1
            z[1] += x.get("viewers") or 0
    src = {"errors": dict(sc_._STATE.get("errors") or {}), "last": sc_._STATE.get("last"), "by": by, "twitch_full": dict(sc_._TWFULL)}
    try:
        from tracker import ytextra as yx_
        cov = yx_.coverage()
    except Exception as e:
        cov = {"error": str(e)[:100]}
    r = Response(visitorspage.build_html({**visitors.stats(), "ytq": (used, ev_.YT_QUOTA), "sources": src, "coverage": cov}), mimetype="text/html")
    return _admin_page(_admin_bar(r, "traffic"))


def _owner() -> bool:
    """The owner: signed in with an admin Google account, or the ADMIN_KEY in the address."""
    return _key_ok() or _auth.is_admin()


_TWDEV = {}            # the Twitch device code being shown on /admin/twitch-connect, and how it went


def _twitch_device_wait(d: dict):
    """Ask Twitch every few seconds whether the owner entered the code; keep the login when they did."""
    from tracker import platforms
    i, sec = platforms._keys("twitch")
    while time.time() < d["t_end"] and _TWDEV.get("device_code") == d["device_code"]:
        time.sleep(int(d.get("interval") or 5))
        try:
            data = {"client_id": i, "scopes": _TW_SCOPES, "device_code": d["device_code"],
                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}
            if sec:
                data["client_secret"] = sec
            t = platforms._http.post("https://id.twitch.tv/oauth2/token", data=data, timeout=15)
            j = t.json() if "json" in t.headers.get("content-type", "") else {}
        except Exception as e:
            print(f"Twitch connect: {str(e)[:100]}")
            continue
        if t.status_code == 200 and j.get("access_token"):
            v = platforms._http.get("https://id.twitch.tv/oauth2/validate", headers={"Authorization": "OAuth " + j["access_token"]}, timeout=10)
            login = (v.json() if v.status_code == 200 else {}).get("login", "?")
            store.kv_set("twitch_user", json.dumps({"refresh": j.get("refresh_token"), "login": login}))
            platforms._tok["twitch_user"] = (j["access_token"], time.time() + int(j.get("expires_in") or 3600))
            with store._lock:                 # read every Twitch channel's followers on the next profile run
                c = store.main()
                c.execute("UPDATE ch_profile SET checked=0 WHERE sid LIKE 'twitch:%' AND followers IS NULL")
                c.commit()
            _TWDEV.update(status="connected", login=login)
            print(f"Twitch connected as {login}: follower counts on the next profile run")
            return
        if "pending" not in (j.get("message") or "").lower():
            _TWDEV.update(status="failed", error=j.get("message") or f"HTTP {t.status_code}")
            return
    if _TWDEV.get("device_code") == d["device_code"]:
        _TWDEV.update(status="expired")


_TW_SCOPES = "clips:edit"     # also lets Moments clip big Twitch spikes; follower totals need no permission


@app.route("/admin/twitch-connect")
def admin_twitch_connect():
    """Owner-only: connect the owner's Twitch account so the site can read Twitch follower counts, which tell real
    channels from viewbotted ones. Twitch's device code (owner, 29 Nov: "its not working ... just run this"): this
    page shows a code, the owner opens twitch.tv/activate (already signed in there) and approves. No callback URL to
    register at dev.twitch.tv, nothing to type into a terminal."""
    import html as _h
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import platforms
    if not platforms._keys("twitch"):
        return Response("TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET missing in .env", status=500, mimetype="text/plain")
    try:
        saved = store.kv_get("twitch_user") or {}
        saved = json.loads(saved) if isinstance(saved, str) else saved
    except ValueError:
        saved = {}
    now, new = time.time(), request.args.get("new") == "1"
    kq = ("&key=" + _h.escape(request.args.get("key", ""))) if request.args.get("key") else ""
    if saved.get("refresh") and not new and _TWDEV.get("status") != "waiting":
        body = (f"<h1>Twitch is connected</h1><p>Account: <b>{_h.escape(str(saved.get('login') or _TWDEV.get('login') or '?'))}</b>. "
                "Follower counts are read for every Twitch channel, so viewbotted ones drop out of the rankings.</p>"
                f"<p><a href='/admin/twitch-connect?new=1{kq}'>Connect a different account</a></p>")
    else:
        if new or not _TWDEV or now > _TWDEV.get("t_end", 0) or _TWDEV.get("status") in ("failed", "expired"):
            i, _ = platforms._keys("twitch")
            r = platforms._http.post("https://id.twitch.tv/oauth2/device", data={"client_id": i, "scopes": _TW_SCOPES}, timeout=15)
            if r.status_code != 200:
                return _admin_page(Response(f"Twitch didn't give a code (HTTP {r.status_code}): {_h.escape(r.text[:200])}",
                                            mimetype="text/plain"))
            d = r.json()
            _TWDEV.clear()
            _TWDEV.update(d, t_end=now + int(d.get("expires_in") or 1800), status="waiting")
            threading.Thread(target=_twitch_device_wait, args=(dict(_TWDEV),), daemon=True).start()
        st = _TWDEV.get("status")
        if st == "connected":
            body = (f"<h1>Twitch connected</h1><p>Account: <b>{_h.escape(_TWDEV.get('login', '?'))}</b>. Follower counts for "
                    "every Twitch channel are read within the next hour; viewbotted channels then drop out of the rankings.</p>"
                    "<p>You can close this tab.</p>")
        elif st == "waiting":
            uri = _TWDEV.get("verification_uri") or "https://www.twitch.tv/activate"
            body = ("<h1>Connect Twitch</h1><p>1. Tap the button (it opens Twitch with the code filled in).<br>"
                    "2. Sign in to Twitch if asked and press <b>Activate</b>, then <b>Authorize</b>.</p>"
                    f"<p class='code'>{_h.escape(_TWDEV.get('user_code', ''))}</p>"
                    f"<p><a class='btn' href='{_h.escape(uri)}' target='_blank' rel='noopener'>Open Twitch</a></p>"
                    "<p class='mute'>This page updates by itself when it's done. The code works for 30 minutes.</p>"
                    "<meta http-equiv='refresh' content='4'>")
        else:
            body = (f"<h1>Not connected</h1><p>{_h.escape(_TWDEV.get('error') or 'The code expired.')}</p>"
                    f"<p><a class='btn' href='/admin/twitch-connect?new=1{kq}'>Get a new code</a></p>")
    page = ("<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Connect Twitch</title><style>body{background:#0b0b12;color:#eeeef5;font:16px/1.5 system-ui,sans-serif;margin:0;padding:28px 18px;max-width:560px}"
            "h1{font-size:24px;margin:0 0 12px}.code{font:700 44px/1 ui-monospace,monospace;letter-spacing:.12em;color:#b6f23a;margin:22px 0}"
            ".btn{display:inline-block;background:#9146ff;color:#fff;text-decoration:none;font-weight:700;padding:12px 18px}"
            ".mute{color:#8d8ca3;font-size:14px}a{color:#b6f23a}</style></head><body>" + body + "</body></html>")
    return _admin_page(Response(page, mimetype="text/html"))


@app.route("/admin/twitch-callback")
def admin_twitch_callback():
    import html as _h
    from tracker import platforms, eventpage
    if not request.args.get("state"):         # opened by hand: the connect page does it all now (device code)
        return redirect("/admin/twitch-connect")
    try:
        saved = json.loads(store.kv_get("twitch_oauth_state") or "{}")
    except ValueError:
        saved = {}
    st = request.args.get("state", "")
    if not saved.get("s") or not hmac.compare_digest(saved["s"], st) or time.time() - saved.get("t", 0) > 600:
        return Response("Not found", status=404, mimetype="text/plain")
    store.kv_set("twitch_oauth_state", "{}")
    code = request.args.get("code", "")
    if not code:
        return Response("Twitch didn't connect: " + _h.escape(request.args.get("error_description", "cancelled")), mimetype="text/plain")
    i, sec = platforms._keys("twitch")
    r = platforms._http.post("https://id.twitch.tv/oauth2/token", timeout=10, data={
        "client_id": i, "client_secret": sec, "code": code, "grant_type": "authorization_code",
        "redirect_uri": eventpage.SITE_URL + "/admin/twitch-callback"})
    if r.status_code != 200:
        return Response(f"Twitch didn't connect (HTTP {r.status_code}). Check the callback URL in the Twitch app.", mimetype="text/plain")
    j = r.json()
    v = platforms._http.get("https://id.twitch.tv/oauth2/validate", headers={"Authorization": "OAuth " + j["access_token"]}, timeout=10)
    login = (v.json() if v.status_code == 200 else {}).get("login", "?")
    store.kv_set("twitch_user", json.dumps({"refresh": j["refresh_token"], "login": login}))
    platforms._tok["twitch_user"] = (j["access_token"], time.time() + int(j.get("expires_in") or 3600))
    return Response(f"Twitch connected as {_h.escape(login)}. Follower counts will be read within 30 minutes. You can close this tab.",
                    mimetype="text/plain")


@app.route("/admin/predict")
def admin_predict():
    """Owner-only Predict & Win dashboard: /admin/predict?key=<ADMIN_KEY from .env>."""
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import predictadmin
    r = Response(predictadmin.build_html(request.args.get("key", ""), request.args.get("q", "")), mimetype="text/html")
    return _admin_page(_admin_bar(r, "predict"))


@app.route("/admin/predict.csv")
def admin_predict_csv():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import predictadmin
    r = Response(predictadmin.csv_text(), mimetype="text/csv")
    r.headers["Content-Disposition"] = "attachment; filename=predict_bmic2026.csv"
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/admin/predict/act", methods=["POST"])
def admin_predict_act():
    if not _owner():
        return Response("Not found", status=404, mimetype="text/plain")
    from tracker import predictadmin
    from urllib.parse import quote
    try:
        predictadmin.act(request.form)
    except (predict.GameError, ValueError) as e:
        return Response(f"{e}. Go back and try again.", status=400, mimetype="text/plain")
    return Response(status=303, headers={"Location": "/admin/predict?key=" + quote(request.form.get("key", ""))})


@app.route("/hit", methods=["POST"])
def hit():
    j = request.get_json(silent=True) or {}
    try:
        from urllib.parse import unquote
        _HITS.put_nowait((str(j.get("sid", "")), request.headers.get("CF-IPCountry", ""), str(j.get("ref", "")),
                          request.headers.get("User-Agent", ""), int(j.get("w") or 0),
                          unquote(request.headers.get("cf-ipcity", "")), unquote(request.headers.get("cf-region", "")),
                          request.headers.get("CF-Connecting-IP") or request.remote_addr or "", request.path,
                          str(j.get("p", ""))[:80], request.cookies.get("lge_in") == "1"))
    except Exception:
        pass                                  # queue full: drop the visit count, never slow the page
    return Response(status=204)


_HITS = queue.Queue(maxsize=20000)


def _hit_writer():   # visitor counts are written here, one at a time, so page requests never wait on the database
    while True:
        a = _HITS.get()
        try:
            visitors.hit(*a)
        except Exception:
            pass


threading.Thread(target=_hit_writer, daemon=True).start()
__import__("tracker.platprobe", fromlist=["x"]).start()      # can the server read TikTok / Facebook / Loco / Rooter?
__import__("tracker.tiktok", fromlist=["x"]).start()         # TikTok Live accounts for the whole site (own thread)
threading.Thread(target=__import__("tracker.scene", fromlist=["scene"]).search_index_loop, daemon=True).start()   # search in memory
threading.Thread(target=__import__("tracker.vsearch", fromlist=["vsearch"]).loop, daemon=True, name="video-index").start()  # video titles
threading.Thread(target=__import__("tracker.coverage", fromlist=["coverage"]).loop, daemon=True, name="coverage").start()  # known streamers, audits
threading.Thread(target=__import__("tracker.scene", fromlist=["scene"]).game_hw_loop, daemon=True, name="game-hw").start()   # games' day totals
threading.Thread(target=__import__("tracker.scene", fromlist=["scene"]).mem_loop, daemon=True, name="mem").start()   # memory guard


def _title_hold():                            # once: channels the 8 Dec title rule would drop stay Indian until reviewed
    time.sleep(30)
    try:
        __import__("tracker.scene", fromlist=["scene"]).title_hold_snapshot(1796670000)   # first deploy of the rule, ~8 Dec 01:10 IST
    except Exception as e:
        print(f"India title hold: {str(e)[:120]}")


threading.Thread(target=_title_hold, daemon=True, name="title-hold").start()


def _pubg_india_loop():                       # Indian Kick / Twitch 'PUBG Mobile' days = BGMI: daily, its own thread
    from tracker import scene as sc_, ranks as rk_
    time.sleep(120)
    while True:
        while not rk_._R.get("rows"):
            time.sleep(60)
        try:
            if sc_.pubg_india_redo_v2() > 0:      # undone: wait for rankings that see the undone days, then redo
                t_u = time.time()
                while (rk_.STATUS.get("done") or 0) < t_u:
                    time.sleep(60)
            moved = sc_.refile_pubg_india(pace=sc_.overloaded)
            if moved:
                print(f"PUBG Mobile -> BGMI (India, Kick / Twitch): {moved} channel days")
        except Exception as e:
            sc_.REFILE_STATUS["pubg_india"] = {"at": time.time(), "error": str(e)[:120]}
            print(f"PUBG India refile: {str(e)[:120]}")
        time.sleep(6 * 3600)                  # every 6 hours: a day already moved isn't moved again


threading.Thread(target=_pubg_india_loop, daemon=True, name="pubg-india").start()
threading.Thread(target=lambda: __import__("tracker.askeval", fromlist=["x"]).sched_loop(), daemon=True, name="ask-sched").start()


@app.route("/brand/<name>")
def brand(name):
    """The letsgrowesports wordmark and the share-card strap (static/brand): same origin, so a share card can draw the
    logo without tainting its canvas."""
    import re as _re
    m = _re.fullmatch(r"([a-z0-9-]{1,40})\.(png|js)", name)
    path = os.path.join(os.path.dirname(eventpage.ELOGO_DIR), "brand", name)
    if not m or not os.path.isfile(path):
        return Response(status=404)
    r = _memo(path, 600, _file(path), {"png": "image/png", "js": "application/javascript"}[m.group(2)])
    r.headers["Cache-Control"] = "public, max-age=600"
    return r


@app.route("/gameart/<name>")
def gameart(name):
    """Game covers the owner placed in static/gameart (they win over Twitch/Kick art)."""
    import re as _re
    from tracker import scene
    m = _re.fullmatch(r"([a-z0-9-]{1,40})\.(webp|png|jpg)", name)
    path = os.path.join(scene.ART_DIR, name)
    if not m or not os.path.isfile(path):
        return Response(status=404)
    r = _memo(path, 3600, _file(path), {"webp": "image/webp", "png": "image/png", "jpg": "image/jpeg"}[m.group(2)])
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


@app.route("/elogo/<name>")
def elogo(name):
    import re as _re
    if not _re.fullmatch(r"[A-Z0-9]+\.webp", name):
        return Response(status=404)
    path = os.path.join(eventpage.ELOGO_DIR, name)
    if not os.path.isfile(path):
        return Response(status=404)
    r = _memo(path, 3600, _file(path), "image/webp")
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


# ---------------- Predict & Win ----------------
_joins = {}   # in-memory only (never written to disk): hashed client address -> recent join attempts


def _throttle(limit=8, window=600) -> bool:
    import hashlib
    import time as _t
    who = hashlib.sha256((request.headers.get("CF-Connecting-IP") or request.remote_addr or "").encode()).hexdigest()[:16]
    now = _t.time()
    hits = [t for t in _joins.get(who, []) if now - t < window]
    if len(_joins) > 5000:
        _joins.clear()
    _joins[who] = hits + [now]
    return len(hits) >= limit


def _err(e):
    return Response(json.dumps({"error": str(e)}), status=getattr(e, "code", 400), mimetype="application/json")


def _tok():
    return request.headers.get("X-PW-Token", "")


@app.route("/predict")
def predict_page():
    return _memo("/predict", 20, predictpage.build_html, "text/html")


@app.route("/predict/<any(pmgc, 'pmgc-gauntlet'):gk>")
@app.route("/predict/<any(pmgc, 'pmgc-gauntlet'):gk>/")
def pmgc_page(gk):
    """PMGC 2026 Predict & Win: /predict/pmgc = Grand Finals (tracker/pmgcf.py), /predict/pmgc-gauntlet = the Gauntlet
    (tracker/pmgc.py, results). One page (tracker/pmgcpage.py) for both."""
    from tracker import pmgcpage
    cfg = pmgcpage.FINALS if gk == "pmgc" else pmgcpage.GAUNTLET
    return _memo(f"/predict/{gk}", 60, lambda: pmgcpage.build_html(cfg), "text/html")


@app.route("/predict/<any(pmgc, 'pmgc-gauntlet'):gk>/api/state")
def pmgc_state(gk):
    g = _pg_game(gk)
    u = _auth.user() if _auth.ENABLED else None
    r = Response(json.dumps({**g.state(u), "auth": _auth.ENABLED}), mimetype="application/json")
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/predict/<any(pmgc, 'pmgc-gauntlet'):gk>/api/submit", methods=["POST"])
def pmgc_submit(gk):
    g = _pg_game(gk)
    if _throttle(limit=30, window=600):
        return Response(json.dumps({"error": "Too many tries. Wait a few minutes."}), status=429, mimetype="application/json")
    u = _auth.user() if _auth.ENABLED else None
    j = request.get_json(silent=True) or {}
    picks = j.get("picks") if isinstance(j.get("picks"), dict) else {}
    picks = {str(k)[:4]: ([str(x)[:60] for x in v][:8] if isinstance(v, list) else str(v)[:60]) for k, v in list(picks.items())[:12]}
    try:
        return _json(g.submit(u, str(j.get("handle", ""))[:80], str(j.get("name", ""))[:64], picks,
                              ip=request.headers.get("CF-Connecting-IP") or request.remote_addr or "", ref=str(j.get("ref", ""))[:40]))
    except g.GameError as e:
        return Response(json.dumps({"error": str(e)}), status=e.code, mimetype="application/json")


@app.route("/predict/season")
@app.route("/predict/season/")
def season_page():
    """Predict & Win season table (tracker/season.py, tracker/seasonpage.py)."""
    from tracker import seasonpage
    return _memo("/predict/season", 300, seasonpage.build_html, "text/html")


@app.route("/predict/season/api/state")
def season_state():
    from tracker import season, pmgc, pmgcf
    u = _auth.user() if _auth.ENABLED else None
    h = ""
    if u:
        e = pmgcf.G.entry(u["id"]) or pmgc.entry(u["id"])
        h = (e or {}).get("handle") or ""
    if not season._cache.get("t"):
        season.rank_nowait("")
        out = {"building": True}
    else:
        out = {**season.public(h), "signed": bool(u)}
    r = Response(json.dumps(out), mimetype="application/json")
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/pmgc/flag/<cc>.svg")
def pmgc_flag(cc):
    import re
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "flags", f"{cc}.svg")
    if not re.fullmatch(r"[a-z]{2}", cc) or not os.path.isfile(p):
        return Response(status=404)
    with open(p, "rb") as fh:
        r = Response(fh.read(), mimetype="image/svg+xml")
    r.headers["Cache-Control"] = "public, max-age=604800, s-maxage=604800"
    return r


@app.route("/pmgc/logo/<slug>")
def pmgc_logo(slug):
    from tracker import pmgc, pmgcf
    if slug not in {t[1] for t in pmgc.TEAMS} | {t[1] for t in pmgcf.TEAMS}:
        return Response(status=404)
    f = pmgc.logo_file(slug)
    if not f:
        return Response(status=404)
    ext = os.path.splitext(f)[1]
    ct = {".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}[ext]
    with open(f, "rb") as fh:
        r = Response(fh.read(), mimetype=ct)
    r.headers["Cache-Control"] = "public, max-age=86400, s-maxage=86400"   # the ?v= in the address changes with the file
    if ext == ".svg":
        r.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    return r


@app.route("/predict/og.png")
def predict_og():
    path = os.path.join(os.path.dirname(eventpage.ELOGO_DIR), "predict_og.png")
    if not os.path.isfile(path):
        return Response(status=404)
    return _memo(path, 3600, _file(path), "image/png")


@app.route("/predict/api/board")
def predict_board():
    return _memo("/board", 3, _jdump(predict.board), "application/json")


@app.route("/predict/api/profile/<handle>")
def predict_profile(handle):
    try:
        return _json(predict.profile(handle))
    except predict.GameError as e:
        return _err(e)


@app.route("/predict/api/join", methods=["POST"])
def predict_join():
    if _throttle():
        return _err(predict.GameError("Too many attempts. Try again in a few minutes.", 429))
    j = request.get_json(silent=True) or {}
    try:
        ip = request.headers.get("CF-Connecting-IP") or request.remote_addr or ""
        return _json(predict.join(str(j.get("handle", "")), str(j.get("name", "")), bool(j.get("consent")), ip))
    except predict.GameError as e:
        return _err(e)


@app.route("/predict/api/me", methods=["POST"])
def predict_me():
    try:
        return _json(predict.me(_tok()))
    except predict.GameError as e:
        return _err(e)


@app.route("/predict/api/submit", methods=["POST"])
def predict_submit():
    j = request.get_json(silent=True) or {}
    picks = j.get("picks") if isinstance(j.get("picks"), dict) else {}
    clean = {}
    for k, v in list(picks.items())[:50]:
        clean[str(k)] = [str(x) for x in v][:20] if isinstance(v, list) else str(v)[:500]
    try:
        return _json(predict.submit_all(_tok(), clean, ip=request.headers.get("CF-Connecting-IP") or request.remote_addr or ""))
    except predict.GameError as e:
        return _err(e)


@app.route("/tmark/<name>")
def tmark(name):
    import re as _re
    from tracker import crowdpage
    if not _re.fullmatch(r"[A-Z0-9]+\.webp", name):
        return Response(status=404)
    path = os.path.join(crowdpage.MDIR, name)
    if not os.path.isfile(path):
        return Response(status=404)
    r = _memo(path, 3600, _file(path), "image/webp")
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


_IMGP = {}                 # url -> (bytes, content type): logos served from this site for share cards
_IMGP_HOSTS = ("static-cdn.jtvnw.net", "files.kick.com", "yt3.ggpht.com", "yt3.googleusercontent.com", "i.ytimg.com",
               "tiktokcdn.com", "tiktokcdn-us.com", "ibyteimg.com", "kick.com",
               "msstatic.com", "douyucdn.cn")          # Huya and Douyu avatars (China page)


def _imgp_ok(u: str) -> bool:
    from urllib.parse import urlparse
    try:
        p = urlparse(u)
    except ValueError:
        return False
    h = (p.hostname or "").lower()
    return p.scheme == "https" and not p.port and any(h == x or h.endswith("." + x) for x in _IMGP_HOSTS)


@app.route("/imgp")
def imgp():
    """A logo or avatar from Twitch / Kick / YouTube / TikTok, served from this site. Share cards draw logos on a canvas,
    and a browser only lets a page save a canvas whose images allow it; YouTube and Kick images don't, so share cards
    came out without logos (owner, 29 Nov). Known image hosts only, no redirects, images only, 3 MB at most."""
    u = (request.args.get("u") or "")[:600]
    if not _imgp_ok(u):
        return Response(status=404)
    hit = _IMGP.get(u)
    if not hit:
        from tracker import platforms
        try:
            r = platforms._http.get(u, timeout=8, allow_redirects=False, stream=True, headers={"User-Agent": "Mozilla/5.0"})
            ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            body = r.raw.read(3_000_001, decode_content=True) if r.status_code == 200 else b""
            r.close()
        except Exception:
            return Response(status=502)
        if r.status_code != 200 or not ct.startswith("image/") or ct == "image/svg+xml" or not body or len(body) > 3_000_000:
            return Response(status=404)
        if len(_IMGP) > 800:
            _IMGP.clear()
        hit = _IMGP[u] = (body, ct)
    resp = Response(hit[0], mimetype=hit[1])
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/pimg/<name>")
def pimg(name):
    import re as _re
    from tracker import crowdpage
    if not _re.fullmatch(r"[A-Za-z0-9]+(_h)?\.webp", name):
        return Response(status=404)
    path = os.path.join(crowdpage.PDIR, name)
    if not os.path.isfile(path):
        return Response(status=404)
    r = _memo(path, 3600, _file(path), "image/webp")
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


@app.route("/tlogo/<name>")
def tlogo(name):
    import re as _re
    if not _re.fullmatch(r"[A-Z0-9]+\.webp", name):
        return Response(status=404)
    path = os.path.join(predictpage.TLOGO_DIR, name)
    if not os.path.isfile(path):
        return Response(status=404)
    r = _memo(path, 3600, _file(path), "image/webp")
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


# Google and Bing may list these pages only (owner, 25 Dec: the Google result said "No information is available for this
# page"). Owner, 29 Dec: AI search tools too, plus the finished events in plaintext.EVENTS. Everything else (API, other
# events, channels, reports, admin) and every other crawler, AI training ones included (GPTBot, ClaudeBot, CCBot,
# Google-Extended ...), stays out (owner, 14 Dec).
GOOGLE_FILE = "google7e45e5642a19373a.html"
CRAWLERS = ["Googlebot", "Google-Site-Verification", "Bingbot",                      # search (Google's AI answers and Copilot read through these)
            "OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "Perplexity-User", "Claude-SearchBot", "Claude-User",   # AI search and answers
            # the rest only build the preview of a shared link
            "Twitterbot", "facebookexternalhit", "LinkedInBot", "WhatsApp", "TelegramBot", "Discordbot", "Slackbot-LinkExpanding"]
LISTED = ["/", "/india", "/global/rankings", "/india/rankings", "/map"]


def _listed() -> list:
    from tracker import plaintext
    return LISTED + plaintext.listed()


@app.route("/robots.txt")
def robots():
    ok = "Allow: /favicon.ico\nAllow: /icon.png\n" + "".join(f"Allow: {p}$\n" for p in _listed() + ["/global", "/og.png", "/sitemap.xml", "/" + GOOGLE_FILE])
    return Response("".join(f"User-agent: {b}\n" for b in CRAWLERS) + ok + "Disallow: /\n\nUser-agent: *\nDisallow: /\n\n"
                    f"Sitemap: {SITE}/sitemap.xml\n", mimetype="text/plain")


@app.route("/" + GOOGLE_FILE)
def google_verify():
    """Search Console ownership file (owner, 25 Dec). Keep it: removing it drops the verification."""
    return Response("google-site-verification: " + GOOGLE_FILE, mimetype="text/html")


@app.route("/sitemap.xml")
def sitemap():
    return Response('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    + "".join(f"<url><loc>{SITE}{p}</loc></url>" for p in _listed()) + "</urlset>\n", mimetype="application/xml")


@app.route("/favicon.ico")
@app.route("/icon.png")
@app.route("/og.png")
def site_icon():
    ico = request.path.endswith(".ico")
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "brand", request.path[1:])
    r = _memo(p, 3600, _file(p), "image/x-icon" if ico else "image/png")
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


WARM = ["/global", "/india", "/api/cats?region=global&range=24h", "/api/cats?region=in&range=24h", "/global/categories", "/india/categories", "/api/home?region=global", "/api/home?region=in", "/api/scene?region=global&period=today", "/api/scene?region=in&period=today",
        "/api/scene/live?region=global", "/api/scene/live?region=in", "/global/rankings", "/api/rank?region=global&period=day&metric=hw",
        "/api/rank?region=in&period=day&metric=hw", "/map", "/api/geo", "/e/pic/data",
        "/india/rankings", "/api/rank?region=in&period=week&metric=peak", "/api/rank?region=global&period=week&metric=hw",
        "/api/topch?platform=youtube&metric=views_7d", "/api/topch?platform=youtube&metric=views_7d&country=IN",
        "/api/topch?platform=twitch&metric=subs_7d&country=IN", "/api/topch?platform=kick&metric=subs_7d&country=IN"] + (
        ["/global/c/gta-6", "/india/c/gta-6", "/api/scene?region=global&cat=gta-6&period=today", "/api/scene?region=in&cat=gta-6&period=today"]
        + [f"/api/topch?platform=all&metric={m}_{p}{c}&game=GTA%206" for m in ("peak", "avg", "live") for p in ("24h", "7d")
           for c in ("&country=IN", "")]          # the GTA 6 rankings people share
        if __import__("tracker.scene", fromlist=["x"]).gta6_on() else [])


def _warm_more():
    """Beyond the fixed list: every few minutes, build the pages people open next: the 40 biggest categories and
    every section and live tournament in both regions, and the biggest channels' pages. Pages already built are
    skipped by the cache, so this only costs work for what has expired."""
    from tracker import scene
    time.sleep(90)
    c = app.test_client()
    H = {"Accept-Encoding": "gzip", "X-Warm": "1"}
    while True:
        t0 = time.time()
        if scene.overloaded():                # behind: visitors' pages and the scan first
            time.sleep(60)
            continue
        try:
            from tracker import plaintext
            for u in plaintext.listed():          # few people open these, so a crawler's visit was always a slow build
                try:
                    c.get(u, headers=H)
                except Exception:
                    pass
            for region, rp in (("in", "/india"), ("global", "/global")):
                lv = scene._live_part(None, region)
                cats = sorted(lv["_by_game"].values(), key=lambda g: -g["viewers"])[:15 if region == "in" else 10]
                urls = []
                for g in cats:
                    sl = scene.slug(g["game"])
                    urls += [f"{rp}/c/{sl}", f"/api/scene?region={region}&cat={sl}&period=today", f"/api/catmonths?cat={sl}&region={region}"]
                for sec, _ in scene.SECTIONS:
                    urls += [f"{rp}/s/{sec}", f"/api/scene?region={region}&sec={sec}&period=today"]
                for t in list(lv["_tours"].values())[:30]:
                    sl = scene.slug(t["name"])
                    urls += [f"{rp}/t/{sl}", f"/api/tour?region={region}&t={sl}"]
                top = sorted(lv["_live"], key=lambda x: -x["viewers"])[:40]
                for x in top:
                    urls += [f"/api/channel?sid={x['sid']}"]
                # the ranked channels too (owner, 27 Nov: channel pages take time to load): India's top 400 and the
                # world's top 200 by 7-day peak, rebuilt only when their copy is over 2 hours old, never during a broadcast
                if not scene._event_on_air():
                    try:
                        from tracker import ranks
                        rk = ranks.top("all", "peak_7d", country="IN" if region == "in" else "", limit=400 if region == "in" else 200)
                        for r in rk.get("rows") or []:
                            k = f"/api/channel:{r['sid']}"
                            if k not in _MEMO or time.time() - _MEMO[k][0] > 7200:
                                urls.append(f"/api/channel?sid={r['sid']}")
                        # compare (owner, 29 Nov: "compare channels takes a lot of time to load"): the 40 biggest
                        # channels' compare data, kept built so adding one of them is instant for a signed-in person
                        if region == "in":
                            from tracker import ytextra
                            for r in (rk.get("rows") or [])[:40]:
                                k = f"/api/compare-all:{r['sid']}"
                                if (k not in _MEMO or time.time() - _MEMO[k][0] > 1200) and not scene.overloaded():
                                    _MEMO_TTL[k] = 20
                                    try:
                                        _memo_build(k, _jdump(lambda s=r["sid"]: ytextra.compare_all([s])))
                                    except Exception as e2:
                                        print(f"Warm compare {r['sid']}: {str(e2)[:100]}")
                                    time.sleep(0.5)
                    except Exception as e:
                        print(f"Warm channels: {str(e)[:120]}")
                for u in urls:
                    if scene.overloaded():
                        break
                    try:
                        c.get(u, headers=H)
                    except Exception:
                        pass
                    time.sleep(0.2)
        except Exception as e:
            print(f"Warm more: {str(e)[:120]}")
        time.sleep(max(30, 240 - (time.time() - t0)))


def _warm_forever():
    """Keep the busiest pages built, so a visitor never waits for one to be computed."""
    from tracker import scene
    time.sleep(30)
    c = app.test_client()
    while True:
        for i, u in enumerate(WARM):
            if i >= 12 and scene.overloaded():      # behind: only the front pages stay warm
                break
            try:
                c.get(u, headers={"Accept-Encoding": "gzip", "X-Warm": "1"})
            except Exception:
                pass
        time.sleep(30 if scene.overloaded() else 10)


def run():
    print(f"Event dashboard: http://localhost:{PORT}")
    _memo_load()
    store.checkpointer()
    threading.Thread(target=_memo_save, daemon=True).start()
    try:
        from tracker import pmgc as _pg
        _pg.logo_loop()                       # PMGC team logos from Liquipedia, once (data/teamlogos/)
    except Exception as e:
        print(f"PMGC logos: {str(e)[:100]}")
    def once():
        from tracker import events as ev_, scene as sc_, ytextra as yx_
        time.sleep(20)
        yx_._nn_build()
        ev_.backfill_pic_day1()
        sc_.backfill_reg_day()
        def g6_refile():                     # after a few scans have looked up the missing titles
            time.sleep(420)
            try:
                if False and not store.kv_get("refile_g6_v1"):   # off: it used today's title for past days (19 Nov)
                    sc_.refile_gta6()
                    store.kv_set("refile_g6_v1", time.time())
            except Exception as e:
                print(f"GTA 6 refile: {str(e)[:120]}")
        threading.Thread(target=g6_refile, daemon=True).start()

        def g6_verify():                     # every 15 min: YouTube channels in GTA 6 lists checked against their streams
            time.sleep(90)
            try:
                if not store.kv_get("g6_peaks_v2"):
                    sc_.fix_switch_peaks2()
                    store.kv_set("g6_peaks_v2", time.time())
                    from tracker import ranks as rk2_
                    rk2_.compute()
                if not store.kv_get("g6_peaks_v1"):
                    sc_.fix_switch_peaks()
                    store.kv_set("g6_peaks_v1", time.time())
                if not store.kv_get("g6_unnews_v1"):
                    sc_.unnews_g6()
                    store.kv_set("g6_unnews_v1", time.time())
                    from tracker import ranks as rk_
                    rk_.compute()
            except Exception as e:
                print(f"GTA 6 news repair: {str(e)[:120]}")
            try:
                if not store.kv_get("g6_unfile_v1"):
                    sc_.unfile_g6()
                    store.kv_set("g6_unfile_v1", time.time())
                    from tracker import ranks as rk_
                    rk_.compute()
            except Exception as e:
                print(f"GTA 6 repair: {str(e)[:120]}")
            while True:
                try:
                    sc_.verify_g6()
                except Exception as e:
                    print(f"GTA 6 check: {str(e)[:120]}")
                time.sleep(900)
        threading.Thread(target=g6_verify, daemon=True).start()

        def drop_moments():                  # Moments removed by the owner (21 Nov): its stored data goes too
            time.sleep(120)
            try:
                if not store.kv_get("moments_dropped"):
                    with store._lock:
                        c = store.main()
                        c.execute("DROP TABLE IF EXISTS moments")
                        c.commit()
                    store.kv_set("moments_dropped", time.time())
                    print("Moments: table dropped")
            except Exception as e:
                print(f"Moments drop: {str(e)[:120]}")
        threading.Thread(target=drop_moments, daemon=True).start()

        def yt_cards():                      # the game YouTube shows under each stream: read once per stream
            time.sleep(60)
            try:
                if not store.kv_get("g6_cards_v1"):
                    sc_.refile_cards()
                    store.kv_set("g6_cards_v1", time.time())
                    from tracker import ranks as rk_
                    rk_.compute()
            except Exception as e:
                print(f"GTA 6 game cards: {str(e)[:120]}")
            def refile():                    # every stream's game from YouTube's card: 30 days once, then 3 days daily
                while True:
                    try:
                        full = not store.kv_get("games_refile_v2")    # v2 (4 Dec): titles read the new way, 30 days again
                        sc_.refile_games(30 if full else 3, 2500 if full else 600, pace=sc_.overloaded)
                        if full:
                            store.kv_set("games_refile_v2", time.time())
                    except Exception as e:
                        print(f"Game refile: {str(e)[:120]}")
                    time.sleep(86400)
            threading.Thread(target=refile, daemon=True).start()
            while True:
                try:
                    sc_.cards_once()
                except Exception as e:
                    print(f"Game cards: {str(e)[:120]}")
                time.sleep(60)
        threading.Thread(target=yt_cards, daemon=True).start()
        try:
            sc_.merge_aliases()
        except Exception as e:
            print(f"Tournament merge: {str(e)[:120]}")
    threading.Thread(target=once, daemon=True).start()

    def india_marks():                       # channels known Indian from events / BGMI: counted in India's rankings
        from tracker import scene as sc_
        time.sleep(40)
        while True:
            try:
                n = sc_.mark_known_india()
                if n:
                    print(f"India flags changed on {n} channels (event trackers, BGMI, seeds); recomputing ranks")
                    from tracker import ranks as rk_
                    rk_.compute()                    # India's channel rankings show it now, not in 30 minutes
            except Exception as e:
                print(f"India marks: {str(e)[:120]}")
            time.sleep(3600)
    threading.Thread(target=india_marks, daemon=True).start()
    threading.Thread(target=_warm_forever, daemon=True).start()
    threading.Thread(target=_warm_more, daemon=True).start()
    threading.Thread(target=_warm_admin, daemon=True).start()
    try:
        from tracker import orgs
        orgs.start()                          # organisers: channels, API searches with the spare quota, languages
    except Exception as e:
        print(f"Orgs start: {str(e)[:120]}")
    threading.Thread(target=_warm_rankings, daemon=True).start()
    try:
        from waitress import serve   # production server if installed (pip install waitress)
        serve(app, host="127.0.0.1", port=PORT, threads=48, connection_limit=2000, channel_timeout=30, _quiet=True)
    except ImportError:
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        app.run(host="127.0.0.1", port=PORT, debug=False, use_reloader=False, threaded=True)
