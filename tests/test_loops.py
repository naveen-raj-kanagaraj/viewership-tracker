"""24/7 streams (owner, 8 Dec, option C): clocks never in creator rankings, loops hidden unless 'Show 24/7 streams',
both still tracked; admin tags win over overrides.json; suggestions are never applied by themselves; Ask says so.
Run: python3 tests/test_loops.py"""
import json, os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/l.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta
from tracker import store, scene, ranks, ytextra, profiles, events, overrides, loops, ask_tools
scene._db(); ytextra._db(); profiles._db()
c = store.main()
T = datetime.now(events.REPORT_TZ).date()
day = lambda n: (T - timedelta(days=n)).strftime("%Y-%m-%d")
now = int(time.time())
ch = [("yt:UCclock", "Time In India Clock", "Time in India now"), ("yt:UClofi", "Lofi Radio", "lofi radio beats"),
      ("yt:UCcreator", "Real Creator", "GTA RP day 5"), ("yt:UCchant", "Chant Loop", "Hanuman Chalisa 24/7")]
c.executemany("INSERT INTO sc_channels (sid, platform, name, last_live, india, country, title) VALUES (?,'youtube',?,?,1,'IN',?)",
              [(s, n, now, t) for s, n, t in ch])
for n in range(1, 30):                         # the chant: 23 hours a day, the others an evening each
    for sid, hw, mins in (("yt:UCclock", 900, 1380), ("yt:UClofi", 3000, 1380), ("yt:UCcreator", 2000, 180), ("yt:UCchant", 700, 1380)):
        c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (day(n), sid, "Music" if sid != "yt:UCcreator" else "GTA V",
                                                                  int(hw * 60 / mins * 1.2), 0, mins, hw))
c.executemany("INSERT INTO yt_videos (vid, sid, ts, title, live) VALUES (?,?,?,?,1)",
              [(f"c{i}", "yt:UCchant", now - i * 86400, "LIVE: Hanuman Chalisa | Jai Hanuman") for i in range(4)])
c.commit()
# the owner's file: the clock and lofi tagged; the chant isn't (a suggestion)
path = os.path.join(os.path.dirname(os.path.abspath(store.DB_PATH)), "overrides.json")
json.dump({"india": [], "not_india": [], "block": [], "clock": ["yt:UCclock"], "loop": ["yt:UClofi"]}, open(path, "w"))
overrides._O["at"] = 0
assert overrides.stream_kind("yt:UCclock") == "clock" and overrides.stream_kind("yt:UClofi") == "loop"
assert overrides.stream_kind("yt:UCcreator") is None
ranks.compute()
R = ranks._R["rows"]
assert all(s in R for s, _, _ in ch), list(R)          # still tracked
top = lambda **k: [r["sid"] for r in ranks.top("all", "live_30d", "IN", **k)["rows"]]
assert top() == ["yt:UCcreator", "yt:UCchant"], top()
assert top(loops=True) == ["yt:UClofi", "yt:UCcreator", "yt:UCchant"], top(loops=True)      # never the clock
assert ranks.top("all", "live_30d", "IN", loops=True)["rows"][0]["stream_kind"] == "loop"
assert ("yt:UClofi", "live", "world") not in ranks._R["rank"] and ("yt:UCcreator", "live", "world") in ranks._R["rank"]
rng = lambda **k: [r["sid"] for r in ranks.top_range("all", "live", "IN", "", day(7), day(1), **k)["rows"]]
assert "yt:UClofi" not in rng() and "yt:UCclock" not in rng() and "yt:UClofi" in rng(loops=True) and "yt:UCclock" not in rng(loops=True)
# suggestions: the chant (500+ hours live, the same title again and again); never applied by itself
s = loops.suggestions()
assert [e["sid"] for e in s] == ["yt:UCchant"] and "same title" in s[0]["why"], s
assert overrides.stream_kind("yt:UCchant") is None
# the owner tags it here; tags set here win over the file ('none' clears the file's tag)
assert loops.tag("yt:UCchant", "loop") and loops.tag("yt:UClofi", "none") and not loops.tag("yt:UCx", "banana")
assert overrides.stream_kind("yt:UCchant") == "loop" and overrides.stream_kind("yt:UClofi") is None
assert top() == ["yt:UClofi", "yt:UCcreator"], top()
assert loops.suggestions() == []                           # tagged or dismissed: not suggested again
assert "Chant Loop" in loops.admin_body() and "Clock / tracker" in loops.admin_body()
# Ask says when a stream is a 24/7 stream
assert ask_tools._stype("yt:UCchant")["stream_type"].startswith("24/7 loop") and ask_tools._stype("yt:UCcreator") == {}
assert "clock" in ask_tools._stype("yt:UCclock")["stream_type"]
print("LOOPS OK")
