"""Channel search scans one joined string instead of looping over every channel; same results as the plain loop,
and fast on a million channels (8 Dec: 2 to 2.6 s a search). Run: python3 tests/test_search_fast.py"""
import os, random, string, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/s.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import scene
scene._db()
random.seed(7)
W = ["mortal", "snax", "gaming", "live", "bgmi", "gta", "india", "pro", "official", "tv", "x", "jonathan", "scout", "regal"]
by = {}
for i in range(1_000_000):
    nm = " ".join(random.choice(W) for _ in range(random.randint(1, 3))) + "".join(random.choice(string.ascii_lowercase) for _ in range(3))
    tt = " ".join(random.choice(W) for _ in range(random.randint(0, 5)))
    by[f"yt:UC{i}"] = (f"yt:UC{i}", nm.title(), nm, tt, "youtube", "", "", None, "", tt, i % 3 == 0, random.randint(0, 10 ** 6))
scene._publish(by, {})
rows = scene._SIDX["rows"]


def old(q, region, limit=20):
    bn, bt = [], []
    for r in rows:
        if region == "in" and not r[10]:
            continue
        if q in r[2]:
            if len(bn) < limit:
                bn.append(r[0])
        elif len(bt) < limit and q in r[3]:
            bt.append(r[0])
        if len(bn) >= limit and len(bt) >= limit:
            break
    return bn, bt


scene._LIVE.clear()
worst = 0
for q in ("mortal", "snax gam", "zzq", "jonathan", "xa", "tv", "regalab", "live live", "qqqqq"):
    for region in ("global", "in"):
        t = time.time()
        r = scene.search(q, region)
        worst = max(worst, time.time() - t)
        got = [c["sid"] for c in r["channels"] if c["by"] == "name"], [c["sid"] for c in r["channels"] if c["by"] == "title"]
        assert got == old(q, region), (q, region)
assert worst < 0.5, worst
# saved to disk and read back after a restart: the same answers
a = scene.search("jonathan", "global")
scene._sidx_save()
scene._SIDX.update(rows=[], blobs={}, ts=0)
assert scene._sidx_load() and scene.search("jonathan", "global")["channels"] == a["channels"]   # (off on the site: SIDX_DISK)
print("SEARCH FAST OK", round(worst, 3), "s worst")
