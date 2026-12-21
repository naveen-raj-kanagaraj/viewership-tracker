"""Watch-party checks follow the event's game (21 Dec: GPA Free Fire counted no watch party, Nonstop Gaming's 38K
included, because the PUBG-era filters rejected every title naming Free Fire)."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("TRACKER_DB", os.path.join(tempfile.mkdtemp(), "t.db"))
from tracker import events, scene

ff = {"key": "gpaff", "game": "Free Fire", "match": []}
bg = {"key": "gpa", "game": "BGMI", "match": []}
pm = {"key": "pmgc", "game": "PUBG Mobile", "match": ["pmgc"]}

def s(vid, title):
    return {"vid": vid, "channel": "x", "channel_id": "UCx", "title": title, "viewers": 100}

ns = s("DOGJEnk0wC4", "[WATCH PARTY] FREE FIRE INDIA FINALS  DAY 3 | GOOGLE PLAY ARENA | LIVE   || NONSTOP GAMING")
assert events.wp_check(ff, ns) == "", events.wp_check(ff, ns)
assert events.relevant(ff, ns)
g1 = s("t5F1UMUcPmI", "GRAND FINALE D-1 GOOGLE PLAY ARENA  WATCH PARTY || FT- NG, RES, S8UL, TAG, OGxTE, RNTX")
assert events.wp_check(ff, g1) == ""
plain = s("v3", "Google Play Arena | Free Fire India Finals - Day 3 with Sharkshe")
assert events.wp_check(ff, plain) == "", events.wp_check(ff, plain)
scene._YCARD["v4"] = "Garena Free Fire"
assert events.wp_check(ff, s("v4", "Google Play Arena Free Fire finals live")) == ""
scene._YCARD["v5"] = "Minecraft"
assert events.wp_check(ff, s("v5", "Google Play Arena Free Fire finals live")).startswith("YouTube shows")
assert events.wp_check(ff, s("v6", "Google Play Arena Free Fire watch party + Valorant later")).startswith("the title also names")
# PUBG-side events keep rejecting Free Fire
assert events.wp_check(pm, s("v7", "PMGC watch party | free fire later")).startswith("the title also names")
scene._YCARD["v8"] = "Garena Free Fire"
assert events.wp_check(bg, s("v8", "Google Play Arena finals live")).startswith("YouTube shows")
print("WP GAME OK")
import re as _re
ffrx = events.PRESETS["gpaff"]["title_rx"]; bgrx = events.PRESETS["gpa"]["title_rx"]
assert _re.search(ffrx, "🔴WatchParty with SHARKSHE| Free Fire India Finals - Day 3🖤#tagontop", _re.I)
assert not _re.search(bgrx, "[WatchParty] S8UL vs Orangutan - Semi Finals -Google Play Arena | MLMS Split 2", _re.I)
assert _re.search(bgrx, "GOOGLE PLAY ARENA WATCHPARTY WITH LoLzZz | DAY 3 | BGMI", _re.I)
print("GPA TITLES OK")
