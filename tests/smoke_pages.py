"""The page check every update must pass before the live site restarts on it (tracker/autoupdate.py runs this in a
separate process). An empty database, every event page and API answer the site serves: any 5xx fails the update.
12 Dec: a bug in the PMGC corrections gave every event page without corrections a 500 (CEGC, live, 50 minutes).

Run: python3 tests/smoke_pages.py   (exit 0 = fine)"""
import os
import sys
import tempfile
import time

os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/smoke.db"
for k in ("YOUTUBE_API_KEY", "TWITCH_CLIENT_ID", "TWITCH_CLIENT_SECRET", "KICK_CLIENT_ID", "KICK_CLIENT_SECRET"):
    os.environ.pop(k, None)                         # no outside calls
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

t0 = time.time()
from tracker import events, web, eventpage          # noqa: E402

# never write where the site keeps its files (12 Dec: empty event pages saved over data/evcache): a temp folder
eventpage.DISK = tempfile.mkdtemp() + "/evcache"

for k in list(events.PRESETS):                      # every event the site knows, so its pages really build
    try:
        if not events.get(k):
            events.create(k)
    except Exception as e:
        print(f"smoke: could not set up {k}: {e}")
c = web.app.test_client()
urls = ["/", "/global", "/india", "/india/charts", "/global/charts", "/api/charts?day=2026-12-11&region=in",
        "/api/scene/live", "/api/home?region=in", "/api/home?region=global", "/api/health", "/api/india/twitch_candidates?auth=1",
        "/india/v/JAEEk5wVynk", "/global/ch/twitch:pgl", "/india/ch/yt:UCQfBN7Ut5TiZJAhMo_Rgfyw",
        "/events", "/events?region=global", "/api/events", "/india/c/bgmi", "/global/s/esports", "/predict/pmgc", "/predict/season", "/india/rankings", "/global/moments"]
for k in list(events.PRESETS):
    urls += [f"/e/{k}/", f"/e/{k}/data", f"/e/{k}/now"]

bad = []
for u in urls:
    try:
        r = c.get(u, headers={"Accept-Encoding": ""})
        if r.status_code >= 500 or (u.startswith("/e/") and r.status_code == 404):
            bad.append(f"{u} -> {r.status_code}")
    except Exception as e:
        bad.append(f"{u} -> {type(e).__name__}: {str(e)[:160]}")
    if time.time() - t0 > 200:
        print("smoke: out of time, stopped at", u)
        break

# the corrections on a built copy, for every event (CEGC has none, PMGC has several)
for k in list(events.PRESETS):
    for out in ({}, {"peak": 5, "days": [], "summary": {"peak": 5, "hours": 1, "airtime_h": 1, "day_rows": []},
                     "last_broadcast": {"start": 1796983459, "peak": 5, "split": {"official": 2, "watch": 3}, "streams": []}}):
        try:
            eventpage.peak_fix(k, out)
            eventpage._settled(dict(out), k)
        except Exception as e:
            bad.append(f"peak_fix {k}: {type(e).__name__}: {str(e)[:160]}")

if bad:
    print("SMOKE FAILED:\n" + "\n".join(bad[:30]))
    sys.exit(1)
print(f"SMOKE OK: {len(urls)} pages in {time.time() - t0:.0f}s")
os._exit(0)                                         # background threads: don't wait for them
