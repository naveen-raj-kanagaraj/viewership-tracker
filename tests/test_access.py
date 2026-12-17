"""Tracked event pages locked below the top for visitors (tracker/access.py, owner 17 Dec). Run: python3 tests/test_access.py"""
import os, sys, tempfile, json, time
d = tempfile.mkdtemp()
os.environ.update(TRACKER_DB=d + "/t.db", USERS_DB=d + "/u.db", GOOGLE_CLIENT_ID="cid", GOOGLE_CLIENT_SECRET="s",
                  SESSION_SECRET="x" * 40, ADMIN_KEY="k" * 20, ADMIN_EMAILS="boss@lge.in", GMAIL_APP_PASSWORD="")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import web, access, store, events, auth, eventpage
K = "k" * 20
cl = web.app.test_client()

full = {"key": "gpa", "name": "Google Play Arena BGMI", "ticks": 100, "now": 1, "peak": 174666, "peak_when": "x", "avg": 72534,
        "peak_official": 84199, "peak_watch": 148143, "official_live": False, "platform_names": ["YouTube", "Kick"],
        "platforms": [{"platform": "youtube", "peak": 1}], "days": [{"day": "Tue", "peak": 1}],
        "wp": [{"vid": "a", "channel": "Snax Gaming"}], "wp_all": [{"channel": "Snax Gaming"}], "streams_all": [{"channel": "Snax Gaming"}],
        "summary": {"channels": [{"channel": "Snax Gaming"}]}, "roster": [{"name": "Snax"}], "tail": [[1, 2]], "wp_tail": {"a": []},
        "live": [{"vid": "v", "channel": "Snax Gaming", "title": "t", "kind": "watch party", "viewers": 9, "platform": "youtube", "url": "u"}],
        "last_broadcast": {"day": "Yesterday", "when": "w", "peak": 174666, "peak_when": "05:51 PM IST", "split": {"official": 1, "watch": 2},
                           "avg": 83632, "peak_official": 28675, "peak_watch": 148143, "hours": 9,
                           "streams": [{"vid": "x", "channel": "Snax Gaming", "title": "WP", "kind": "watch party", "viewers": 90324, "platform": "youtube"}]}}
lk = access.lock(full)
txt = json.dumps(lk)
assert "Snax" not in txt and lk["locked"] and lk["peak"] == 174666 and lk["avg"] == 72534
assert lk["last_broadcast"]["split"] == {"official": 1, "watch": 2} and lk["last_broadcast"]["streams"] == [{"kind": "watch party", "viewers": 90324, "platform": "youtube"}]
assert lk["live"][0] == {"kind": "watch party", "viewers": 9, "platform": "youtube"} and lk["days"] == [] and lk["summary"] == {} and "roster" not in lk
assert lk["platforms"] == full["platforms"] and "hours" not in lk["last_broadcast"]

# the routes: visitors get the locked answer, auth=1 without access too; series / daystreams locked
store.kv_set("events", {"gpa": {"key": "gpa", "name": "Google Play Arena BGMI", "active": True, "created": 1}})
web._EVD["gpa"] = (time.time() + 60, json.dumps(full))
for u in ("/e/gpa/data?t=1", "/e/gpa/data?auth=1&t=1"):
    j = cl.get(u).get_json()
    assert j["locked"] and "Snax" not in json.dumps(j), u
assert cl.get("/e/gpa/data?t=1").headers["Cache-Control"].startswith("public")
assert cl.get("/e/gpa/series?t=1").get_json() == {"locked": True}
assert cl.get("/e/gpa/daystreams/2026-12-16?t=1").get_json() == {"locked": True}
# the owner (admin key) gets everything, never cached
r = cl.get(f"/e/gpa/data?auth=1&t=1&key={K}")
assert "Snax" in r.data.decode() and r.headers["Cache-Control"] == "no-store"

# access list: grant, keys, expiry, revoke
r = access.grant("Org Person <Person@Nodwin.com>", ["gpa"], 0, "NODWIN")
assert r["email"] == "person@nodwin.com" and access.keys_for("PERSON@nodwin.com") == ["gpa"]
access.grant("all@x.com", [], 30)
assert access.keys_for("all@x.com") == ["*"]
rows = access.entries(); rows[-1]["until"] = int(time.time()) - 5; store.kv_set(access.KV, rows); access._CACHE["at"] = 0
assert access.keys_for("all@x.com") == []
assert access.revoke("all@x.com") and not access.revoke("nobody@x.com")
try:
    access.grant("not an email", ["*"]); raise SystemExit("bad email accepted")
except ValueError:
    pass

# a signed-in person on the list sees gpa in full; someone else doesn't
def login(email):
    with auth._lock:
        c = auth._db()
        c.execute("INSERT OR IGNORE INTO users (sub, email, name, created, sess) VALUES (?,?,?,?,1)", ("g-" + email, email, email, int(time.time())))
        c.commit()
        uid = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()[0]
    c2 = web.app.test_client()
    with c2.session_transaction() as s:
        s["uid"], s["v"] = uid, 1
    return c2
cp = login("person@nodwin.com")
assert "Snax" in cp.get("/e/gpa/data?auth=1&t=2").data.decode()
assert cp.get("/e/gpa/data?t=2").get_json()["locked"]                    # without auth=1: the public (cacheable) copy
me = cp.get("/auth/me").get_json()
assert me["ev_access"] == ["gpa"], me
co = login("other@x.com")
assert co.get("/e/gpa/data?auth=1&t=3").get_json()["locked"] and co.get("/auth/me").get_json()["ev_access"] == []
cb = login("boss@lge.in")
assert cb.get("/auth/me").get_json()["ev_access"] == ["*"] and "Snax" in cb.get("/e/gpa/data?auth=1&t=4").data.decode()

# admin page: add (no mail set up: a Gmail compose link), list, remove; visitors can't
assert cl.get("/admin/tools/access").status_code == 404
r = cl.post("/admin/tools/act", data={"key": K, "action": "access_add", "email": "new@sponsor.com", "ev": "gpa", "days": "30", "send": "1"})
assert r.status_code == 302 and "mail=new%40sponsor.com" in r.headers["Location"] or "mail=new@sponsor.com" in r.headers["Location"], r.headers["Location"]
assert access.keys_for("new@sponsor.com") == ["gpa"]
h = cl.get(f"/admin/tools/access?key={K}&mail=new@sponsor.com").data.decode()
assert "new@sponsor.com" in h and "mail.google.com/mail/?authuser=mail2lge%40gmail.com" in h and "GMAIL_APP_PASSWORD" in h
subj, text, html = access.message(access.entries()[-1])
assert "Google Play Arena BGMI" in subj and "/signin?next=/e/gpa/" in text.replace("%2F", "/") and "new@sponsor.com" in html
ok, m = access.send(access.entries()[-1])
assert not ok and "not set up" in m
cl.post("/admin/tools/act", data={"key": K, "action": "access_del", "email": "new@sponsor.com"})
assert access.keys_for("new@sponsor.com") == []

# the page itself carries the lock card and asks with auth=1 only for people with access
pg = eventpage.build_html("gpa", live=True)
assert "function LOCKH()" in pg and "ig.me/m/letsgrowesports.igc" in pg and "mailto:mail2lge@gmail.com" in pg and "AQ='auth=1&'" in pg
assert "fetch('data?'+AQ+'t='" in pg and "fetch('series?'+AQ+'t='" in pg and "'daystreams/'+d+'?'+AQ+'t='" in pg
print("ACCESS OK")
# the default event's old addresses (/data, /series, /daystreams) are locked the same way
store.kv_set("site_event", "gpa")
for u in ("/data?t=1", "/series?t=1", "/daystreams/2026-12-16"):
    r = cl.get(u)
    assert r.status_code == 200 and "Snax" not in r.data.decode() and (r.get_json() or {}).get("locked"), u
print("ROOT OK")

# the owner's device and network (owner, 17 Dec: "it should never ask me to sign in ... my ip and device should always be permitted")
IP = {"CF-Connecting-IP": "81.2.69.160"}
dev = web.app.test_client()
assert dev.get("/admin/tools/access", headers=IP).status_code == 404            # unknown browser: nothing
dev.get(f"/admin/tools/access?key={K}", headers=IP)                              # the owner opens admin once (admin key)
assert dev.get_cookie("lge_own") and dev.get_cookie("lge_o").value == "1"
assert dev.get("/admin/tools/access", headers=IP).status_code == 200            # from then on: no key, no sign-in
me = dev.get("/auth/me", headers=IP).get_json()
assert me["owner"] and me["admin"] and me["ev_access"] == ["*"] and not me["signed_in"]
assert "Snax" in dev.get("/e/gpa/data?auth=1&t=9", headers=IP).data.decode()
assert "remembered as yours" in dev.get("/admin/tools/access", headers=IP).data.decode()
# another device on the same network: full data and no sign-in, but not admin
ph = web.app.test_client()
me = ph.get("/auth/me", headers=IP).get_json()
assert me["owner"] and not me["admin"] and me["ev_access"] == ["*"] and ph.get_cookie("lge_o")
assert "Snax" in ph.get("/e/gpa/data?auth=1&t=10", headers=IP).data.decode()
assert ph.get("/admin/tools/access", headers=IP).status_code == 404
# a stranger elsewhere: locked
st = web.app.test_client()
assert not st.get("/auth/me", headers={"CF-Connecting-IP": "9.9.9.9"}).get_json()["owner"]
assert st.get("/e/gpa/data?auth=1&t=11", headers={"CF-Connecting-IP": "9.9.9.9"}).get_json()["locked"]
# forget all devices: the remembered browser is a stranger again (the network too once forgotten)
dev.post("/admin/tools/act", data={"key": K, "action": "owner_forget"}, headers=IP)
auth.forget_owner_devices()                     # (the post itself re-remembers a key holder; void that too)
auth.forget_networks()
assert dev.get("/admin/tools/access", headers=IP).status_code == 404
assert dev.get("/e/gpa/data?auth=1&t=12", headers=IP).get_json()["locked"]
pj = auth.page_js()
assert "lge_o=1" in pj and "IN||OWN" in pj and "lgeMeChk" in pj and "sessionStorage" not in pj
print("OWNER OK")
