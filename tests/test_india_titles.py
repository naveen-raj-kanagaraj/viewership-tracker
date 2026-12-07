"""One sign of India in one title doesn't make a channel Indian: two signs, or signs on different days (owner, 8 Dec,
after 'PUBG MOBILE Mongolia' was filed as Indian). A YouTube channel's own country always wins. The games' day totals
match a straight SUM. Run: python3 tests/test_india_titles.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/t.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta
from tracker import store, scene, ytextra, profiles, events
scene._db(); ytextra._db(); profiles._db()
c = store.main()

V = lambda title, name="someone", pf="youtube", country=None: scene.india_why(
    {"sid": f"{pf}:{name.lower().replace(' ', '')}" if pf != "youtube" else "yt:UC" + name.replace(" ", ""), "platform": pf,
     "name": name, "title": title, "language": "", "game": "", "tags": ""}, country, frozenset())
# the Mongolian channel's titles: nothing Indian
for t in ("PMDC - PUBG MOBILE DARKHAN CUP 2026 /GRAND-FINAL / DAY2", "PMDC 2026 -  SEMI-FINAL - GROUP B - ULAANBAATAR",
          "[MN] 2026 PMGC Лиг | Улаан хэсэг 2-р өдөр | PUBG MOBILE Global Championship"):
    assert not V(t, "PUBG MOBILE Mongolia")[0], t
# one sign alone: not yet
for t in ("GTA 5 RP | Hindi", "aaj ka stream", "Live from Mumbai", "Minecraft with bhai"):
    ok, why = V(t)
    assert not ok and (why.startswith("one sign") or why == "nothing Indian found"), (t, why)
# two signs: Indian
for t in ("BGMI LIVE IN TAMIL", "GTA 5 RP | Hindi | aaj ka stream", "Hindi stream from Mumbai", "BGMI rank push aaj bhai",
          "🇮🇳 Hindi gaming", "Bhakthi TV Live | Telugu Devotional Channel Live", "NDTV Marathi News LIVE 24 x 7",
          "GTA 5 LIVE | Train vs 100 Luxury Cars कौन बचेगा"):
    ok, why = V(t)
    assert ok and why.startswith("title"), (t, why)
# YouTube's country wins
assert not V("BGMI LIVE IN TAMIL HINDI", country="MN")[0]
assert V("nothing here", country="IN")[0]
# Kick: one sign on two different days (different titles) counts
T = datetime.now(events.REPORT_TZ).date()
c.executemany("INSERT INTO sc_india_title VALUES (?,?,?)", [("kick:repeat", (T - timedelta(days=2)).isoformat(), "GTA RP | Hindi"),
              ("kick:repeat", (T - timedelta(days=1)).isoformat(), "Valorant | Hindi"),
              ("kick:once", T.isoformat(), "GTA RP | Hindi"), ("kick:midnight", (T - timedelta(days=1)).isoformat(), "GTA RP | Hindi"),
              ("kick:midnight", T.isoformat(), "GTA RP | Hindi")])
c.commit()
scene._TREP["at"] = 0
R = lambda sid: scene.india_why({"sid": sid, "platform": "kick", "name": sid[5:], "title": "GTA RP | Hindi", "language": "",
                                 "game": "", "tags": "", "bio": ""}, None, frozenset())
assert R("kick:repeat")[0] and "2 different days" in R("kick:repeat")[1], R("kick:repeat")
assert not R("kick:once")[0]
assert not R("kick:midnight")[0]           # one stream over midnight, same title: not two days of evidence

# the review list: Indian only from one title sign -> listed as dropped
c.executemany("INSERT INTO sc_channels (sid, platform, name, title, india, country) VALUES (?,?,?,?,?,?)",
              [("yt:UCone", "youtube", "One", "Live from Mumbai", 1, None),
               ("yt:UCtwo", "youtube", "Two", "BGMI LIVE IN TAMIL", 1, None),
               ("yt:UCin", "youtube", "Ctry", "anything", 1, "IN")])
c.commit()
r = scene.title_only_india()
assert [e["sid"] for e in r["dropped_one_sign"]] == ["yt:UCone"] and [e["sid"] for e in r["kept_two_signs"]] == ["yt:UCtwo"], r

# the hold: channels the rule would drop stay Indian until the owner reviews them (one snapshot)
c.execute("INSERT INTO sc_channels (sid, platform, name, title, india, country, last_live) VALUES "
          "('yt:UCflipped', 'youtube', 'Flipped', 'FREE FIRE INDIA TOURNAMENT', 0, NULL, ?)", (int(time.time()),))
c.execute("INSERT INTO sc_channels (sid, platform, name, title, india, country, last_live) VALUES "
          "('yt:UCnever', 'youtube', 'Never', 'ranked grind', 0, NULL, ?)", (int(time.time()),))
c.commit()
assert scene.title_hold_snapshot(time.time() - 3600) == 2 and scene.title_hold_snapshot(0) == -1
assert scene.title_hold() == {"yt:UCone", "yt:UCflipped"}
ok, why = scene.india_why({"sid": "yt:UCflipped", "platform": "youtube", "name": "Flipped", "title": "FREE FIRE INDIA TOURNAMENT"})
assert ok and why.startswith("held"), why
assert not scene.india_why({"sid": "yt:UCnever", "platform": "youtube", "name": "Never", "title": "India"})[0]
assert not scene.india_why({"sid": "yt:UCflipped", "platform": "youtube", "name": "Flipped", "title": "x"}, "MN")[0]   # country wins
scene._TREV["at"] = 0
r = scene.title_only_india()
assert [e["sid"] for e in r["dropped_one_sign"]] == ["yt:UCone"] and r["dropped_one_sign"][0]["why"].startswith("held"), r

# sorting the held channels: another language -> likely not; an Indian script in a past title -> likely Indian
c.executemany("INSERT INTO sc_channels (sid, platform, name, title, india, country) VALUES (?,?,?,?,?,?)",
              [("yt:UCvn", "youtube", "TUI TÊN TAIKONN", "🔴 [LIVE] Truc tiep tai Tho Nhi Ky hom nay", 1, None),
               ("yt:UCsl", "youtube", "Top Secret Sports", "India Squad For Sri Lanka Series LIVE 3 ODI और भारत की टीम", 1, None),
               ("yt:UCpast", "youtube", "Past", "Free Fire live", 1, None)])
c.execute("INSERT INTO yt_videos (vid, sid, ts, title) VALUES ('p1', 'yt:UCpast', 1, 'फ्री फायर लाइव आज')")
c.commit()
store.kv_set("india_title_hold", ["yt:UCone", "yt:UCflipped", "yt:UCvn", "yt:UCsl", "yt:UCpast"]); scene._HOLD["at"] = 0
r = scene.title_hold_sort()
assert [e["sid"] for e in r["likely_not"]] == ["yt:UCvn"], r["likely_not"]
assert {e["sid"] for e in r["likely_indian_top"]} == {"yt:UCsl", "yt:UCpast"}, r["likely_indian_top"]
assert {e["sid"] for e in r["unsure_top"]} == {"yt:UCone", "yt:UCflipped"}, r["unsure_top"]

# games' day totals: same as one SUM over the range, India and worldwide
day = lambda n: (T - timedelta(days=n)).strftime("%Y-%m-%d")
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [(day(n), s, g, 100, 0, 60, h) for n in range(5)
              for s, g, h in (("yt:UCin", "BGMI", 1000 + n), ("yt:UCtwo", "GTA 6", 50), ("kick:x", "BGMI", 7))])
c.commit()
with store.reading():
    for region in ("in", "global"):
        got = scene._game_hw(scene._db(), region, day(4), day(0))
        j = " JOIN sc_channels c ON c.sid=d.sid AND COALESCE(c.india,0)=1" if region == "in" else ""
        want = dict(store.conn().execute(f"SELECT d.game, SUM(d.hw) FROM sc_daily d{j} WHERE d.day>=? GROUP BY d.game", (day(4),)))
        assert got == want, (region, got, want)
print("INDIA TITLES OK")
