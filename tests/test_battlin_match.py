"""Battlin Open (owner, 29 Nov: "why this aint showing? watch parties n all?"): co-streams name it by its brand
alone ('Battlin Grand Finals Day-3 - WATCHPARTY'), a number is nobody's own word ('PMGO ... Season 2' is not
'Battlin Open Track 2'), and Battlin is BGMI (KRAFTON India's platform), not PUBG Mobile.
Run: python3 tests/test_battlin_match.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/b.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta, timezone
from tracker import liquipedia, scene, store, autoev, events

d = datetime.now(timezone.utc)
a, b = (d - timedelta(days=2)).strftime("%b %d"), (d + timedelta(days=1)).strftime("%b %d")
RAW = {"pubgmobile": f"""*Ongoing
** Battlin_Open/Season_1/Track_2 | Battlin Open Track 2 | startdate={a} | enddate={b}
""", "honorofkings": f"""*Ongoing
** Nation_Clash/2026 | Nation Clash 2026 | startdate={a} | enddate={b}
""", "fortnite": f"""*Ongoing
** Night_Shift/66/EU | Night Shift #66 - EU | startdate={a} | enddate={b}
"""}
T = []
for w, raw in RAW.items():
    T += liquipedia.parse(w, raw)
bt = next(t for t in T if t["name"] == "Battlin Open Track 2")
assert bt["game"] == "BGMI", bt
bt["game"] = "PUBG Mobile"                      # as read before 29 Nov: the list fixes it when it loads
store.kv_set("lp_tours", {"ts": time.time(), "tours": T})
liquipedia._CACHE["ts"] = 0
assert next(t for t in liquipedia.tours() if t["name"] == "Battlin Open Track 2")["game"] == "BGMI"

tm = scene.tournament
B = "Battlin Open Track 2"
assert tm("Battlin Open Season-1 | Grand Finals | Day-3", "BGMI") == B
assert tm("Battlin Grand Finals Day-3 - WATCHPARTY WITH SNAX", "BGMI") == B
assert tm("BATTLIN GRAND FINALS D3 Ft TAG,GODL,RNTX SOUL IN GC GRANDS", "PUBG Mobile") == B
assert tm("[EN] 2026 PMGO S2 Main Event | Grand Finals Day 2 | PUBG MOBILE GLOBAL OPEN Season 2", "PUBG Mobile") != B
assert tm("battlin ranked push with subs", "BGMI") is None              # the brand without anything of a broadcast
assert tm("Battlin Grand Finals Day 3", "Valorant") != B                # another game
# common first words are not brands: 'Nation' and 'Night' alone don't name a tournament
assert tm("nation day 2 live", "Honor of Kings") != "Nation Clash 2026"
assert tm("late night grind day 3 live", "Fortnite") != "Night Shift #66 - EU"
assert tm("Nation Clash 2026 Day 2", "Honor of Kings") == "Nation Clash 2026"

# a tracker made before Battlin was known as BGMI is set to BGMI when the trackers load
store.kv_set("auto_presets", {"lp-battlin-open-8abb": {"name": B, "game": "PUBG Mobile", "lp": "pubgmobile/Battlin_Open/Season_1/Track_2",
                                                     "kick": {"official": ["upthrustesports"], "category": ["PUBG Mobile"]},
                                                     "twitch": {"official": [], "category": ["PUBG MOBILE"]}, "match": [B.lower()]}})
autoev.load()
p = events.PRESETS["lp-battlin-open-8abb"]
assert p["game"] == "BGMI" and "Battlegrounds Mobile India" in p["kick"]["category"] and p["kick"]["official"] == ["upthrustesports"], p
print("BATTLIN OK")
