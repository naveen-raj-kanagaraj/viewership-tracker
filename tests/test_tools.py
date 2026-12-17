"""Owner tools in the admin portal (tracker/tools.py, owner 14 Dec): admin only; status, cards, reports, final numbers,
channel check with fixes, events and the hub strap. Run: python3 tests/test_tools.py"""
import os, sys, tempfile, io
d = tempfile.mkdtemp()
os.environ.update(TRACKER_DB=d + "/t.db", USERS_DB=d + "/u.db", GOOGLE_CLIENT_ID="cid", GOOGLE_CLIENT_SECRET="s",
                  SESSION_SECRET="x" * 40, ADMIN_KEY="k" * 20)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import web, tools, events, overrides, scene, scenepage, store, ranks, eventpage
K = "k" * 20
cl = web.app.test_client()
# admin only
for u in ("/admin/tools", "/admin/tools/cards", "/admin/tools/numbers", "/admin/tools/api?kind=lists", "/admin/tools/report?ev=pmgc",
          "/api/dropped"):
    assert cl.get(u).status_code in (403, 404), u
assert cl.post("/admin/tools/act", data={"action": "strap", "title": "x", "on": "1"}).status_code == 404
store.kv_set("events", {"pmgc": {"key": "pmgc", "name": "PMGC 2026", "active": True, "created": 1}})
scene._db()
for pg in ("", "/cards", "/reports", "/numbers", "/channel", "/events", "/channel?q=nobody"):
    r = cl.get(f"/admin/tools{pg}{'&' if '?' in pg else '?'}key={K}")
    assert r.status_code == 200 and "Tools" in r.data.decode(), (pg, r.status_code)
j = cl.get(f"/admin/tools/api?kind=lists&key={K}").get_json()
assert j["events"][0]["key"] == "pmgc" and {g["key"] for g in j["games"]} >= {"pmgc", "pmgc-gauntlet"}
# another site can't post with the owner's session
assert cl.post("/admin/tools/act", data={"key": K, "action": "strap"}, headers={"Origin": "https://evil.example"}).status_code == 403
# channel: mark real / block / Indian, no commit needed
sid = "yt:UCabcdefghijklmnopqrstuv"
r = cl.post("/admin/tools/act", data={"key": K, "action": "channel", "sid": sid, "field": "real", "val": "1"})
assert r.status_code == 302 and "/admin/tools/channel?q=" in r.headers["Location"] and overrides.real(sid)
cl.post("/admin/tools/act", data={"key": K, "action": "channel", "sid": sid, "field": "block", "val": "1"})
assert overrides.blocked(sid)
cl.post("/admin/tools/act", data={"key": K, "action": "channel", "sid": sid, "field": "block", "val": "0"})
cl.post("/admin/tools/act", data={"key": K, "action": "channel", "sid": "kick:SomeOne", "field": "india", "val": "yes"})
assert not overrides.blocked(sid) and "kick:someone" in overrides.india()
cl.post("/admin/tools/act", data={"key": K, "action": "channel", "sid": "twitch:sazof36", "field": "block", "val": "0"})
assert not overrides.blocked("twitch:sazof36")                       # unblock beats overrides.json
assert tools.resolve("https://live.letsgrowesports.com/india/ch/yt%3AUCXMgo8Drsmt_Y-AmDvHFHLw")[0] == "yt:UCXMgo8Drsmt_Y-AmDvHFHLw"
assert tools.resolve("https://www.youtube.com/channel/UCXMgo8Drsmt_Y-AmDvHFHLw")[0] == "yt:UCXMgo8Drsmt_Y-AmDvHFHLw"
assert tools.resolve("https://kick.com/Gaules")[0] == "kick:gaules"
ranks._R["dropped"] = [{"sid": sid, "test": "subscribers", "count": 24200, "peak_30d": 43063, "avg_30d": 18514}]
h = cl.get(f"/admin/tools/channel?q={sid}&key={K}").data.decode()
assert "viewbot test" in h and "Mark real" in h or "Unmark real" in h
# final numbers: event peaks / totals, back to the code's; tournament
orig = events.PRESETS["pmgc"].get("peak_fix")
cl.post("/admin/tools/act", data={"key": K, "action": "ev_numbers", "ev": "pmgc", "peaks": "2026-12-13 1700000\n2026-12-12, 999,999\nbad line", "hours": "25,000,000", "airtime": "56.5"})
assert events.PRESETS["pmgc"]["peak_fix"] == [{"peak": 1700000, "date": "2026-12-13"}, {"peak": 999999, "date": "2026-12-12"}]
assert events.PRESETS["pmgc"]["totals_fix"] == {"hours": 25000000, "airtime_h": 56.5, "abs": True} and events.peak_floor("pmgc", 5) == 1700000
events.PRESETS["pmgc"]["peak_fix"] = "changed in memory"           # the saved settings are put back every minute
events.admin_apply()
assert events.PRESETS["pmgc"]["peak_fix"][0]["peak"] == 1700000
cl.post("/admin/tools/act", data={"key": K, "action": "ev_numbers", "ev": "pmgc", "clear": "1"})
assert events.PRESETS["pmgc"].get("peak_fix") == orig and events.PRESETS["pmgc"]["totals_fix"].get("base_hours")
sm = {"summary": {"hours": 100, "airtime_h": 10.0, "avg": 10}}
events.PRESETS["pmgc"]["totals_fix"] = {"hours": 5000, "airtime_h": 20.0, "abs": True}
events.PRESETS["pmgc"]["peak_fix"] = []
out = eventpage.peak_fix("pmgc", sm)
assert out["summary"]["hours"] == 5000 and out["summary"]["avg"] == 250
events.admin_apply()
cl.post("/admin/tools/act", data={"key": K, "action": "tour_numbers", "name": "Some Cup 2026", "peak": "123,456", "hw": "999", "peaks": "2026-12-01 100000"})
fx = scene.tour_fixes()["Some Cup 2026"]
assert fx["peak"] == 123456 and fx["days"] == {"2026-12-01": 100000} and scene.tour_fixes()["PGL Major Singapore 2026"]["peak"] == 2324958
o = scene.tour_fix("Some Cup 2026", {"peak": 5, "hw": 5, "days": [{"day": "2026-12-01", "peak": 9}]})
assert o["peak"] == 123456 and o["days"][0]["peak"] == 100000
# events: end / hide, hub strap
cl.post("/admin/tools/act", data={"key": K, "action": "ev_flag", "ev": "pmgc", "field": "hidden", "val": "1"})
assert events.PRESETS["pmgc"]["hidden"] is True
cl.post("/admin/tools/act", data={"key": K, "action": "ev_flag", "ev": "pmgc", "field": "hidden", "val": "0"})
assert scenepage.hub_strap() == ""
cl.post("/admin/tools/act", data={"key": K, "action": "strap", "on": "1", "title": "BGIS 2027", "text": "Live now", "link": "javascript:alert(1)"})
hs = scenepage.hub_strap()
assert "BGIS 2027" in hs and "javascript" not in hs and 'href="#"' in hs
cl.post("/admin/tools/act", data={"key": K, "action": "strap", "title": "BGIS 2027", "link": "/e/bgis/"})
assert scenepage.hub_strap() == ""
# reports and Excel from one shape
D = {"kind": "event", "name": "Test Cup", "peak": 1000, "peak_when": "Sun 13 Dec", "hours": 5000, "avg": 250, "airtime_h": 20, "days_n": 2,
     "first": "Sat 12 Dec", "last": "Sun 13 Dec", "official": {"peak": 400, "hours": 2000, "pct": 40, "channels": 2},
     "watch": {"peak": 600, "hours": 3000, "pct": 60, "channels": 9}, "platforms": [{"name": "YouTube", "peak": 1000, "hours": 5000, "pct": 100}],
     "days": [{"day": "Sat 12 Dec", "peak": 800, "hours": 2000, "avg": 200}, {"day": "Sun 13 Dec", "peak": 1000, "hours": 3000, "avg": 300}],
     "best_day": {"day": "Sun 13 Dec", "peak": 1000}, "top_peak": [{"name": "A<b>", "platform": "youtube", "kind": "official", "logo": "", "peak": 400, "hours": 2000, "url": ""}],
     "top_hours": [], "officials": [], "channels": [], "languages": []}
h = tools.report_html(D)
assert "Test Cup" in h and "A&lt;b&gt;" in h and "@page" in h and "SAVE AS PDF" in h
from openpyxl import load_workbook
wb = load_workbook(io.BytesIO(tools.xlsx_bytes(D)))
assert wb["Summary"]["B4"].value == 1000 and wb["By day"].max_row == 3 and "Top by peak" in wb.sheetnames
# winners for cards
assert isinstance(tools.winners("pmgc"), list) and tools.winners("nope") == []
assert "/admin/tools/api?kind=winners" in tools.CARDS_HTML
print("TOOLS OK")

# ---- organisers (owner, 14 Dec) ----
import time as _t
from datetime import datetime as _dt
from tracker import orgs, ytextra
ytextra._db()
c = store.main()
now = int(_t.time())
day = _dt.fromtimestamp(now, events.REPORT_TZ).strftime("%Y-%m-%d")
with store._lock:
    c.executemany("INSERT OR REPLACE INTO sc_channels (sid, platform, name, url) VALUES (?,?,?,?)",
                  [("yt:UCnodwin000000000000000", "youtube", "NODWIN Gaming", "https://youtube.com/@nodwingaming"),
                   ("yt:UCnodwinhindi0000000000", "youtube", "NODWIN Gaming Hindi", ""), ("kick:nodwinkick", "kick", "nodwinkick", "https://kick.com/nodwinkick"),
                   ("yt:UCfan00000000000000000a", "youtube", "BGMI fan clips", "")])
    c.executemany("INSERT OR REPLACE INTO sc_vstreams VALUES (?,?,?,?,?,?,?,?)",
                  [("vidnodwin01", "yt:UCnodwin000000000000000", now - 7200, now - 3600, 50000, now - 5000, 40000, 60),
                   ("vidnodwin02", "yt:UCnodwinhindi0000000000", now - 7000, now - 3000, 30000, now - 5000, 50000, 60)])
    c.executemany("INSERT OR REPLACE INTO yt_videos (vid, sid, ts, title, live) VALUES (?,?,?,?,1)",
                  [("vidnodwin01", "yt:UCnodwin000000000000000", now - 7200, "BGMI Pro Series Grand Finals | English"),
                   ("vidnodwin02", "yt:UCnodwinhindi0000000000", now - 7000, "BGMI Pro Series Grand Finals | हिंदी")])
    c.execute("INSERT OR REPLACE INTO sc_daily VALUES (?,?,?,?,?,?,?)", (day, "kick:nodwinkick", "BGMI", 2000, now, 120, 3000))
    c.commit()
m = orgs.refresh_channels()
assert m["nodwin"] == {"yt:UCnodwin000000000000000", "yt:UCnodwinhindi0000000000", "kick:nodwinkick"}, m["nodwin"]
assert "UCnodwin000000000000000" in orgs.yt_ids()
assert orgs.lang_of("Finals | हिंदी") == "hi" and orgs.lang_of("Tamil stream") == "ta" and orgs.lang_of("Finals", "en-IN") == "en" and orgs.lang_of("x", "zxx") == ""
r = orgs.report("nodwin", day, day)
assert r["n_streams"] == 3 and r["hours"] == 93000 and r["peak_single"] == 50000, r
assert {a["name"] for a in r["by_lang"]} >= {"English", "Hindi"} and {a["name"] for a in r["by_platform"]} == {"Youtube", "Kick"}
orgs.tick([{"sid": "yt:UCnodwin000000000000000", "viewers": 50000, "game": "BGMI", "platform": "youtube", "streams": {"a": 1}},
           {"sid": "yt:UCnodwinhindi0000000000", "viewers": 30000, "game": "BGMI", "platform": "youtube", "streams": {"b": 1}},
           {"sid": "yt:UCother", "viewers": 9, "game": "BGMI", "platform": "youtube"}], now - 3700)
assert orgs.report("nodwin", day, day)["peak_combined"] == 80000
from openpyxl import load_workbook
wb = load_workbook(io.BytesIO(orgs.xlsx(orgs.report("nodwin", day, day))))
assert wb["Every stream"].max_row == 4 and "By language" in wb.sheetnames
h = cl.get(f"/admin/tools/orgs?o=nodwin&key={K}").data.decode()
assert "NODWIN Gaming" in h and "All streams at once" in h and "80,000" in h and "BGMI Pro Series" in h
assert cl.get(f"/admin/tools/org.xlsx?o=nodwin&key={K}").status_code == 200 and web.app.test_client().get("/admin/tools/org.xlsx?o=nodwin").status_code == 404   # (cl is the owner's remembered browser by now)
r = cl.post("/admin/tools/act", data={"key": K, "action": "org_ch", "o": "nodwin", "do": "remove", "sid": "kick:nodwinkick"})
assert r.status_code == 302 and "o=nodwin" in r.headers["Location"] and "kick:nodwinkick" not in orgs.channels("nodwin")
cl.post("/admin/tools/act", data={"key": K, "action": "org_ch", "o": "nodwin", "do": "add", "q": "https://kick.com/nodwinkick"})
assert "kick:nodwinkick" in orgs.channels("nodwin")
cl.post("/admin/tools/act", data={"key": K, "action": "org_new", "name": "Villager Esports", "words": "villager"})
assert "villager-esports" in orgs.orgs()
# the API search's live streams join the scan
orgs._API["apivid00001"] = {"vid": "apivid00001", "channel_id": "UCapi", "channel": "X", "title": "BGMI live", "viewers": 500, "ts": _t.time()}
F = {}
assert orgs.api_merge(F, scene._yt_add) == 1 and F["yt:UCapi"]["streams"] == {"apivid00001": 500}
# the searches cover every category and country in turn, paced to the quota left
q1 = orgs._queries(); q2 = orgs._queries()
cats = {x[1].get("videoCategoryId") for x in q1 + q2 if x[1].get("videoCategoryId")}
assert ("", {}, 3) in q1 and len(cats) >= 10 and q1[2] != q2[2] and len(orgs.ROT) == 450
events._YTQ.update(day=_dt.now(__import__("zoneinfo").ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d"), n=0)
assert orgs.SEARCH_MIN_SEC <= orgs._next_wait(1900) <= 1800
events._YTQ["n"] = 10 ** 9
assert orgs._next_wait(1900) > 600                                                   # quota spent: wait for the new day
events._YTQ["n"] = 0
# health in plain words
hh = tools.health_page({"scan": {"last_saved_min_ago": 1, "live": 100}, "rankings": {"updated_min_ago": 70}, "wal_mb": 100, "load": [1]}, "")
assert "Rankings" in hh and hh.index("Rankings") < hh.index("Live numbers")          # problems first
assert cl.get(f"/admin/health?key={K}").status_code == 200 and "Technical page" in cl.get(f"/admin/health?key={K}").data.decode()
print("ORGS OK")
