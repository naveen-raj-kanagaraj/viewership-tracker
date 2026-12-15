"""Google Play Arena 2026 (owner, 15 Dec): two trackers by game. A title naming Free Fire goes to gpaff, one naming
no other game goes to gpa (BGMI); other games' titles (MLBB, chess ...) to neither. Run: python3 tests/test_gpa.py"""
import os, sys, re, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events, autoev
B, F = events.PRESETS["gpa"], events.PRESETS["gpaff"]
cases = [("[LIVE] Google Play Arena | Free Fire India Finals - Day 2", 0, 1),
         ("[WATCH PARTY] GRAND FINALE D-2 GOOGLE PLAY ARENA || Free Fire India Finals - Day 2", 0, 1),
         ("GRAND FINALS DAY-1 || GOOGLE PLAY ARENA WATCHPARTY || FT - OG ,TAG,S8UL,RES", 1, 0),
         ("TAG ROSTER ANNOUNCED EG FEST & GOOGLEPLAY ARENA WATCHPARTY Ft TAG, SOUL", 1, 0),
         ("[HINDI] Google Play Arena BGMI Online Finals Day 2", 1, 0),
         ("Google Play Arena | MLBB Finals", 0, 0), ("Google Play Arena Chess Finals", 0, 0),
         ("GOGLE PLAY ARENA WATCHPARTY AND TAG NEW LINEUP", 1, 0),            # ravensharplive's typo (15 Dec)
         ("WatchParty WITH SID BGMI Finals - Day 1 #Ad #GooglePlayArena", 1, 0),
         ("Home play arena is live", 0, 0), ("BGMI ranked push", 0, 0)]
for t, b, f in cases:
    assert bool(re.search(B["title_rx"], t, re.I)) == bool(b), t
    assert bool(re.search(F["title_rx"], t, re.I)) == bool(f), t
assert B["official_channels"] == ["UCbgq4Y6WypFnBBzrBDgR0zA"] and B["official_title"] and B["title_required"]
assert re.search(B["scene_match"], "GOGLE PLAY ARENA WATCHPARTY", re.I) and re.search(B["scene_match"], "GOOGLE PLAY ARENA WATCH PARTY", re.I) and not re.search(B["scene_match"], "Home play arena", re.I)
ev = events.create("gpa")
assert ev["key"] == "gpa" and events.get("gpa")
# the automatic tracker of the same Liquipedia page is closed and hidden (owner, 15 Dec: "why two?")
from tracker import store
store.kv_set("auto_presets", {"lp-gpa-bgmi-202-791d": {"name": "GPA BGMI 2026", "game": "BGMI", "lp": "x"},
                              "lp-other": {"name": "Other Cup", "game": "BGMI", "lp": "y"}})
autoev.load()
assert events.PRESETS["lp-gpa-bgmi-202-791d"]["ended"] and events.PRESETS["lp-gpa-bgmi-202-791d"]["hidden"]
assert not events.PRESETS["lp-other"].get("ended") and "gpa" in events.PRESETS
print("GPA OK")
