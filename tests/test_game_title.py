"""A stream's game from what its title says it is playing now (owner, 4 Dec: LoLzZz, a BGMI streamer, was filed as
GTA V for 'RANK PUSH TO TOP 10 BEGINS | GTA LATER'; others under the wrong game). Run: python3 tests/test_game_title.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/g.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import scene, ytextra, store
scene._db(); ytextra._db()
K = scene.classify
assert K("", "NEW MODE IS HERE! | RANK PUSH TO TOP 10 BEGINS | GTA LATER @LoLzZzGaming") == "Other"   # GTA is later
assert K("", "BGMI scrims | Free Fire tomorrow") == "BGMI"
assert K("", "Valorant ranked then GTA 6 at 9 pm") == "Valorant"
assert K("", "GTA VI FINALE | Valorantttt") == "GTA 6"                           # two games: the first named
assert K("Valorant", "Rank push to conqueror in bgmi @beastop #pubgm") == "BGMI"   # the title beats a game category
assert K("Grand Theft Auto VI", "🔴 GTA 5 SHOWTOWN RP | RAJU RASTOGI IS BACK") == "GTA V"
assert K("Grand Theft Auto VI", "Vice City heists live") == "GTA 6"
assert K("Grand Theft Auto VI", "gta chill stream") == "GTA 6"                   # a bare 'gta' doesn't change the version
assert K("Battlegrounds Mobile India", "pubg lover playing") == "BGMI"           # nor a bare 'pubg'
assert K("Just Chatting", "BIGGBOSS WATCH PARTY !! 42 AND GTA6") == "Just Chatting"   # not a game category: kept
assert K("", "SHERU BHAI IN BGMI") == "BGMI" and K("", "Ranked PUBG PC WITH SQUAD") == "PUBG: Battlegrounds"
assert K("", "pubg mobile tdm") == "PUBG Mobile" and K("", "GTA V RP #gta6") == "GTA V" and K("", "GTA 6 news live updates") == "News"
print("TITLES OK")
c = store.main()
for i, t in enumerate(["BGMI RANK PUSH", "CONQUEROR LOBBY BGMI", "BGMI WITH SQUAD", "GTA LATER | bgmi", "New mode", "bgmi tdm"]):
    c.execute("INSERT INTO yt_videos (vid, sid, ts, title, live) VALUES (?,?,?,?,1)", (f"v{i}", "yt:UClolzz", int(time.time()) - i, t))
for i, t in enumerate(["GTA 6 day 1", "Valorant ranked", "BGMI"]):
    c.execute("INSERT INTO yt_videos (vid, sid, ts, title, live) VALUES (?,?,?,?,1)", (f"m{i}", "yt:UCmixed", int(time.time()) - i, t))
c.commit()
assert scene.niche_game("yt:UClolzz") == "BGMI" and scene.niche_game("yt:UCmixed") is None
print("CHANNEL GAME OK")

# past days: a day whose streams have no YouTube card is refiled from the titles (LoLzZz's GTA V day -> BGMI)
from datetime import datetime
from tracker import events
d = datetime.now(events.REPORT_TZ).strftime("%Y-%m-%d")
now = time.time()
c.execute("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES ('yt:UClolzz','youtube','LoLzZz Gaming',1,'IN')")
c.execute("INSERT INTO sc_vstreams (vid, sid, first_ts, last_ts, peak, peak_at, hw, n) VALUES ('live1','yt:UClolzz',?,?,20000,?,40000,10)", (now - 7200, now - 60, now - 3600))
c.execute("INSERT INTO yt_videos (vid, sid, ts, title, live) VALUES ('live1','yt:UClolzz',?, 'NEW MODE IS HERE! | RANK PUSH TO TOP 10 BEGINS | GTA LATER',1)", (int(now - 7200),))
c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (d, "yt:UClolzz", "GTA V", 20000, int(now - 3600), 120, 40000))
c.commit()
scene._card_get = lambda vids: None                      # no cards (no network here)
scene._ytcat_load = lambda: None
scene.refile_games(3, 100)
rows = c.execute("SELECT game, hw FROM sc_daily WHERE sid='yt:UClolzz'").fetchall()
assert [tuple(r) for r in rows] == [("BGMI", 40000)], [tuple(r) for r in rows]
print("PAST DAYS OK")
