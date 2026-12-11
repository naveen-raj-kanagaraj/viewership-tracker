"""Only streams showing the event count on its page (owner, 11 Dec, PMGC + CEGC finals): titles from the live pages
that were wrongly counted, and ones that must stay. Run: python3 tests/test_event_accuracy.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/e.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import events

# the events as stored before 11 Dec: CEGC with the wide match words and any_title
cegc = {"key": "cegc", "name": "CEGC", "official": ["sky esports"], "any_title": True,
        "match": ["cegc", "c e g c", "sky esports", "skyesports", "watch party", "watchparty", "watch along", "watchalong"]}
pmgc = {"key": "pmgc", "name": "PMGC 2026", "official": events.PRESETS["pmgc"]["official"], "match": events.PRESETS["pmgc"]["match"]}

def s(vid, title, ch="x", cid=""):
    return {"vid": vid, "title": title, "channel": ch, "channel_id": cid, "viewers": 100}

cases = [
    (cegc, s("kick:neyoo_gaming", "🚨BIGBOSS WATCHPARTY 🚨 SUPPORT SCOUT OP🚨", "neyoo_gaming"), False),
    (cegc, s("kick:sheekgaming", "[WatchParty] MLBB Pro Playoffs - Last Chance Qualifiers", "sheekgaming"), False),
    (cegc, s("kick:soulaman", "5 Man Valorant Now and Reaction Stream Later", "soulaman"), False),
    (cegc, s("kick:lolzzzgaming", "BATTLIN GRAND FINALS WATCHPARTY WITH LOLZZZ", "lolzzzgaming"), False),
    (cegc, s("5VYji-FQA5s", "PMGC 2026 | GROUP GREEN DAY 2 - WATCHPARTY WITH SNAX", "Snax Gaming"), False),
    (cegc, s("LllSZZAdlas", "FOR TEAM INDIA - GO Resurrection | FFWS 2026 Grand Finals Watchparty", "shreeman legend live"), False),
    (cegc, s("aaaaaaaaaa1", "Qualified For Cegc Grands 🏆📈 Scrims Live❤️ | UsgTigerOg |", "Tigerog"), False),
    (cegc, s("aaaaaaaaaa2", "Playing with Noobs😂#bgmi #live #scrimslive #cegc", "Nexii Gaming"), False),
    (cegc, s("kick:cgrislive", "CEGC & PMGC Updates :)  Cgr", "cgrislive"), False),
    (cegc, s("kick:karftonindiaesports", "CEGC 2026 - BGMI DAY 17 By @Skyesports  HIGHLIGHTS", "karftonindiaesports"), False),
    (cegc, s("kick:skyesports", "Skyesports Champions Series - Day 1", "skyesports"), False),
    (cegc, s("kick:skyesports", "CEGC 2026 - Grand Finals Day 2 - BGMI", "skyesports"), True),
    (cegc, s("kick:snaxgaming", "CEGC GRAND FINALS DAY 2 - WATCHPARTY WITH SNAX", "snaxgaming"), True),
    (cegc, s("kick:vaadhiyaar", "GRAND FINALS CEGC THE RISE DAY - 1 ft iQOO TeamTamilas", "vaadhiyaar"), True),
    (cegc, s("aaaaaaaaaa3", "CECG 2026 Grand Finals Day 2 Watch Party with@JONNYGAMING-n3r", "JONNY GAMING"), True),
    (cegc, s("aaaaaaaaaa4", "CEGC 2026 DAY 16 BGMI", "TAG SHUBHAM"), True),
    (pmgc, s("aaaaaaaaaa6", "IRL from pmgc venue with Horaa", "Zuno X Live"), False),
    (pmgc, s("aaaaaaaaaa7", "CEGC GRAND FINALS DAY 2 - WATCHPARTY WITH SNAX", "Snax Gaming"), False),
    (pmgc, s("aaaaaaaaaa8", "PMGC 2026 | The Gauntlet Day 2 - WATCHPARTY WITH SNAX", "Snax Gaming"), True),
    (pmgc, s("aaaaaaaaaa9", "2026 PMGC SON ŞANS 2.GÜN !!  | AMİGO PUBG MOBİLE  #pubgmobile", "Amigo"), True),
    (pmgc, s("aaaaaaaab10", "[EN] 2026 PMGC League | Grand Finals Day 1 | PUBG MOBILE Global Championship", "PUBG MOBILE Esports",
             "UCmeeY9kzNswUpbYyJntb3Aw"), True),
]
bad = [(e["key"], x["channel"], x["title"], want) for e, x, want in cases if events.relevant(e, x) != want]
assert not bad, "\n".join(map(str, bad))
print(f"EVENT ACCURACY OK ({len(cases)} cases)")
