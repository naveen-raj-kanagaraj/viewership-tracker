"""A channel's video history is stored in pieces, the write lock let go between them (29 Dec: one write held every other
one for 43 s). Run: python tests/test_refresh_videos.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
os.environ.pop("YOUTUBE_API_KEY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import scene, store, ytextra

now = int(time.time())
sid = "yt:UCvids"
with store._lock:
    c = ytextra._db()
    c.execute("INSERT INTO sc_channels (sid, name, platform, game) VALUES (?,?,?,?)", (sid, "Vids", "youtube", "Other"))
    c.commit()
vids = [{"id": f"v{i:04d}", "ts": now - i * 60, "title": f"BGMI scrims {i}", "views": i, "cat": 20} for i in range(950)]
ytextra._yt_tab_all = lambda ident, tab, since, pages: vids if tab == "videos" else []
slices, orig = [], store.write_slices
def spy(sql, rows, n=1000):
    slices.append((len(rows), n))
    return orig(sql, rows, n)
store.write_slices = spy
ytextra._refresh_videos(sid, True)
c = ytextra._db()
assert c.execute("SELECT COUNT(*) FROM yt_videos WHERE sid=?", (sid,)).fetchone()[0] == 950
assert slices == [(950, 100)], slices
assert tuple(c.execute("SELECT game, ytcat FROM sc_channels WHERE sid=?", (sid,)).fetchone()) == ("BGMI", ytextra.YT_CATS[20])
assert (store.kv_get(f"vids:{sid}") or {}).get("full")
vids[0]["views"] = 5000                                    # a second read updates, never doubles
ytextra._refresh_videos(sid, True)
assert c.execute("SELECT COUNT(*), MAX(views) FROM yt_videos WHERE sid=?", (sid,)).fetchone()[:] == (950, 5000)
ytextra._yt_tab_all = lambda *a, **k: []                    # nothing came back: marked to try again
ytextra._refresh_videos("yt:UCnone", True)
assert "yt:UCnone" in ytextra._VFAIL
print("REFRESH VIDEOS OK")
