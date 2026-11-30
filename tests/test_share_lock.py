"""Share cards and media kits are made by the team (owner, 29 Nov: "lock the media kit, compare, share stats ... show
an option to sign in/dm @letsgrowesports and we will send the stats ... a page where it shows their email id and for
which streamer have they asked for"), plus the all-in-one card and a channel's live-list ranks.
Run: python3 tests/test_share_lock.py"""
import os, sys, tempfile, json
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/s.db"
os.environ["ADMIN_KEY"] = "a" * 20
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
from tracker import store, scene, ranks, events, ytextra, web, badge, statreq, sharekit, chpage, rankpage, comparepage, auth
scene._db(); ytextra._db()
c = store.main()
d = datetime.now(events.REPORT_TZ).date().strftime("%Y-%m-%d")
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES (?,?,?,?,?)",
              [("yt:UC" + "j" * 22, "youtube", "JONATHAN GAMING", 1, "IN"), ("kick:k", "kick", "K", 1, "IN"), ("yt:UC" + "w" * 22, "youtube", "W", 0, "US")])
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [(d, "yt:UC" + "j" * 22, "BGMI", 98000, 0, 180, 110000),
              (d, "kick:k", "BGMI", 5000, 0, 120, 6000), (d, "yt:UC" + "w" * 22, "BGMI", 200000, 0, 120, 300000)])
c.commit()
ranks.compute()
# a channel's places in the all-platform live lists: on its page and first among its share-card ranks
assert ranks.live_ranks("yt:UC" + "j" * 22) == []                     # not built yet
assert ranks.live_ranks_build() >= 2
J = "yt:UC" + "j" * 22
lr = ranks.live_ranks(J)
assert {(o["metric"], o["country"], o["rank"]) for o in lr} >= {("avg_7d", "IN", 1), ("avg_7d", "", 2)}, lr     # India and the Global page
op = badge.options(J)
assert op[0].get("live") and op[0]["title"] == "live channel in India" and op[0]["by"].startswith("by "), op[:2]
# the media kit: the team makes it; others request it or DM
cl = web.app.test_client()
auth.ENABLED, web._auth.ENABLED = True, True
web._auth.is_admin = lambda: False
web._auth.user = lambda: None
h = cl.get("/india/kit/" + J).get_data(as_text=True)
assert "Sign in to request it" in h and "ig.me/m/letsgrowesports" in h and "JONATHAN GAMING" in h, h[:300]
assert cl.get("/api/kit?sid=" + J).json == {"locked": {"what": "kit"}}
assert cl.post("/api/statreq", json={"sid": J, "name": "JONATHAN GAMING", "what": "Share card"}).status_code == 401
web._auth.user = lambda: {"email": "fan@example.com", "name": "Fan"}
h = cl.get("/india/kit/" + J).get_data(as_text=True)
assert "Request the media kit" in h and "/api/statreq" in h
j = cl.post("/api/statreq", json={"sid": J, "name": "JONATHAN GAMING", "what": "Share card", "page": "/india/ch/" + J}).json
assert j == {"ok": True, "email": "fan@example.com"}, j
cl.post("/api/statreq", json={"sid": J, "name": "JONATHAN GAMING", "what": "Share card"})          # same within a minute: kept once
cl.post("/api/statreq", json={"sid": "bad sid", "name": "Snax", "what": "Media kit"})                 # a bad id is dropped, the ask kept
R = statreq.recent()
assert len(R) == 2 and R[1]["sid"] == J and R[0]["sid"] == "" and R[0]["name"] == "Snax", R
K = "?key=" + "a" * 20
a = cl.get("/admin/requests" + K).get_data(as_text=True)
assert "fan@example.com" in a and "JONATHAN GAMING" in a and "Share card" in a and "Requests" in a
assert cl.post("/admin/requests/done" + K, data={"id": R[1]["id"], "done": "1"}).status_code == 302
assert statreq.recent()[1]["done"] == 1
assert cl.get("/admin/requests").status_code == 404                     # owner only
web._auth.is_admin = lambda: True                                       # the owner gets the real kit
assert "Request the media kit" not in cl.get("/india/kit/" + J).get_data(as_text=True)
# the studio: only admins open it; everyone else gets the request panel, every share button and the kit link too
js = sharekit.JS.decode() if isinstance(sharekit.JS, bytes) else sharekit.JS
for want in ("SK.can = async", "SK.ask = async", "REQUEST THESE STATS", "DM @LETSGROWESPORTS", "a[href*=\"/kit/\"]",
             "D.mix = {name: 'All in one'", "WHAT TO SHOW", "MIXMAX", "SK.hi = hi", "=s800-c-k-c0x00ffffff-no-rj"):
    assert want in js, want
assert "designs:['mix','badge','peak','tiles','curve']" in chpage.build_html(J, "JONATHAN GAMING", "in")
assert "live_ranks" in chpage.build_html(J, "JONATHAN GAMING", "in")
rp = rankpage.build_html("in")
assert "REGION==='in'?'YouTube, Twitch & Kick'" in rp and "Top ${C.game} channels" in rp
cp = comparepage.build_html("in")
assert "CANSHARE()" in cp and "mobTable(L,rows)" in cp and 'id="qa"' in cp
print("SHARE LOCK OK")
