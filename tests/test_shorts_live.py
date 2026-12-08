"""Shorts-feed lives (owner, 6 Dec): marked, left out of the views lists, kept in peak / hours.
Run: python3 tests/test_shorts_live.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/s.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import timedelta
from tracker import store, scene, ranks, ytextra, profiles, events
from datetime import datetime
scene._db(); ytextra._db(); profiles._db()
c = store.main()
T = datetime.now(events.REPORT_TZ).date()
day = lambda n: (T - timedelta(days=n)).strftime("%Y-%m-%d")
now = int(time.time())
ch = [("yt:UCloop", "youtube", "NAITIK 09", now), ("yt:UCreal", "youtube", "Real Streamer", now),
      ("yt:UCnovid", "youtube", "Vertical Guy", now)]
c.executemany("INSERT INTO sc_channels (sid, platform, name, last_live, india, country, title) VALUES (?,?,?,?,1,'IN',?)",
              [x + ("GTA 5 LIVE #shortslive" if x[0] == "yt:UCnovid" else "GTA 5 LIVE",) for x in ch])
for sid, *_ in ch:
    c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (day(1), sid, "GTA V", 5000, 0, 60, 5000))
    c.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (day(1), sid, 400000, 90000000, None, 0))
vids = [("a1", "yt:UCloop", "GTA 5 LIVE 🔥 #shortsfeed #shorts #grandtheftauto5", 0), ("a2", "yt:UCloop", "GTA 5 LIVE 🔥 #shortsfeed #shorts", 0),
        ("a3", "yt:UCloop", "GTA 5 LIVE", 1), ("b1", "yt:UCreal", "GTA RP day 40 | Soul City", 0),
        ("b2", "yt:UCreal", "GTA RP day 41 #shorts", 0), ("b3", "yt:UCreal", "GTA RP day 42", 0)]
c.executemany("INSERT INTO yt_videos (vid, sid, ts, title, live, short) VALUES (?,?,?,?,1,?)",
              [(v, s, now - 3600 * i, t, sh) for i, (v, s, t, sh) in enumerate(vids)])
# untagged titles, but millions of views on small peaks (owner, 6 Dec: PAJI IS LIVE)
c.executemany("INSERT INTO sc_channels (sid, platform, name, last_live, india, country, title, ytcat) VALUES (?,'youtube',?,?,1,'IN','GTA 5 LIVE',?)",
              [("yt:UCpaji", "PAJI IS LIVE", now, "Gaming"), ("yt:UCnews", "Some News", now, "News & Politics")])
c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (day(1), "yt:UCpaji", "GTA V", 20000, 0, 60, 20000))
c.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (day(1), "yt:UCpaji", 857000, 90000000, None, 0))
for sid_ in ("yt:UCpaji", "yt:UCnews"):                  # news channels' replays reach these ratios too: not flagged
    c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (day(1), sid_, "News", 20000, 0, 60, 20000)) if sid_ == "yt:UCnews" else None
    c.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (day(1), sid_, 857000, 90000000, None, 0))
    for i, (views, peak) in enumerate([(3500000, 21000), (2600000, 18000), (90000, 20000)]):   # 1-hour lives
        v_ = sid_[-4:] + str(i)
        c.execute("INSERT INTO yt_videos (vid, sid, ts, title, live, short, views) VALUES (?,?,?,?,1,0,?)", (v_, sid_, now - 7200 * i, "GTA 5 LIVE #gta5 #gtav", views))
        c.execute("INSERT INTO sc_vstreams (vid, sid, first_ts, last_ts, peak) VALUES (?,?,?,?,?)", (v_, sid_, now - 7200 * i, now - 7200 * i + 3600, peak))
# lives the scan didn't follow one by one: the day's views against the day's peak and minutes (PAJI on the site)
c.execute("INSERT INTO sc_channels (sid, platform, name, last_live, india, country, title, ytcat) VALUES ('yt:UCpaji2','youtube','PAJI 2',?,1,'IN','GTA 5 LIVE','Gaming')", (now,))
c.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (day(1), "yt:UCpaji2", 857000, 90000000, None, 0))
for n_ in (1, 2, 3):
    c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (day(n_), "yt:UCpaji2", "GTA V", 20000, 0, 50, 8000))
    noon = int(datetime.strptime(day(n_), "%Y-%m-%d").replace(tzinfo=events.REPORT_TZ).timestamp()) + 12 * 3600
    c.execute("INSERT INTO yt_videos (vid, sid, ts, title, live, short, views) VALUES (?,?,?,?,1,0,?)", (f"q{n_}", "yt:UCpaji2", noon, "GTA 5 LIVE", 2500000))
c.execute("UPDATE yt_videos SET views=? WHERE vid='b1'", (400000,))     # a real stream: 400K views
c.execute("INSERT INTO sc_vstreams (vid, sid, first_ts, last_ts, peak) VALUES ('b1','yt:UCreal',?,?,5000)", (now - 8 * 3600, now))   # 8 hours: 10/h
c.commit()
ranks.compute()
R = ranks._R["rows"]
assert R["yt:UCloop"]["shorts_live"] and R["yt:UCnovid"]["shorts_live"] and not R["yt:UCreal"]["shorts_live"]
assert R["yt:UCpaji"]["shorts_live"] and R["yt:UCpaji"]["category"] == "Gaming", R["yt:UCpaji"]   # 2 of 3 lives 100x+
assert "yt:UCnews" in R and not R["yt:UCnews"]["shorts_live"], R.get("yt:UCnews")
assert R["yt:UCpaji2"]["shorts_live"], R["yt:UCpaji2"]
P = scene._lives("yt:UCpaji")
assert P[0]["peak"] == 21000 and P[0]["mins"] == 60 and P[0]["shorts"] and not P[2]["shorts"], P
assert not ranks.feed_live("GTA RP", 0, 400000, 5000, 480) and ranks.feed_live("GTA 5 LIVE", 0, 2000000, 20000, 45)
v = [r["sid"] for r in ranks.top("youtube", "views_all", "IN")["rows"]]
assert "yt:UCloop" not in v and "yt:UCnovid" not in v and "yt:UCreal" in v, v
p = [r["sid"] for r in ranks.top("youtube", "peak_7d", "IN")["rows"]]      # out of peak / hours by default (owner, 6 Dec)
assert "yt:UCreal" in p and "yt:UCloop" not in p and "yt:UCnovid" not in p, p
p = [r["sid"] for r in ranks.top("youtube", "peak_7d", "IN", shorts=True)["rows"]]   # 'Include Shorts lives'
assert {"yt:UCloop", "yt:UCreal", "yt:UCnovid"} <= set(p), p
v = [r["sid"] for r in ranks.top("youtube", "views_all", "IN", shorts=True)["rows"]]  # never in the views lists
assert "yt:UCloop" not in v, v
r_ = [r["sid"] for r in ranks.top_range("youtube", "peak", "IN", "", day(3), day(0))["rows"]]
assert "yt:UCreal" in r_ and "yt:UCloop" not in r_, r_
assert "yt:UCloop" in [r["sid"] for r in ranks.top_range("youtube", "peak", "IN", "", day(3), day(0), shorts=True)["rows"]]
from tracker import web, auth
auth.ENABLED = False
with web.app.test_client() as cl:
    a = [x["sid"] for x in cl.get("/api/topch?platform=youtube&metric=peak_7d&country=IN").json["rows"]]
    b = [x["sid"] for x in cl.get("/api/topch?platform=youtube&metric=peak_7d&country=IN&shorts=1").json["rows"]]
    assert "yt:UCloop" not in a and "yt:UCloop" in b, (a, b)
    e = cl.get("/api/topch?platform=youtube&metric=peak_7d&country=IN&q=naitik").json
    assert not e["rows"] and "Shorts feed" in e["elsewhere"][0]["why"], e
from tracker import rankpage
assert 'id="cshorts"' in rankpage.build_html("in")
assert ranks.SHORTS_RX.search("Live 🔥 Playing Indian Bike Driving 3D #VerticalLive") and not ranks.SHORTS_RX.search("Short break, back soon")
L = scene._lives("yt:UCloop")
assert len(L) == 3 and L[0]["shorts"] and L[2]["shorts"] and L[0]["title"].startswith("GTA 5 LIVE"), L
# a name search builds only the matching rows, at their real places (8 Dec: rankings search took 8 to 20 s)
for k in (dict(), dict(shorts=True)):
    full = ranks.top("all", "peak_7d", limit=10 ** 6, **k)["rows"]
    some = ranks.top("all", "peak_7d", limit=200, want=lambda r: "a" in r["name"].lower(), **k)["rows"]
    assert [(r["sid"], r["rank"]) for r in some] == [(r["sid"], r["rank"]) for r in full if "a" in r["name"].lower()], (some, full)
    assert ranks.top("all", "peak_7d", limit=2, **k)["rows"] == full[:2]
print("SHORTS LIVE OK")
