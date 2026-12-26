"""Esports tournaments from Liquipedia: matching stream titles in any language, one combined number per tournament,
tournament pages and the esports page list; search from memory; read-only connections.
Run: python3 tests/test_tours.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/t.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import liquipedia, scene, store

RAW = {"freefire": """*Upcoming
** Battle_of_Morocco/2026 | BOM 2026 | startdate=%(u0)s | enddate=%(u1)s
*Ongoing
** Free_Fire_World_Series/2026 | FFWS Global Finals 2026 | startdate=%(a)s | enddate=%(b)s
*Completed
** Free_Fire_World_Series/Brazil/2026/Split_2 | FFWS BR 2026 S2 | startdate=Sep 01 | enddate=Oct 01
""", "rainbowsix": """*Ongoing
** BLAST/Major/2026/Osaka | BLAST R6 Major Osaka 2026 | startdate=%(a)s | enddate=%(b)s
"""}
from datetime import datetime, timedelta, timezone
d = datetime.now(timezone.utc)
a, b = (d - timedelta(days=3)).strftime("%b %d"), (d + timedelta(days=5)).strftime("%b %d")
T = []
for w, raw in RAW.items():
    T += liquipedia.parse(w, raw % {"a": a, "b": b, "u0": (d + timedelta(days=12)).strftime("%b %d"),   # upcoming: dates
                                    "u1": (d + timedelta(days=20)).strftime("%b %d")} if "%(" in raw else raw)   # move with today
store.kv_set("lp_tours", {"ts": time.time(), "tours": T})
liquipedia.HAND_FILE = ""; liquipedia._CACHE["ts"] = 0          # only this test's own tournaments
assert {t["name"] for t in liquipedia.active()} == {"FFWS Global Finals 2026", "BLAST R6 Major Osaka 2026"}

tm = scene.tournament
assert tm("FFWS GLOBAL FINALS 2026 | নকআউট ফেজ ১ |উইক ২ ডে ২", "Free Fire") == "FFWS Global Finals 2026"
assert tm("Free Fire World Series 2026 - Global Finals Dia 3", "Other") == "FFWS Global Finals 2026"
assert tm("BLAST R6 Osaka Major | Team Falcons vs. FaZe Clan | Playoffs - Day 2", "Rainbow Six Siege") == "BLAST R6 Major Osaka 2026"
assert tm("FAZE CLAN vs FALCONS - SEMI FINAL MAJOR OSAKA", "Rainbow Six Siege") == "BLAST R6 Major Osaka 2026"
assert tm("【Shadowverse: Worlds Beyond】Shadowverse Premier Series WGP Qualifier 2026", "Other") is None
assert tm("Shakey's Super League Unity Cup 2026 | PLAYOFFS | FEU vs. ATENEO", "Other") is None     # volleyball
assert tm("radio rwanda championship final vs", "Other") is None
assert tm("ranked push", "Valorant") is None

# three national Free Fire channels show the same tournament: one combined number
now = time.time()
mk = lambda sid, v, title, lang, india: {"sid": sid, "platform": "youtube", "name": sid[3:], "url": "", "logo": "", "game": "Free Fire",
                                         "title": title, "viewers": v, "streams": {sid + "v": v}, "india": india, "language": lang}
rows = [mk("yt:ffid", 40000, "FFWS GLOBAL FINALS 2026 | Indonesia", "id", False), mk("yt:ffbr", 30000, "FFWS Global Finals 2026 ao vivo", "pt", False),
        mk("yt:ffin", 12000, "FFWS GLOBAL FINALS 2026 Hindi", "hi", True), mk("yt:other", 5000, "rank push", "hi", True)]
for x in rows:
    x["tour"] = tm(x["title"], x["game"])
scene._store(rows, now, None)
for x in rows:
    x["viewers"] += 1000
scene._store(rows, now + 120, now)
d = scene.tour_data("FFWS Global Finals 2026", "global")
assert d["peak"] == 85000, d["peak"]                                # 41K + 31K + 13K at once
assert [c["sid"] for c in d["channels"]] == ["yt:ffid", "yt:ffbr", "yt:ffin"] and d["channels"][0]["peak"] == 41000
assert {l["lang"] for l in d["languages"]} == {"id", "pt", "hi"}
di = scene.tour_data("FFWS Global Finals 2026", "in")
assert di["peak"] == 13000 and [c["sid"] for c in di["channels"]] == ["yt:ffin"]
o = scene.tours_overview("global")
assert o["tournaments"][0]["name"] == "FFWS Global Finals 2026" and o["tournaments"][0]["peak"] == 85000
assert any(t["name"] == "BLAST R6 Major Osaka 2026" for t in o["ongoing_no_streams"])
assert scene.tour_name("ffws-global-finals-2026") == "FFWS Global Finals 2026"

from tracker.web import app
c = app.test_client()
r = c.get("/global/t/ffws-global-finals-2026"); assert r.status_code == 200 and b"FFWS Global Finals 2026" in r.data
assert c.get("/india/t/ffws-global-finals-2026").status_code == 200
assert c.get("/t/ffws-global-finals-2026").status_code == 301
assert c.get("/global/t/no-such-thing").status_code == 404
j = c.get("/api/tour?region=global&t=ffws-global-finals-2026").get_json(); assert j["peak"] == 85000
j = c.get("/api/tours?region=global").get_json(); assert j["tournaments"][0]["slug"] == "ffws-global-finals-2026"

# search: from memory, names before titles, biggest first, India filter (23 Dec: size from the rankings rows)
from tracker import ranks
ranks._R["rows"] = {"yt:ffid": {"peak_all": 41000}, "yt:ffbr": {"peak_all": 31000}, "yt:ffin": {"peak_all": 13000}, "yt:other": {"peak_all": 5000}}
scene._search_build()
r = scene.search("ff", "global")
assert r["channels"] and r["channels"][0]["sid"] in ("yt:ffid", "yt:ffbr", "yt:ffin")
assert all(x["sid"] in ("yt:ffin", "yt:other") for x in scene.search("ff", "in")["channels"])
assert any(g["game"] == "Free Fire" for g in scene.search("free", "global")["categories"])

# read-only connections: a read block reads, a write inside it fails, a write under the lock still works
with store.reading():
    assert scene._db().execute("SELECT COUNT(*) FROM sc_channels").fetchone()[0] >= 4
    try:
        scene._db().execute("DELETE FROM sc_channels"); raise SystemExit("write allowed")
    except Exception as e:
        assert "readonly" in str(e)
    with store._lock:
        store.kv_set("x", 1)
# category bars from each day's stored peak give the same answer as from the raw totals
a_ = scene.categories("global", 60, "1m")
scene.backfill_reg_day()
b_ = scene.categories("global", 60, "1m")
assert [(r["game"], r["d30"], r["peak30"]) for r in a_["rows"]] == [(r["game"], r["d30"], r["peak30"]) for r in b_["rows"]]
assert scene._REGDAY_OK.get(store.DB_PATH)

# PIC Day 1 from the channel's own readings
from datetime import datetime as _dt
from tracker import events
t = int(_dt(2026, 11, 12, 19, 37, tzinfo=events.REPORT_TZ).timestamp())
with store._lock:
    c_ = scene._db()
    c_.executemany("INSERT INTO sc_samples VALUES (?,?,?,?)", [(t - 120, "yt:UCugG6-k5QGbq_iDEPAnG4NQ", 16000, "PUBG: Battlegrounds"),
                                                               (t, "yt:UCugG6-k5QGbq_iDEPAnG4NQ", 17448, "PUBG: Battlegrounds")])
    c_.commit()
events.get = lambda k=None: {"key": "pic"}
events.backfill_pic_day1()
assert events._db().execute("SELECT MAX(total) FROM ev_ticks WHERE event='pic'").fetchone()[0] == 17448
# a league name is the edition on now: no second card for the same event, and old readings move onto it
assert scene._canon("FFWS", "FFWS live", "Free Fire") == "FFWS Global Finals 2026"
with store._lock:
    c_ = scene._db()
    c_.execute("INSERT INTO sc_reg VALUES (?,?,?,?,?)", (int(now + 120), "tour:global", "FFWS", 9000, 2))
    c_.execute("INSERT INTO sc_tour VALUES ('FFWS','global',9000,?,?,?,10)", (int(now + 120), int(now + 120), int(now + 120)))
    c_.execute("INSERT INTO sc_tour_ch (tour, sid, day, peak, peak_at, mins, hw, india) VALUES ('FFWS','yt:ffx',?,9000,?,2,10,0)",
               (_dt.fromtimestamp(now + 120, events.REPORT_TZ).strftime("%Y-%m-%d"), int(now + 120)))
    c_.commit()
assert scene.merge_aliases() == 1
d2 = scene.tour_data("FFWS Global Finals 2026", "global")
assert d2["peak"] == 85000 + 9000 and any(c["sid"] == "yt:ffx" for c in d2["channels"]), d2["peak"]
assert not any(t["name"] == "FFWS" for t in scene.tours_overview("global")["tournaments"])
# readings from before an edition began are not its numbers: they go back to the league (26 Nov, PMGC 2026)
early = scene._start_ts("FFWS Global Finals 2026") - 5 * 86400
with store._lock:
    c_ = scene._db()
    c_.execute("INSERT INTO sc_reg VALUES (?,?,?,?,?)", (early, "tour:global", "FFWS Global Finals 2026", 500000, 9))
    c_.commit()
scene.merge_aliases()
assert scene.tour_data("FFWS Global Finals 2026", "global")["peak"] == 94000
with store.reading():
    assert scene._db().execute("SELECT peak FROM sc_tour WHERE tour='FFWS' AND region='global'").fetchone()[0] == 500000
o = scene.tours_overview("global")["tournaments"]
assert not any(t["name"] == "FFWS" for t in o) and next(t for t in o if t["name"] == "FFWS Global Finals 2026")["peak"] == 94000
# one row per event: the CEGC tracker and Liquipedia's 'CEGC 2026' (streamed more than 3 days ago) were two rows (26 Nov)
d0 = (datetime.now(timezone.utc) - timedelta(days=20)).strftime("%b %d")
d1 = (datetime.now(timezone.utc) + timedelta(days=15)).strftime("%b %d")
T2 = T + liquipedia.parse("pubgmobile", f"*Ongoing\n** CEGC/2026 | CEGC 2026 | startdate={d0} | enddate={d1}\n")
store.kv_set("lp_tours", {"ts": time.time(), "tours": T2})
liquipedia._CACHE["ts"] = 0
events.create("cegc")
with store._lock:
    c_ = scene._db()
    c_.execute("INSERT OR REPLACE INTO sc_tour VALUES ('CEGC 2026','in',48700,?,?,?,1000)", (now - 9 * 86400, now - 19 * 86400, now - 8 * 86400))
    c_.commit()
scene._TRK["ts"] = 0
o = scene.tours_overview("in")
names = [t["name"] for t in o["tournaments"]] + [t["name"] for t in o["ongoing_no_streams"]] + [t["name"] for t in o["upcoming"]]
assert sum(1 for n in names if scene.tour_tag(n) == "cegc") == 1, names
row = next(t for t in o["tournaments"] if scene.tour_tag(t["name"]) == "cegc")
assert row["tracked"] and row["url"] == "/e/cegc/" and row["peak"] >= 48700 and row["name"] == "CEGC 2026", row
# a worldwide tracker's totals are not India's: India's table keeps India's own peak (28 Nov audit: FFWS and PMGC showed
# their worldwide numbers on India's table); worldwide pages list the tracker too
with store._lock:
    c_ = events._db()
    c_.execute("INSERT INTO ev_ticks VALUES ('cegc', ?, 900000, 9, 500000, 400000, 0)", (int(now - 86400),))
    c_.commit()
scene._TRK["ts"] = 0
assert next(t for t in scene.tours_overview("in")["tournaments"] if scene.tour_tag(t["name"]) == "cegc")["peak"] == 900000
events.PRESETS["cegc"]["scene_world"] = True
scene._TRK["ts"] = 0
assert next(t for t in scene.tours_overview("in")["tournaments"] if scene.tour_tag(t["name"]) == "cegc")["peak"] == 48700
assert any(t.get("tracked") and scene.tour_tag(t["name"]) == "cegc" for t in scene.tours_overview("global")["tournaments"])
events.PRESETS["cegc"].pop("scene_world")
print("TOURS OK")

# a finished tracker keeps its own numbers on the tournament page and the esports list (owner, 1 Dec: PIC fell back
# to the scan's peak and hours once it ended)
events.PRESETS["cegc"]["ended"] = True
with store._lock:
    c_ = events._db()
    c_.execute("INSERT OR REPLACE INTO ev_ticks VALUES ('cegc',?,128000,1,100000,28000,0)", (int(now - 86400) + 7,))
    c_.commit()
from tracker import eventpage
eventpage._cache["cegc"] = (time.time(), {"summary": {"hours": 524900, "channels": [{"sid": "kick:skyesports", "channel": "SkyEsports",
    "platform": "kick", "peak": 100000, "hours": 400000, "logo": "", "url": "", "title": "CEGC"}]}})
scene._TRK["ts"] = 0
o = scene.tours_overview("in")
row = next(t for t in o["tournaments"] if scene.tour_tag(t["name"]) == "cegc")
mx = events._db().execute("SELECT MAX(total) FROM ev_ticks WHERE event='cegc'").fetchone()[0]
assert row["done"] and row["url"] == "/e/cegc/" and row["peak"] == mx and row["hw"] == 524900, row
td = scene.tour_data("CEGC 2026", "in")
assert td["peak"] == mx and td["hw"] == 524900 and td["channels"][0]["name"] == "SkyEsports" and td["tracker"]["url"] == "/e/cegc/", \
    {k: td[k] for k in ("peak", "hw", "tracker")}
events.PRESETS["cegc"]["ended"] = False
print("ENDED TRACKER NUMBERS OK")
