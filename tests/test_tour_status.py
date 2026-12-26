"""Tournament status follows the dates, not the status last read from Liquipedia (19 Dec: Liquipedia answering 429 for
days left FFWS, CEGC and PIC 'ongoing' weeks after they ended). Run: python3 tests/test_tour_status.py"""
import os, sys, tempfile
from datetime import date
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, liquipedia
T = lambda n, st, s, e: {"id": n, "name": n, "game": "Free Fire", "status": st, "start": s, "end": e, "wiki": "freefire", "url": "", "tier": "S"}
store.kv_set("lp_tours", {"ts": 1, "tours": [T("FFWS Global Finals 2026", "ongoing", "2026-11-06", "2026-11-28"),
                                             T("LAFF 2026 Split 2", "ongoing", "2026-12-04", "2026-12-20"),
                                             T("Yesterday Cup", "ongoing", "2026-12-15", "2026-12-19"),
                                             T("Next Week Cup", "ongoing", "2026-12-27", "2026-12-30"),
                                             T("No Dates Cup", "ongoing", None, None)]})
liquipedia._today = lambda: date(2026, 12, 20)
liquipedia._CACHE["ts"] = 0
liquipedia.HAND_FILE = ""          # only this test's own tournaments
st = {t["name"]: t["status"] for t in liquipedia.tours()}
assert st == {"FFWS Global Finals 2026": "completed", "LAFF 2026 Split 2": "ongoing", "Yesterday Cup": "completed",
              "Next Week Cup": "upcoming", "No Dates Cup": "ongoing"}, st
act = {t["name"] for t in liquipedia.active()}
assert act == {"LAFF 2026 Split 2", "Yesterday Cup", "No Dates Cup"}, act     # streams still matched a day after the end
print("TOUR STATUS OK")
