"""Video pages and daily charts (owner, 12 Dec): a video's views over time from every check, the stream's viewer
line saved when it ends, its place that day, the channel's usual post; the charts per day / region / platform, a
frozen counter spread, a finished day frozen for good. Run: python3 tests/test_vidpage.py"""
import json, os, sys, tempfile, time
os.environ.update(TRACKER_DB=tempfile.mkdtemp() + "/a.db")
os.environ.pop("YOUTUBE_API_KEY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta
from tracker import store, scene, ytextra, vidpage, events

c = ytextra._db()
now = int(time.time())
today = datetime.now(events.REPORT_TZ).date()
day = (today - timedelta(days=1)).strftime("%Y-%m-%d")
d0 = int(vidpage._day_start(day))
T = d0 + 17 * 3600                                  # 5 PM IST yesterday
with store._lock:
    for sid, name, india in (("yt:UCsnax00000000000000000", "Snax Gaming", 1), ("yt:UCother0000000000000000", "Other", 0),
                             ("yt:UCtg000000000000000000000"[:27], "Techno Gamerz", 1)):
        c.execute("INSERT OR REPLACE INTO sc_channels (sid, platform, name, logo, url, india) VALUES (?,?,?,?,?,?)",
                  (sid, "youtube", name, "", "", india))
    S = "yt:UCsnax00000000000000000"
    rows = [("JAEEk5wVynk", S, T, "PMGC 2026 | GRAND FINALS DAY 1 - WATCHPARTY WITH SNAX", 5300000, 217900, 0, 20517, 1, 0, now, 0, "", "PUBG Mobile", 20)]
    rows += [(f"old{i:08d}", S, T - (i + 2) * 86400, f"old {i}", 200000 + i * 10000, 1000, 10, 900, 1, 0, now, 0, "", "", 20) for i in range(6)]
    rows += [("othervid001", "yt:UCother0000000000000000", T + 3600, "other video", 9000000, 5, 1, 600, 0, 0, now, 0, "", "", 20),
             ("short000001", S, T + 7200, "a short", 40000, 100, 1, 30, 0, 0, now, 1, "", "", 20)]
    c.executemany("INSERT INTO yt_videos (vid, sid, ts, title, views, likes, comments, secs, live, approx, updated, short, url, game, cat) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    c.executemany("INSERT INTO yt_vhist VALUES (?,?,?,?,?)", [("JAEEk5wVynk", T + h * 3600, int(5300000 * min(1, (h / 24) ** .5)), 1000 * h, 0) for h in (3, 6, 9, 12, 18, 24)])
    c.execute("INSERT INTO sc_vstreams VALUES (?,?,?,?,?,?,?,?)", ("JAEEk5wVynk", S, T, T + 20517, 417921, T + 6000, 1057138, 300))
    c.executemany("INSERT INTO sc_samples VALUES (?,?,?,?)", [(T + k * 60, S, 50000 + (k * 1300) % 300000, "PUBG Mobile") for k in range(0, 340)])
    tg = "yt:UCtg000000000000000000000"[:27]
    for k, v in enumerate([10, 17139569484, 17139569484, 17139569484, 17139569484, 17139569484, 17202027185]):
        c.execute("INSERT INTO sc_chstats VALUES (?,?,?,?,?,?)", ((today - timedelta(days=6 - k)).strftime("%Y-%m-%d"), tg, 54200000, v, 1, now))
    for k, v in enumerate([988584441, 992002794, 995826840]):
        c.execute("INSERT INTO sc_chstats VALUES (?,?,?,?,?,?)", ((today - timedelta(days=2 - k)).strftime("%Y-%m-%d"), S, 2740000 + k * 5000, v, 1, now))
    c.commit()

# stream line saved once the stream has ended
assert vidpage.curve_once() == 1 and vidpage.curve_once() == 0
v = vidpage.video("JAEEk5wVynk")
assert v["stream"]["peak"] == 417921 and len(v["curve"]) > 100 and v["curve"][1][0] - v["curve"][0][0] == vidpage.CURVE_STEP
assert v["at"]["h24"] == 5300000, v["at"]
assert v["day_rank"]["world"] == [2, 2] and v["day_rank"]["india"] == [1, 1], v["day_rank"]   # other video 9M, Short apart
assert v["usual"]["n"] == 6 and v["usual"]["x"] > 10
assert vidpage.video("nope") == {} and vidpage.video("../../etc") == {}
# charts
ch = vidpage.charts(day, "in", "all")
assert [x["vid"] for x in ch["videos"]] == ["JAEEk5wVynk"] and [x["vid"] for x in ch["shorts"]] == ["short000001"]
assert [x["vid"] for x in vidpage.charts(day, "global", "all")["videos"]] == ["othervid001", "JAEEk5wVynk"]
assert vidpage.charts(day, "in", "kick")["videos"] == []
g = vidpage.charts(today.strftime("%Y-%m-%d"), "in", "all")["growth"]
tgr = next(x for x in g if x["name"] == "Techno Gamerz")
assert 12_400_000 < tgr["views_day"] < 12_600_000 and tgr["spread_days"] == 5, tgr
# pages build
html, ok = vidpage.video_html("JAEEk5wVynk", "in")
assert ok and "JAEEk5wVynk" in html and "</script></body></html>" in html
assert "Daily charts" in vidpage.charts_html(day, "in", "all")
# a finished day is frozen
old = (today - timedelta(days=2)).strftime("%Y-%m-%d")
vidpage.freeze_once.__globals__["time"].sleep = lambda s: None
vidpage.freeze_once()
# a frozen day keeps its posts but its live lists follow the rankings as they stand now (14 Dec: JioBLAST put back)
from tracker import store as _st
_st.kv_set(f"charts1:{old}:in:all", {"day": old, "videos": [{"vid": "x"}], "peaks": [{"sid": "gone"}], "hours": []})
_lv = vidpage._live_lists
vidpage._live_lists = lambda *a, **k: ([{"sid": "yt:jio", "peak_range": 43063}], [{"sid": "yt:jio"}])
fz = vidpage.charts(old, "in", "all")
assert fz["frozen"] and fz["videos"] == [{"vid": "x"}] and fz["peaks"][0]["sid"] == "yt:jio", fz
vidpage._live_lists = lambda *a, **k: ([], [])          # rankings not loaded yet: the frozen lists stay
assert vidpage.charts(old, "in", "all")["peaks"] == [{"sid": "gone"}]
vidpage._live_lists = _lv
open("/tmp/vid_test.html", "w").write(html)
open("/tmp/charts_test.html", "w").write(vidpage.charts_html(today.strftime("%Y-%m-%d"), "in", "all"))
open("/tmp/charts_test_day.html", "w").write(vidpage.charts_html(day, "global", "all"))
# the event page takes the scan's reading of the same stream when higher (Snax: 375,464 there, 417,921 here)
from tracker import eventpage
o = {"last_broadcast": {"streams": [{"vid": "JAEEk5wVynk", "viewers": 375464}, {"vid": "othervid001", "viewers": 400000}]},
     "streams_all": [{"vid": "JAEEk5wVynk", "viewers": 375464}], "wp_all": [{"vid": "JAEEk5wVynk", "peak": 200000}],
     "summary": {"top_peak": [{"url": "https://youtu.be/JAEEk5wVynk", "peak": 375464}], "top_hours": [{"vid": "JAEEk5wVynk", "peak": 375464}]},
     "wp": [{"vid": "JAEEk5wVynk", "viewers": 375464, "peak": 375464}]}
eventpage._stream_fix(o)
assert [x["viewers"] for x in o["last_broadcast"]["streams"]] == [417921, 400000] and o["streams_all"][0]["viewers"] == 417921
assert o["wp_all"][0]["peak"] == 200000                    # over 1.5x apart: not trusted
assert o["summary"]["top_peak"][0]["peak"] == 417921 and o["summary"]["top_hours"][0]["peak"] == 417921
assert o["wp"][0]["viewers"] == 417921 and o["wp"][0]["peak"] == 417921
print("VIDPAGE OK")
