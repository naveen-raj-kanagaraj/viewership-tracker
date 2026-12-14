"""Published final numbers for a scanned-only tournament replace lower scan numbers, worldwide only."""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/t.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import scene
o = {"peak": 1979587, "hw": 27533300, "days": [{"day": "2026-12-12", "peak": 1235883}, {"day": "2026-12-13", "peak": 1979587}, {"day": "2026-12-01", "peak": 558722}]}
scene.tour_fix("PGL Major Singapore 2026", o, "global")
assert o["peak"] == 2324958 and o["hw"] == 65730675 and [d["peak"] for d in o["days"]] == [1501448, 2324958, 558722], o
i = {"peak": 5, "hw": 5, "days": []}
scene.tour_fix("PGL Major Singapore 2026", i, "in")
assert i["peak"] == 5
assert scene.tour_fix("Other", {"peak": 1}) == {"peak": 1}
print("TOUR FIX OK")
