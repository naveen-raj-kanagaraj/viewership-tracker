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
