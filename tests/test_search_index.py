"""The search index (site search and the Ask box's channel lookup) builds without scanning sc_daily (7 Dec: that scan
of 8 GB was cut off by the WAL checkpointer every time, so after a restart only live channels could be found).
Run: python3 tests/test_search_index.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/s.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, scene, ranks, ytextra, profiles, ask_tools as A
scene._db(); ytextra._db(); profiles._db()
c = store.main()
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES (?,?,?,1,'IN')",
              [("yt:UCsnax", "youtube", "Snax Gaming"), ("yt:UCtiny", "youtube", "Snax Fan")])
c.commit()
ranks._R["rows"] = {"yt:UCsnax": {"name": "Snax Gaming", "platform": "youtube", "country": "IN", "peak_all": 152878, "size": 2740000, "game": "PUBG Mobile", "live_30d": 9000}}
seen = []
_ex = store._reader
class Spy:
    def __init__(self, c): self.c = c
    def execute(self, q, *a):
        seen.append(q)
        return self.c.execute(q, *a)
    def __getattr__(self, k): return getattr(self.c, k)
store_conn = scene._db
scene._db = lambda: Spy(store_conn())
scene._search_build()
scene._db = store_conn
assert not any("sc_daily" in q for q in seen), seen
assert scene._SIDX["ts"] and [r[1] for r in scene._SIDX["rows"]][0] == "Snax Gaming", scene._SIDX["rows"]
assert "PUBG Mobile" in scene._SIDX["games"]
assert [x["name"] for x in scene.search("snax", "global")["channels"]][0] == "Snax Gaming"
assert A.find_channel("snax gaming")["matches"][0]["sid"] == "yt:UCsnax"
print("SEARCH INDEX OK")

# sc_channels can't be read at all (the server on 7 Dec): the rankings' channels are still found
scene._SIDX.update(ts=0, rows=[], busy=False)
class Broken:
    def execute(self, *a): raise __import__("sqlite3").OperationalError("interrupted")
scene._db, _real = (lambda: Broken()), scene._db
scene.time.sleep, _sl = (lambda s: None), scene.time.sleep
scene._search_build()
scene._db, scene.time.sleep = _real, _sl
assert scene._SIDX["ts"] and scene._SIDX["failed"] >= 1 and [r[1] for r in scene._SIDX["rows"]] == ["Snax Gaming"], scene._SIDX
assert A.find_channel("snax")["matches"][0]["sid"] == "yt:UCsnax"
print("SEARCH INDEX WITHOUT SC_CHANNELS OK")
