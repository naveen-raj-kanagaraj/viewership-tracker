"""A finished tournament stops being live (owner, 14 Dec: PGL Major Singapore ended 13 Dec, still showed live the
next afternoon with 1,605 watching replays). Run: python3 tests/test_tour_over.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import scene, events
INFO = {"PGL Major Singapore 2026": {"name": "PGL Major Singapore 2026", "end": "2026-12-13"},
        "Running Cup": {"name": "Running Cup", "end": None}}
scene._lp_named = lambda n: INFO.get(n)
T = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=events.REPORT_TZ).timestamp()
assert not scene.tour_over("PGL Major Singapore 2026", T("2026-12-13 23:00"))   # final night
assert not scene.tour_over("PGL Major Singapore 2026", T("2026-12-14 09:00"))   # a final running into the IST morning
assert scene.tour_over("PGL Major Singapore 2026", T("2026-12-14 14:05"))       # the next afternoon: over
assert not scene.tour_over("Running Cup", T("2027-01-01 00:00")) and not scene.tour_over("Unknown", T("2027-01-01 00:00"))
# re-runs and highlights are never live broadcasts of a tournament
for t_ in ("RERUN: FURIA CAMPEÃ PGL Major Singapore 2026!", "[UA] RERUN l PGL Major Singapore 2026 : HIGHLIGHTS", "Grand Final replay"):
    assert scene._T_NOT.search(t_), t_
assert not scene._T_NOT.search("PGL Major Singapore 2026 Grand Final LIVE") and not scene._T_NOT.search("Runner Gaming live")
# a stream naming a finished tournament isn't filed under it
scene._lp_matchers = lambda: []
scene._LPM["ts"] = 1
scene._tour_cached = lambda t, g, ts: "PGL Major Singapore 2026" if "PGL" in t else None
scene.tour_over = lambda n, now=None: n == "PGL Major Singapore 2026"
assert scene.tournament("REPLAY PGL Major Singapore final", "Counter-Strike 2") is None
print("TOUR OVER OK")
