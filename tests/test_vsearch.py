"""Videos in the search bar (tracker/vsearch.py, owner 19 Dec). Run: python3 tests/test_vsearch.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, scene, ytextra, vsearch
scene._db(); ytextra._db()
c = store.main()
c.executemany("INSERT INTO sc_channels (sid, platform, name, url, logo, india) VALUES (?,?,?,?,?,?)",
              [("yt:UCsnax", "youtube", "Snax Gaming", "u", "", 1), ("yt:UCmr", "youtube", "MrBeast", "u", "", 0)])
V = [("aaaaaaaaaaa", "yt:UCsnax", "PMGC 2026 Grand Finals Day 2 🔥 Watch Party", 900000, 1),
     ("bbbbbbbbbbb", "yt:UCsnax", "BGMI Scrims | Day 2", 5000, 1),
     ("ccccccccccc", "yt:UCmr", "I Spent 50 Hours In A Grand Finals Arena", 50000000, 0),
     ("ddddddddddd", "yt:UCmr", "tiny video grand finals", 20, 0)]           # every video counts, however small
c.executemany("INSERT INTO yt_videos (vid, sid, ts, title, views, live) VALUES (?,?,?,?,?,?)",
              [(v, s, int(time.time()) - 3600, t, n, lv) for v, s, t, n, lv in V])
c.execute("INSERT INTO sc_vstreams VALUES ('aaaaaaaaaaa','yt:UCsnax',1,2,417921,1,1,1)")
c.commit()
vsearch.build()
assert vsearch.health()["videos"] == 4 and vsearch.health()["of"] == 4 and vsearch.health()["from_score"] == 0, vsearch.health()
# every word, any order, case and emoji ignored; most watched first; India only on the India page
assert [v for _, v in vsearch.find("grand finals", "global")] == ["ccccccccccc", "aaaaaaaaaaa", "ddddddddddd"]
assert [v for _, v in vsearch.find("finals PMGC", "global")] == ["aaaaaaaaaaa"]
assert [v for _, v in vsearch.find("grand finals", "in")] == ["aaaaaaaaaaa"]
assert vsearch.find("zz", "global") == [] and vsearch.find("nothing here", "global") == []
r = vsearch.search("pmgc grand finals", "in")
assert r[0]["vid"] == "aaaaaaaaaaa" and r[0]["title"].startswith("PMGC 2026") and r[0]["channel"] == "Snax Gaming"
assert r[0]["peak"] == 417921 and r[0]["views"] == 900000 and r[0]["thumb"].endswith("/aaaaaaaaaaa/mqdefault.jpg")
# a video added after the build is found within NEW_EVERY (even with few views yet)
c.execute("INSERT INTO yt_videos (vid, sid, ts, title, views, live) VALUES ('eeeeeeeeeee','yt:UCsnax',1,'GPA LAN Day 1 Grand Finals',3,1)")
c.commit()
vsearch.add_new()
assert "eeeeeeeeeee" in [v for _, v in vsearch.find("gpa lan", "in")]
# live now, not in the table yet: from the scan's live list
scene._LIVE["yt:UCnew"] = {"sid": "yt:UCnew", "platform": "youtube", "name": "New Caster", "title": "Google Play Arena LAN Grand Finals",
                           "streams": {"fffffffffff": 12345}, "india": True, "logo": ""}
r = vsearch.search("google play arena", "in")
assert r[0]["vid"] == "fffffffffff" and r[0]["now"] == 12345
# the search answer carries them
j = scene.search("grand finals", "global")
assert "videos" in j and {"ccccccccccc", "aaaaaaaaaaa"} <= {v["vid"] for v in j["videos"]}
# more videos than memory allows: the smallest wait, the biggest are all in, health says from what score
vsearch.VIDX_MB = 0
vsearch.MEM_FLOOR, mf = 0, vsearch._mem_free
vsearch._mem_free = lambda: 0.00015 + 0            # 150 bytes of room
vsearch.build()
h = vsearch.health()
assert h["from_score"] > 0 and h["videos"] < h["of"], h
vsearch._mem_free = mf; vsearch.VIDX_MB = 3500
from tracker import scenepage
h = scenepage.build_html("global") if hasattr(scenepage, "build_html") else ""
print("VSEARCH OK")
# 24 Dec: saved to disk and loaded after a restart (no rebuild), new videos added on top; filters
vsearch.MEM_FLOOR = 0
vsearch.build()                                    # build() saves it
assert vsearch.health()["from_score"] == 0 and vsearch.health()["saved_min_ago"] is not None
assert os.path.exists(vsearch._disk_path())
n = vsearch._V["n"]
vsearch._V.update(tiers={}, pend={}, n=0, ts=0, maxrow=0)
assert vsearch._load() and vsearch._V["n"] == n and "aaaaaaaaaaa" in [v for _, v in vsearch.find("grand finals", "global")]
c.execute("INSERT INTO yt_videos (vid, sid, ts, title, views, live, short) VALUES ('ggggggggggg','yt:UCsnax',?,'Grand finals clutch #shorts',9000,0,1)", (int(time.time()),))
c.commit()
vsearch.add_new()
assert [v["vid"] for v in vsearch.search("grand finals", "global", 10, vkind="short")] == ["ggggggggggg"]
assert "ggggggggggg" not in [v["vid"] for v in vsearch.search("grand finals", "global", 10, vkind="video")]
assert [v["vid"] for v in vsearch.search("grand finals", "global", 10, vkind="any", order="date") if not v["now"]][0] == "ggggggggggg"   # live now first, then newest
print("VSEARCH DISK OK")
