"""Connecting the owner's Twitch account from a page (owner, 29 Nov: "its not working wdym? just run this"): Twitch's
device code, no callback URL to register. Run: python3 tests/test_twitch_connect.py"""
import os, sys, tempfile, json, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/t.db"
os.environ["ADMIN_KEY"] = "k" * 20
os.environ.setdefault("TWITCH_CLIENT_ID", "cid"); os.environ.setdefault("TWITCH_CLIENT_SECRET", "sec")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, web, platforms, profiles, moments
profiles._db()
platforms._keys = lambda p: ("cid", "sec") if p == "twitch" else ()
calls = []
class R:
    def __init__(self, code, j): self.status_code, self._j, self.headers, self.text = code, j, {"content-type": "application/json"}, json.dumps(j)
    def json(self): return self._j
state = {"approved": False}
def post(url, data=None, **k):
    calls.append((url, dict(data or {})))
    if url.endswith("/oauth2/device"):
        return R(200, {"device_code": "DEV1", "user_code": "ABCD1234", "verification_uri": "https://www.twitch.tv/activate?public=true&device-code=ABCD1234", "expires_in": 1800, "interval": 1})
    if url.endswith("/oauth2/token"):
        return R(200, {"access_token": "AT", "refresh_token": "RT", "expires_in": 3600}) if state["approved"] else R(400, {"message": "authorization_pending"})
    raise AssertionError(url)
platforms._http.post = post
platforms._http.get = lambda url, **k: R(200, {"login": "naveen", "user_id": "1"})
c = store.main(); c.execute("INSERT INTO ch_profile (sid, bio, links, checked, followers, gone) VALUES ('twitch:x','','{}',?,NULL,0)", (int(time.time()),)); c.commit()
cl = web.app.test_client()
K = "?key=" + "k" * 20
assert cl.get("/admin/twitch-connect").status_code == 404                 # owner only
h = cl.get("/admin/twitch-connect" + K).get_data(as_text=True)
assert "ABCD1234" in h and "twitch.tv/activate?public=true&amp;device-code=ABCD1234" in h and "Open Twitch" in h, h
assert calls[0][1] == {"client_id": "cid", "scopes": "clips:edit"}
h2 = cl.get("/admin/twitch-connect" + K).get_data(as_text=True)            # the page refreshing keeps the same code
assert "ABCD1234" in h2 and sum(1 for u, _ in calls if u.endswith("/device")) == 1
state["approved"] = True
for _ in range(40):
    if web._TWDEV.get("status") == "connected":
        break
    time.sleep(0.2)
assert web._TWDEV["status"] == "connected" and web._TWDEV["login"] == "naveen"
saved = store.kv_get("twitch_user")
assert json.loads(saved)["refresh"] == "RT" and platforms._tok["twitch_user"][0] == "AT"
assert platforms.twitch_user_token() == "AT" and moments._user()["refresh"] == "RT"
assert c.execute("SELECT checked FROM ch_profile WHERE sid='twitch:x'").fetchone()[0] == 0   # followers read next run
tok = [d for u, d in calls if u.endswith("/token")][-1]
assert tok["device_code"] == "DEV1" and tok["grant_type"].endswith("device_code") and tok["client_secret"] == "sec"
h3 = cl.get("/admin/twitch-connect" + K).get_data(as_text=True); assert "Twitch is connected" in h3 and "naveen" in h3, h3
# the old callback address opened by hand goes to the connect page
r = cl.get("/admin/twitch-callback")
assert r.status_code == 302 and r.headers["Location"].endswith("/admin/twitch-connect")
# a login saved by track.py twitch-login (an object, not JSON text) is read too
store.kv_set("twitch_user", {"refresh": "R2", "login": "cli"}); platforms._tok.pop("twitch_user", None)
assert moments._user()["refresh"] == "R2"
print("TWITCH CONNECT OK")
