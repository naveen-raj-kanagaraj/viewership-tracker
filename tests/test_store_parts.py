"""A scan and the channel stats are stored in parts, the write lock let go between them (29 Dec: 79 s and 39 s in one
hold), and nothing is lost or counted twice. Run: python tests/test_store_parts.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import scene, store, ytextra

N = 1700
T = int(time.time()) - 600
def rows(v):
    return [{"sid": f"yt:UC{i:04d}", "platform": "youtube", "name": f"c{i}", "url": "", "game": "BGMI", "viewers": v + i,
             "title": "t", "tour": "Cup X" if i < 20 else None, "streams": {f"vid{i:05d}": v + i}} for i in range(N)]
c = scene._db()
holds, acq = [], store._Lock.acquire
def spy(self, *a, **k):
    ok = acq(self, *a, **k)
    if store._tl.held == 1:
        holds.append(sys._getframe(2).f_code.co_name)
    return ok
store._Lock.acquire = spy
c.execute("INSERT INTO sc_samples VALUES (?,?,?,?)", (T - 30 * 86400, "yt:old", 5, "BGMI")); c.commit()
scene._store(rows(100), T, None)
n1 = len(holds)
scene._store(rows(200), T + 120, T)
store._Lock.acquire = acq
assert n1 > 10, n1                                           # let go many times, not once
one = lambda q, *a: c.execute(q, a).fetchone()[0]
assert one("SELECT COUNT(*) FROM sc_samples") == 2 * N       # and the old reading is gone
assert one("SELECT COUNT(*) FROM sc_channels") == N and one("SELECT COUNT(*) FROM sc_daily") == N
assert one("SELECT peak FROM sc_daily WHERE sid='yt:UC0005'") == 205
assert abs(one("SELECT mins FROM sc_daily WHERE sid='yt:UC0005'") - (scene.SCENE_SEC / 60 + 2)) < .01
assert tuple(c.execute("SELECT n, peak FROM sc_vstreams WHERE vid='vid00005'").fetchone()) == (2, 205)
assert one("SELECT COUNT(*) FROM sc_tour_ch WHERE tour='Cup X'") == 20
assert one("SELECT viewers FROM sc_reg WHERE region='global' AND game=? AND ts=?", scene.ALL, T + 120) == sum(200 + i for i in range(N))
assert set(scene.CYCLE["parts"]) >= {"samples", "channels", "daily", "titles", "streams", "totals", "tournaments"}

# channel stats: today's numbers in, an Indian channel marked, old readings dropped, the whole-table steps once an hour
now = int(time.time())
ytextra._db()
c.execute("UPDATE sc_channels SET india=0")
c.execute("UPDATE sc_channels SET country='IN' WHERE sid='yt:UC0009'")      # marked by the hourly step
c.execute("INSERT INTO sc_intra VALUES ('yt:UC0001', ?, 1, 1)", (now - (ytextra.INTRA_DAYS + 5) * 86400,)); c.commit()
ytextra._META["UC0001"] = {"topic": "Gaming", "country": "IN", "name": "New", "logo": "", "lang": "", "text": ""}
ytextra._META["UC0002"] = {"topic": "", "country": "US", "name": "", "logo": "", "lang": "", "text": ""}
ytextra.save_stats({f"UC{i:04d}": (i, i * 10, 3) for i in range(450)})
assert one("SELECT COUNT(*) FROM sc_chstats") == 450 and one("SELECT COUNT(*) FROM sc_intra") == 450
assert {r[0] for r in c.execute("SELECT sid FROM sc_channels WHERE india=1")} == {"yt:UC0001", "yt:UC0009"}
assert tuple(c.execute("SELECT name, topic, country FROM sc_channels WHERE sid='yt:UC0001'").fetchone()) == ("New", "Gaming", "IN")
assert "UC0001" not in ytextra._META
print("STORE PARTS OK")
