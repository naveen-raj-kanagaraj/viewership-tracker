"""Hand dates for tournaments Liquipedia's list gives none (29 Nov: PGL Major Singapore 2026 kept a month of earlier
readings and a 631K peak from 31 Oct), and Honor of Kings events on the Arena of Valor wiki.
Run: python3 tests/test_tour_dates.py"""
import json, os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/d.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import liquipedia, store, events
events._db()
f = tempfile.mkdtemp() + "/tour_dates.json"
json.dump({"_about": "x", "PGL Major Singapore 2026": ["2026-11-24", "2026-12-13"]}, open(f, "w"))
liquipedia.DATES_FILE = f
store.kv_set("lp_tours", {"ts": 1, "tours": [
    {"id": "counterstrike/PGL/2026/Singapore", "wiki": "counterstrike", "game": "Counter-Strike 2", "page": "PGL/2026/Singapore",
     "name": "PGL Major Singapore 2026", "full": "PGL 2026 Singapore", "series": "PGL", "status": "ongoing", "start": None, "end": None, "url": "u"},
    {"id": "x/y", "wiki": "dota2", "game": "Dota 2", "page": "y", "name": "Other Cup", "full": "y", "series": "y", "status": "ongoing",
     "start": "2026-11-20", "end": "2026-11-29", "url": "u"}]})
liquipedia._CACHE["ts"] = 0
t = {x["name"]: x for x in liquipedia.tours()}
assert (t["PGL Major Singapore 2026"]["start"], t["PGL Major Singapore 2026"]["end"]) == ("2026-11-24", "2026-12-13")
assert t["Other Cup"]["start"] == "2026-11-20"                    # Liquipedia's own dates are never replaced
assert store.kv_get("lp_tours")["tours"][0]["start"] is None       # the stored list is not changed
from tracker import scene
assert scene._start_ts("PGL Major Singapore 2026")
# Honor of Kings on the Arena of Valor wiki
p = liquipedia.parse("arenaofvalor", "* Ongoing\n** Honor_of_Kings_Nation_Clash/2026 | Nation Clash 2026 | startdate=Nov 20 | enddate=Nov 29")
assert p[0]["game"] == "Honor of Kings", p
assert liquipedia.game_ok(p[0], "Honor of Kings") and liquipedia.game_ok(p[0], "Arena of Valor")
print("TOUR DATES OK")
