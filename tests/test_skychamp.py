"""Skyesports Championship 2026 (owner, 27 Dec): official streams and watch parties by title, other Skyesports events and
other games out. Run: python tests/test_skychamp.py"""
import os, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events, scene, store, liquipedia, autoev
from datetime import date
K = "skychamp"
ev = events.create(K)
assert ev["key"] == K and events.get(K) and events.PRESETS[K]["game"] == "BGMI"


def s(title, vid="abcdefghijk", ch="Some Streamer", cid="UCxxxxxxxxxxxxxxxxxxxxxx"):
    return {"vid": vid, "title": title, "channel": ch, "channel_id": cid, "viewers": 500}


YES = ["SKY ESSPORTS WATCHPARTY WITH SID", "Skyesports Championship 2026 | Watch Party | Day 1", "SKYESPORTS WATCHPARTY WITH SID", "SKY ESPORTS CHAMPIONSHIP WATCH PARTY",
       "Team IQOOSoul tournament watchparty. Epigrotive.Later Skyesports WatchParty", "WATCH PARTY SOUL vs GODL #skyesports",
       "Skyesports Championship 7.0 The Gauntlet Day 1", "BGMI Gauntlet Day 1 Watch Party Ft SOUL, GODL", "SC 26 DAY 2 WATCHPARTY",
       "Skyesports Championship - The Vanguard Day 1 Watch Party", "BGMI The Vanguard Day 2 | Skyesports", "Skyesports Champions Series - Day 1",
       "BGMI Conquest Day 3 watchparty", "SKYESPORTS CHAMPIONSHIOP WATCHPARTY WITH HEAD COACH",
       "WATCHPARTYSkyesports Championship - The Gauntlet - Day 1 - BGMI [RP GIVEAWAY]", "Skyesports Championship 2027 Grand Finals Day 4", "SKYESPORTS CHAMPIONSHIP FINAL SURVIVAL"]
NO = ["Pokémon UNITE Aeos Crown 2027 – India Qualifier | Skyesports", "Sky Sports Cricket live IND vs AUS", "CEGC 2026 - Grand Finals Day 5 - BGMI",
      "BGMI rank push with subs", "ISAAC GAUNTLET+ & Making New Isaac MINIGAMES", "PMGC Gauntlet BGMI watch party", "Valorant Vanguard error fix",
      "Skyesports Championship 2025 Grand Finals replay", "Skyesports watchparty and Valorant ranked", "Epigrotive Christmas Carnival! Watch Party",
      "Christmas Carnival Season - 1 | Grand Carnival | Judgement Day Watch Party", "BGMI SCRIMS then WATCHPARTY"]
for t in YES:
    assert events.relevant(ev, s(t)), (t, events._REJ.get(K))
    assert events.relevant(ev, s(t, "kick:someone", "someone", "kick:someone")), t
for t in NO:
    assert not events.relevant(ev, s(t)), t
# official: its Kick and YouTube, only while showing this event
assert events.relevant(ev, s("Skyesports Championship 2026 - Gauntlet Day 1 - BGMI", "kick:skyesports", "skyesports", "kick:skyesports"))
assert events.relevant(ev, s("BGMI Gauntlet Day 1 - Map Stream", "kick:skyesports_2", "skyesports_2", "kick:skyesports_2"))
assert not events.relevant(ev, s("CEGC 2026 - Grand Finals Day 5 - BGMI", "kick:skyesports", "skyesports", "kick:skyesports"))
assert not events.relevant(ev, s("Pokémon UNITE Aeos Crown", "yyyyyyyyyyy", "Skyesports", "UCrsY_XXxKmCI8AI8gRf-0uw"))
# streams only the site's scan saw
scene._LIVE = {"kick:newguy": {"title": "SKYESPORTS WATCHPARTY", "name": "newguy", "streams": {"kick:newguy": 900}, "india": True},
               "kick:other": {"title": "GTA RP", "name": "other", "streams": {"kick:other": 900}, "india": True}}
assert [x["vid"] for x in events.scene_matches(ev)] == ["kick:newguy"]
# listed once, dates right, no second automatic tracker
row = [t for t in liquipedia._merge_hand([]) if t["name"] == events.PRESETS[K]["lp_name"]]
assert len(row) == 1 and row[0]["game"] == "BGMI" and row[0]["start"] == "2026-12-27" and row[0]["end"] == events.PRESETS[K]["last_day"]
assert not autoev.candidates([dict(row[0], status="ongoing")], date(2026, 12, 27), {})
print("SKYCHAMP OK")
