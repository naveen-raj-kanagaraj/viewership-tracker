"""Plain-text numbers on the listed pages, and which crawlers may read what (owner, 29 Dec)."""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/t.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from urllib.robotparser import RobotFileParser
from tracker import access, eventpage, events, plaintext as pt, ranks, scene, web
eventpage.DISK = tempfile.mkdtemp() + "/evcache"

assert [pt.num(n) for n in (0, 999, 1000, 82276, 469200, 1644359, 12345678)] == ["0", "999", "1,000", "82,276", "4,69,200", "16,44,359", "1,23,45,678"]

for k, n in pt.EVENTS.items():
    if k in events.PRESETS:
        if not events.get(k):
            events.create(k)
    else:
        ev = events.store.kv_get("events") or {}
        ev[k] = {"key": k, "name": n, "active": False, "created": 1}
        events.store.kv_set("events", ev)
DATA = {"name": "BMIC 2026", "peak": 469200, "peak_when": "Sun 01 Nov, 05:36 PM IST", "avg": 180613, "peak_official": 197571,
        "peak_watch": 272344, "ticks": 5, "days": [{"day": "SECRET-DAY"}], "wp": [{"channel": "SECRET-WP"}], "now": time.time()}
s = pt.sentence("bmic", access.lock(DATA))
assert s.startswith("BMIC 2026 peaked at 4,69,200 viewers watching at once on 1 Nov 2026 at 5:36 PM IST, counting the official streams and watch parties together."), s
assert "1,97,571" in s and "2,72,344" in s and "180" not in s
assert pt.sentence("bmic", {}) == "" and "13 Dec 2026," in pt.sentence("bmic", {"peak": 5, "peak_when": "Sun 13 Dec"})

os.makedirs(eventpage.DISK, exist_ok=True)          # a finished event's saved copy is used at any age, a running one's is not
for k in ("bmic", "skychamp"):
    open(eventpage._disk_path(k), "w").write('{"ticks": 1}'); os.utime(eventpage._disk_path(k), (time.time() - 3 * 86400,) * 2)
assert eventpage._disk_load("bmic") == {"ticks": 1} and eventpage._disk_load("skychamp") is None
eventpage.data = lambda key=None: dict(DATA)
LIVE = {"updated": 1798542736, "kpis": {"watching": 706811, "live_channels": 581, "peak_today": 1016886},
        "platforms": [{"name": "YouTube", "viewers": 604283}],
        "live": [{"name": "<b>x</b>", "game": "BGMI", "platform": "kick", "viewers": 13934}]}
scene.live_data = lambda *a, **k: LIVE
scene.geo = lambda r="global": {"updated": 1798542736, "countries": [{"name": "India", "viewers": 707097, "channels": 586}]}
ranks.top = lambda *a, **k: {"updated": 1798542736, "rows": [{"name": f"S{i}", "platform": "youtube", "live_7d": 1000 + i, "peak_7d": 50} for i in range(30)]}
c = web.app.test_client()
page = lambda u: c.get(u).get_data(as_text=True)
for u in ("/", "/india"):
    h = page(u)
    assert h.count('id="ptx"') == 1 and "7,06,811 people were watching" in h and "&lt;b&gt;x&lt;/b&gt;" in h and "/e/bmic/" in h and "29 Dec 2026" in h, u
for u in ("/india/rankings", "/global/rankings"):
    h = page(u)
    assert "S9 (YouTube): 1,009 hours watched" in h and "S10 (" not in h, u          # ten rows, never the whole list
assert "India: 7,07,097 viewers" in page("/map") and 'id="ptx"' not in page("/map?embed=1")
h = page("/e/bmic/")
assert s.split(",")[0] in h and "SECRET" not in h and 'rel="canonical" href="' + web.SITE + '/e/bmic/"' in h
assert 'id="ptx"' not in page("/e/cegc/") and "canonical" not in page("/e/cegc/")   # a watch party is missing: stays closed

rp = RobotFileParser(); txt = page("/robots.txt"); rp.parse(txt.replace("$", "").splitlines())
G, rest = txt.split("User-agent: *", 1)
for b in ("Googlebot", "Bingbot", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "Perplexity-User", "Claude-SearchBot", "Claude-User"):
    assert f"User-agent: {b}\n" in G, b
for b in ("GPTBot", "ClaudeBot", "CCBot", "Google-Extended", "Bytespider", "meta-externalagent", "Applebot-Extended"):
    assert f"User-agent: {b}\n" not in txt and not rp.can_fetch(b, web.SITE + "/india"), b
assert "Allow: /e/bmic/$" in G and "/e/cegc/" not in txt and "/e/pmgc/" not in txt and "/api" not in txt and "Allow" not in rest
assert "/e/bmic/" in page("/sitemap.xml") and "/e/cegc/" not in page("/sitemap.xml")

def slow(*a, **k): time.sleep(5)
def boom(*a, **k): raise RuntimeError("x")
pt.WAIT = .3
scene.live_data = slow; t = time.time()
assert "7,06,811" in pt.add("/india", "<body></body>") and time.time() - t < 2          # slow: the last good copy
pt._LAST.clear(); scene.live_data = boom; pt._POOL = pt.ThreadPoolExecutor(2)
assert pt.add("/india", "<body></body>") == "<body></body>"                              # broken: the page as it was
print("PLAINTEXT OK"); os._exit(0)
