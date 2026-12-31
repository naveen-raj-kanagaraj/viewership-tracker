"""31 Dec: rebuilding the search indexes must not grow the tracker's memory. Run: python3 tests/test_index_memory.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/m.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, scene, ranks, ytextra, profiles, vsearch
scene._db(); ytextra._db(); profiles._db()
c = store.main()
c.executemany("INSERT INTO sc_channels (sid, platform, name, india) VALUES (?,?,?,1)",
              [(f"yt:UC{i}", "youtube", f"Channel {i}") for i in range(500)])
c.commit()
ranks._R["rows"] = {"yt:UC7": {"name": "Channel 7", "platform": "youtube", "country": "IN", "peak_all": 900, "game": "BGMI"}}
scene._search_build()
a = {r[0]: r for r in scene._SIDX["rows"]}
c.execute("UPDATE sc_channels SET name='Renamed' WHERE sid='yt:UC3'"); c.commit()
ranks._R["rows"]["yt:UC7"]["peak_all"] = 1500
scene._search_build()
b = {r[0]: r for r in scene._SIDX["rows"]}
assert len(a) == len(b) == 500
assert sorted(s for s in b if b[s] is not a[s]) == ["yt:UC3", "yt:UC7"], "unchanged rows must be the same objects"
assert b["yt:UC3"][1] == "Renamed" and b["yt:UC7"][11] == 1500 and scene._SIDX["rows"][0][0] == "yt:UC7"
print("SEARCH INDEX KEEPS UNCHANGED ROWS OK")

now = int(time.time())
def add(vid, title):
    c.execute("INSERT INTO yt_videos (vid, sid, ts, title, views, live, short) VALUES (?,?,?,?,?,0,0)", (vid, "yt:UC1", now, title, 5000)); c.commit()
add("aaaaaaaaaaa", "Grand finals day one")
vsearch.MEM_FLOOR = 0
assert vsearch.build_separate(), vsearch._V
assert vsearch._V["n"] == 1 and vsearch.health()["phase"] is None
assert [v for _, v in vsearch.find("grand finals")] == ["aaaaaaaaaaa"]
add("bbbbbbbbbbb", "Grand finals day two")
assert vsearch.add_new() == 1
vsearch._save()                                    # the newest videos are in the saved file
vsearch._V.update(tiers={}, pend={}, n=0, ts=0, maxrow=0)
assert vsearch._load() and sorted(v for _, v in vsearch.find("grand finals")) == ["aaaaaaaaaaa", "bbbbbbbbbbb"]
os.environ["VIDX_MEM_FLOOR"] = "99999999"          # no memory: the child waits, then gives up; the index in use stays
import subprocess
r = subprocess.run([sys.executable, "-c", "from tracker import vsearch, scene, store; scene._SCHEMA_OK[store.DB_PATH]=True; "
                    "vsearch.build(wait_mem=1); print(vsearch._V.get('saved'), bool(vsearch._V['stopped']))"],
                   cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), capture_output=True, text=True, timeout=120)
assert r.stdout.strip().endswith("None True"), (r.stdout, r.stderr)
# rebuilds start in the quiet hours only, and at once when there is no index
g = time.gmtime
class T:
    def __init__(s, h): s.tm_hour = h
vsearch._V["ts"] = time.time() - 30 * 3600
vsearch.time.gmtime = lambda *a: T(9)
assert not vsearch._due()
vsearch.time.gmtime = lambda *a: T(18)
assert vsearch._due()
vsearch._V["ts"] = 0; vsearch.time.gmtime = lambda *a: T(9)
assert vsearch._due()
vsearch.time.gmtime = g
print("VIDEO INDEX IN ITS OWN PROCESS OK")

# titles are UTF-8 bytes: one Hindi title does not double the other 50,000; a file saved the old way still loads
its = [(100 - i, f"vid{i:08d}", t, 1) for i, t in enumerate(["bgmi finals day one", "बीजीएमआई फाइनल live", "gta v rp"])]
g_ = vsearch._segment(list(its))
assert isinstance(g_["text"], bytes)
old = dict(g_, text="\n".join(x[2] for x in its) + "\n", starts=None)
new = vsearch._to_bytes(old)
assert new["text"] == g_["text"] and new["starts"] == g_["starts"]
for q, want in (("फाइनल", ["vid00000001"]), ("live", ["vid00000001"]), ("finals bgmi", ["vid00000000"]), ("gta", ["vid00000002"])):
    out = []
    vsearch._seg_find(new, max(q.split(), key=len), q.split(), True, out, 5)
    assert [v for _, v in out] == want, (q, out)
print("VIDEO TITLES AS UTF-8 OK")
