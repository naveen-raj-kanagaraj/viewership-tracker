"""Hand-kept tournaments (owner, 26 Dec: Honor of Kings' KIC was missing while the automatic lists were refused): listed,
matched, searched, and never doubled. Arena of Valor stays apart from Honor of Kings. Run: python3 tests/test_tours_hand.py"""
import os, sys, tempfile
from datetime import date
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/h.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, liquipedia, scene, autoev, events
store.kv_set("lp_tours", {"ts": 1, "tours": [
    {"id": "arenaofvalor/AIC/2026", "wiki": "arenaofvalor", "game": "Arena of Valor", "page": "AIC/2026", "name": "AIC 2026", "full": "AIC 2026",
     "series": "AIC", "status": "ongoing", "start": "2026-12-03", "end": "2026-12-27", "url": ""}]})
liquipedia._today = lambda: date(2026, 12, 26); liquipedia._CACHE["ts"] = 0
T = liquipedia.tours(); names = [t["name"] for t in T]
assert names.count("AIC 2026") == 1 and "KIC 2026" in names and len(names) == len(set(names)), names
assert sum(n.startswith("REDSEC") for n in names) == 3
act = {t["name"] for t in liquipedia.active()}
assert {"KIC 2026", "AIC 2026", "M8 World Championship", "United21 Season 60"} <= act and "PGL Bucharest 2027" not in act, act
for title, game, want in [
    ("[EN] KIC 2026 | Group Stage Day 1", "Honor of Kings", "KIC 2026"), ("KIC 2026 Group Stage Hari Ke-1", "Other", "KIC 2026"),
    ("2026 Honor of Kings International Championship | NAVI vs GEEKAY", "Honor of Kings", "KIC 2026"),
    ("S8UL vs DOMINATOR WATCH PARTY | KIC 2026", "Honor of Kings", "KIC 2026"),
    ("TRỰC TIẾP: ANK GAMING vs FPT POLYTECHNIC | AIC 2026", "Honor of Kings", "AIC 2026"),
    ("[LIVE] M8 WILD CARD Hari ke-4| ID", "Mobile Legends", "M8 World Championship"),        # MPL Indonesia's own title
    ("M80 vs Wildcard | BLAST R6 Day 8", "Rainbow Six Siege", None), ("M8 competition BMW race", "Other", None),
    ("Honor of Kings Live GRAND BOUNTY DAY! Rank Challenge", "Honor of Kings", None),
    ("KICK 2 Ravi Teja full movie 2026", "Other", None), ("Rank push chess", "Chess", None),
    ("KIC 2026 highlights", "Honor of Kings", None)]:
    assert scene.tournament(title, game) == want, (title, scene.tournament(title, game))
assert scene.classify("Honor of Kings", "Liên Quân Mobile leo rank") == "Arena of Valor"
assert scene.classify("", "Honor of Kings ranked") == "Honor of Kings" and scene.classify("", "Garena Free Fire live") == "Free Fire"
jobs = scene.tour_jobs(1000.0)
assert len(jobs) <= scene.TOUR_YT_JOBS and any(j[0] == "KIC 2026" and j[1] == "channel" for j in jobs)
asked, chk = [], []
S = lambda v, c, t: {"vid": v, "channel": c, "channel_id": c, "title": t, "viewers": 500, "logo": ""}
scene.yt_search = lambda q, g: asked.append(q) or [S("a" * 11, "UCofficial", "[EN] KIC 2026 Day 1"), S("b" * 11, "UCrandom", "Honor of Kings ranked grind")]
events.check_channel = lambda c: chk.append(c) or S("c" * 11, c, "KIC 2026 | Bahasa Indonesia")
seen = set()
for i in range(12):
    found = {}; scene.tour_youtube(found, {}, 1000.0 + 300 * i); seen |= set(found)
assert "yt:UCofficial" in seen and "yt:UCrandom" not in seen and "yt:UC37Te9PzSLOpBHKIM85BZeg" in seen
_ok = scene.yt_search, events.check_channel
def _no(*a): raise RuntimeError("403")
scene.yt_search = events.check_channel = _no; er = {}
scene.tour_youtube({}, er, 9000.0); assert scene._TOURQ["at"] - 9000.0 + scene.TOUR_YT_SEC == 900 and er      # refused: a rest
scene.yt_search, events.check_channel = _ok
on = [t for t in liquipedia.active() if t["status"] == "ongoing"]
assert all(any(q in asked for q in (t.get("queries") or [t["name"]])) for t in on)           # everyone gets a turn
ov = scene.tours_overview("global")
rows = ov["ongoing_no_streams"] + ov["tournaments"]
assert "KIC 2026" in {r["name"] for r in rows} and "liquipedia" not in str(ov).lower()       # no outside address
assert not [t for t in autoev.candidates(T, date(2026, 12, 26), {}) if t.get("hand")]        # no tracker slot unless India watches
assert [t["name"] for t in autoev.candidates(T, date(2026, 12, 26), {"KIC 2026": 9000})] == ["KIC 2026"]
print("TOURS HAND OK")
