"""The detailed line of big live streams, and which broadcast counts as the last one (2 Jan).
Run: python3 tests/test_livecurve.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/l.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, scene, ytextra, livecurve as L, vidpage, events
from datetime import datetime
c = ytextra._db()
S = "yt:UCscout"
day = "2027-01-01"
d0 = int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp())
T = d0 + 21 * 3600
L.add(S, 400, True, T); L.add("yt:UCx", 3000, False, T); assert not L._BUF          # too small
for i in range(1530):                                                                # 51 minutes, every 2 seconds
    L.add(S, 531892 if i == 700 else 200000 + i * 100, True, T + i * 2)
assert len(L._BUF[S]) == 306
assert len(L.points(S, T, T + 4000)) == 306                                           # before it is written
assert L.flush() == 1 and not L._BUF
P = L.points(S, T, T + 4000)
assert len(P) == 306 and max(P, key=lambda p: p[1]) == [T + 1400, 531892], max(P, key=lambda p: p[1])
L.add(S, 9000, True, T + 3100); assert len(L.points(S, T, T + 4000)) == 307           # written and unwritten together
w, store.write_slices = store.write_slices, lambda *a, **k: 1 / 0                     # a failed write loses nothing
try:
    L.flush(); assert 0
except ZeroDivisionError:
    pass
store.write_slices = w
assert len(L.points(S, T, T + 4000)) == 307
m = L.merged([[T - 600, 5], [T + 50, 7], [T + 9000, 8]], P)
assert m[0] == [T - 600, 5] and m[-1] == [T + 9000, 8] and [T + 50, 7] not in m
assert L.merged([(1, 2)], []) == [[1, 2]]
big = L.merged([], [[T + i * 10, i] for i in range(9000)])
assert len(big) <= L.MAX_POINTS + 1 and big[-1][1] == 8999
# the share card's day: the detailed line, and the peak at its real time
with store._lock:
    k = [r[1] for r in c.execute("PRAGMA table_info(sc_daily)")]
    v = {"day": day, "sid": S, "game": "Other", "peak": 531892, "peak_at": T + 1600, "mins": 55.0, "hw": 380027}
    c.execute(f"INSERT INTO sc_daily ({','.join(x for x in k if x in v)}) VALUES ({','.join('?' for x in k if x in v)})", [v[x] for x in k if x in v])
    c.executemany("INSERT INTO sc_samples VALUES (?,?,?,?)", [(T + i * 300, S, 210000, "Other") for i in range(10)]); c.commit()
ytextra.past_streams = lambda s: {"streams": [{"id": "v1", "title": "WE ARE BACK", "views": 5, "secs": 3672, "ts": T, "day": day, "peak": 531892, "url": ""}]}
ytextra.channel_videos = lambda s, force=False: []
d = ytextra.stream_day(S, day)
assert d["peak"] == 531892 and d["peak_at"] == T + 1400 and len(d["series"]) > 300 and d["avg"] == round(380027 / (55 / 60)) and d["streams"][0]["ts"] == T, {k: d[k] for k in d if k != "series"}
ytextra.channel_videos = lambda s, force=False: [{"vid": "v1", "views": 5, "likes": 1, "ts": T - 360, "approx": False}]
assert ytextra.stream_day(S, day)["streams"][0]["ts"] == T - 360      # YouTube's own start, not our first reading
# the video page's line too
cv = vidpage._curve_from_samples(S, T, T + 3060, "v1")
assert len(cv) > 300 and max(p[1] for p in cv) == 531892
# readings reach it from the counter
scene._LIVE["kick:a"] = {"india": True}; scene._fast_seen("kick:a", 800); scene._fast_seen("kick:b", 800)
assert "kick:a" in L._BUF and "kick:b" not in L._BUF
print("LIVE CURVE OK")
# leftover streams after the show are not the last broadcast
ev = {"key": "zz", "name": "ZZ", "game": "BGMI"}
def run(tail, gap):
    with store._lock:
        m = events._db(); m = store.main()
        m.execute("DELETE FROM ev_samples"); m.execute("DELETE FROM ev_streams")
        for vid, kind in (("off", "official"), ("wp", "watch party")):
            m.execute("INSERT INTO ev_streams (event, vid, channel, channel_id, title, kind, first_seen, last_seen, peak, peak_at) VALUES (?,?,?,?,?,?,?,?,?,?)", ("zz", vid, vid, "UC" + vid, vid, kind, T, T, 1, T))
        rows = [("zz", T + i * 30, v, n) for i in range(20) for v, n in (("off", 300000), ("wp", 1340000))]
        rows += [("zz", T + 600 + gap + i * 30, v, n) for i in range(20) for v, n in (("off", 36), ("wp", tail))]
        m.executemany("INSERT INTO ev_samples VALUES (?,?,?,?)", rows)
        m.execute("DELETE FROM ev_ticks")
        for i in range(0, len(rows), 2):
            x = {"event": "zz", "ts": rows[i][1], "official": rows[i][3], "watch": rows[i + 1][3], "total": rows[i][3] + rows[i + 1][3], "community": 0, "live": 2}
            m.execute(f"INSERT INTO ev_ticks ({','.join(x)}) VALUES ({','.join('?' * len(x))})", list(x.values()))
        m.commit()
    return events.stats("zz")["last_broadcast"]
T -= 10 * 86400
events.PRESETS["zz"] = {**ev, "query": "zz"}
if not events.get("zz"):
    events.get = lambda k=None, _g=events.get: dict(ev) if k == "zz" else _g(k)
assert run(8106, 5400)["peak"] == 1640000
assert run(400000, 5400)["peak"] == 400036            # a real second show
assert run(8106, 20 * 3600)["peak"] == 8142           # a small broadcast the next day is its own
print("LAST BROADCAST OK")
