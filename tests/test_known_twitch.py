"""Indian Twitch channels we know are asked for by name each scan (9 Dec: InvadingDarkness, English, ~200 viewers, was
live but below the top 2,000 worldwide and in no Indian language), and search finds names typed with a space.
Run: python3 tests/test_known_twitch.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/k.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, scene, platforms
scene._db(); c = store.main()
c.execute("INSERT INTO sc_channels (sid, platform, name, india, last_live) VALUES ('twitch:invadingdarkness','twitch','InvadingDarkness',1,?)", (time.time() - 86400,))
c.execute("INSERT INTO sc_channels (sid, platform, name, india, last_live) VALUES ('twitch:old','twitch','Old',1,?)", (time.time() - 40 * 86400,))
c.execute("INSERT INTO sc_channels (sid, platform, name, india, last_live) VALUES ('twitch:us','twitch','Us',0,?)", (time.time(),))
c.commit()
assert scene._known_twitch() == ["invadingdarkness"], scene._known_twitch()
asked = []
platforms._tw_logins = lambda ls: asked.extend(ls) or [{"vid": "twitch:invadingdarkness", "channel": "InvadingDarkness", "title": "EXPEDITION 33",
                                                        "viewers": 190, "category": "Clair Obscur: Expedition 33", "language": "en", "tags": ""}]
platforms._tw_streams = lambda prm: []
platforms._get = lambda *a, **k: {}
rows = scene.platform_india("twitch", {})
assert asked == ["invadingdarkness"] and [r["vid"] for r in rows] == ["twitch:invadingdarkness"], (asked, rows)
# search with a space
from tracker import ranks
ranks._R["rows"] = {"twitch:invadingdarkness": {"peak_all": 190}}   # his rankings row: search leaves out channels that never drew viewers
scene._SIDX.update(rows=[], blobs=None, ts=0)
scene._search_build()
assert [x["sid"] for x in scene.search("invading darkness", "global")["channels"]] == ["twitch:invadingdarkness"]
print("KNOWN TWITCH OK")
