"""Liquipedia read by itself every day: one request at a time, India's games first, a refusal respected, and an Indian
tournament of any game found, dated, listed and tracked with its official channels (owner, 2 Jan: "why cant it
automatically check liquipedia everyday ... Indian events should be accurate, all games").
Run: python3 tests/test_lp_daily.py"""
import os, sys, tempfile
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/l.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date
from tracker import autoev, events, liquipedia, scene, store

liquipedia._today = lambda: date(2027, 1, 22)
liquipedia.HAND_FILE = ""
autoev.date = type("D", (date,), {"today": staticmethod(lambda: date(2027, 1, 22))})
LISTS = {"pubgmobile": """*Upcoming
** Battlegrounds_Mobile_India_Series/2027/The_Grind | BGIS 2027: The Grind | icon= | startdate=Jan 23 | enddate=Feb 28
** Summer_Show/2027 | Summer Show 2027 | icon= | startdate=Jan 24 | enddate=Jan 26
** CMF_Star_Hunt | CMF Star Hunt | icon= | startdate=Jan 22 | enddate=Jan 24
*Ongoing
*Completed
""", "rocketleague": """*Upcoming
** Desi_Cup/2027 | Desi Cup 2027 | icon= | startdate=Jan 23 | enddate=Jan 25
** Paris_Open/2027 | Battle in Paris 2027 | icon= | startdate=Jan 23 | enddate=Jan 25
"""}
BOX = lambda c, y="", t="Online", s="2027-01-23", e="2027-02-28": f"""{{{{Infobox league
|name=X|country={c}
|type={t} |team_number=64
|sdate={s} |edate={e}
|youtube={y}
}}}}
==Text==
|youtube=notthis"""
PAGES = {"Battlegrounds Mobile India Series/2027/The Grind": BOX("India", "channel/UCugG6-k5QGbq_iDEPAnG4NQ"),
         "Summer Show/2027": BOX("India", s="2027-01-24", e="2027-01-26"), "CMF Star Hunt": BOX("Bangladesh", s="2027-01-22", e="2027-01-24"),
         "Desi Cup/2027": BOX("India", "@DesiCup", s="2027-01-23", e="2027-01-25"), "Paris Open/2027": BOX("France", s="2027-01-23", e="2027-01-25")}
asked, refuse = [], []


class R:
    headers = {}

    def __init__(self, code, js=None):
        self.status_code, self._j = code, js

    def json(self):
        return self._j


def get(url, params=None, **k):
    wiki, titles = url.split("/")[3], params["titles"].split("|")
    asked.append((wiki, titles))
    if refuse:
        return R(429)
    txt = lambda t: LISTS.get(wiki, "*Upcoming\n") if t.startswith("Liquipedia:") else PAGES.get(t.replace("_", " "), "")
    return R(200, {"query": {"normalized": [{"from": t, "to": t.replace("_", " ")} for t in titles if "_" in t],
                             "pages": [{"title": t.replace("_", " "), "revisions": [{"slots": {"main": {"content": txt(t)}}}]} for t in titles]}})


events._http.get = get
now = [1_000_000_000.0]
liquipedia.time = type("T", (), {"time": staticmethod(lambda: now[0]), "sleep": staticmethod(lambda s: None)})
assert liquipedia.step() == "list pubgmobile" and liquipedia.step() == "" and len(asked) == 1       # one request, then a wait
done = []
for _ in range(60):
    now[0] += liquipedia.SPACING + 1
    done.append(liquipedia.step())
done = [d for d in done if d]
assert done[:3] == ["list freefire", "list valorant", "list pubg"] and "pages pubgmobile" == done[3], done[:6]   # India first
assert {d[5:] for d in done if d.startswith("list")} >= set(liquipedia.WIKIS) - {"pubgmobile"}
assert len(asked) == len(done) + 1 and len(asked) < 45, len(asked)
T = {t["name"]: t for t in liquipedia.tours()}
assert T["Summer Show 2027"]["game"] == "BGMI" and T["Desi Cup 2027"]["india"] and not T["Battle in Paris 2027"]["india"] and not T["CMF Star Hunt"]["india"]
assert T["BGIS 2027: The Grind"]["start"] == "2027-01-23" and T["BGIS 2027: The Grind"]["end"] == "2027-02-28"
# listed on India's pages, Rocket League too; trackers with their official channels, none for other countries' leagues
up = {x["name"] for x in scene.tours_overview("in")["upcoming"]}
assert {"BGIS 2027: The Grind", "Desi Cup 2027", "Summer Show 2027"} <= up and "Battle in Paris 2027" not in up, up
r = autoev.sync(force=True)
assert set(r["new"]) == {"BGIS 2027: The Grind", "Desi Cup 2027", "Summer Show 2027"}, r
P = {p["name"]: (k, p) for k, p in events.PRESETS.items()}
assert P["BGIS 2027: The Grind"][1]["official_channels"] == ["UCugG6-k5QGbq_iDEPAnG4NQ"] and P["Desi Cup 2027"][1]["official_channels"] == ["@DesiCup"]
assert not P["Summer Show 2027"][1]["official_channels"] and events.get(P["Summer Show 2027"][0])
store.kv_set("lp_tours", {"ts": 1, "tours": store.kv_get("lp_tours")["tours"] + [{**T["Desi Cup 2027"], "id": "hand/Desi Cup 2027"}]})
liquipedia._CACHE["ts"] = 0
assert autoev.sync(force=True)["new"] == []           # one event, one tracker
# the organiser's channel added to the page later reaches the running tracker
PAGES["Summer Show/2027"] = BOX("India", "@SummerShow", s="2027-01-24", e="2027-01-26")
n = len(asked)
for _ in range(200):
    now[0] += liquipedia.SPACING + 1
    liquipedia.step()
assert autoev.sync(force=True)["new"] == []
assert events.PRESETS[P["Summer Show 2027"][0]]["official_channels"] == ["@SummerShow"]
# a refusal: nobody is asked until the rest is over, twice as long the second time; the lists are kept
refuse.append(1); n = len(asked); now[0] += 2 * 86400
liquipedia.step()
assert len(asked) == n + 1 and liquipedia.cool_left() > 3000
now[0] += liquipedia.SPACING + 1
assert liquipedia.step() == "" and len(asked) == n + 1
step1 = store.kv_get("lp_cool")["step"]
now[0] += step1
liquipedia.step()
assert store.kv_get("lp_cool")["step"] == 2 * step1 and len(asked) == n + 2
liquipedia._CACHE["ts"] = 0
assert "BGIS 2027: The Grind" in {t["name"] for t in liquipedia.tours()}
h = liquipedia.health()
assert not h["never_read"] and h["india_next"][0][0] in up, h
# kept by hand from first stage to final: the stage on the automatic list is not a second event
import json
liquipedia.HAND_FILE = os.environ["TRACKER_DB"] + ".json"
json.dump({"tours": [{"name": "BGIS 2027", "game": "BGMI", "wiki": "pubgmobile", "start": "2027-01-25", "end": "2027-04-04", "stages": True},
                     {"name": "Pune Cup", "game": "Clash Royale", "wiki": "clashroyale", "start": "2027-01-25", "end": "2027-01-26", "india": True}]},
          open(liquipedia.HAND_FILE, "w"))
liquipedia._CACHE["ts"] = 0
n = {t["name"]: t for t in liquipedia.tours()}
assert "BGIS 2027: The Grind" not in n and n["BGIS 2027"]["india"] and n["Pune Cup"]["india"] and "Summer Show 2027" in n
print("LP DAILY OK")
