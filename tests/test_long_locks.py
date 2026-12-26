"""26 Dec: after an update pages timed out while daily clean-ups held the write lock (143 s, 93 s). They now delete in
slices, run once a day also over restarts, and the daily review's file does not restart the site."""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/l.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, chatstats, vidpage, autoupdate, datarepo, ytextra
now = time.time()
c = vidpage._db()
old, new = now - (vidpage.HIST_KEEP_DAYS + 2) * 86400, now - 3600
with store._lock:
    c.executemany("INSERT INTO yt_vhist (vid, ts, views) VALUES (?,?,1)", [(f"v{i:05d}", int(t)) for i in range(2500) for t in (old, old + 60, new)])
    c.commit()
assert vidpage.prune_once(n=700) == 5000
assert c.execute("SELECT COUNT(*), MIN(ts) FROM yt_vhist").fetchone()[:] == (2500, int(new))
c = chatstats._db()
with store._lock:
    c.executemany("INSERT INTO chat_aud VALUES (?,?,?)", [("a", i, "2020-01-01") for i in range(4500)] +
                  [(s, i, ytextra._day(now)) for s in ("a", "b") for i in range(10000, 10050)])
    c.commit()
assert chatstats.overlap_once() == 2
assert c.execute("SELECT COUNT(*) FROM chat_aud").fetchone()[0] == 100
assert autoupdate._not_running("overrides.json") and not autoupdate._not_running("tracker/web.py")
# the data push: failures in a row wait longer
store.kv_set("datarepo_last", {"result": "failed: x", "ts": now, "fails": 1}); assert datarepo.due(now + 901) == "catchup"
store.kv_set("datarepo_last", {"result": "failed: x", "ts": now, "fails": 4})
assert datarepo.due(now + 3600) is None and datarepo.due(now + 7201) == "catchup"
print("LONG LOCKS OK")
