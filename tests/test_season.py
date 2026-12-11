"""Predict & Win season (owner, 11 Dec): referral links on the Grand Finals (+10 per verified new friend, cap 10,
pending until confirmed, same-network flagged), and one season table across events scaled to 1,000 each.
Run: python3 tests/test_season.py"""
import os, sys, tempfile, time
d = tempfile.mkdtemp()
os.environ.update(TRACKER_DB=d + "/t.db", USERS_DB=d + "/u.db", GOOGLE_CLIENT_ID="cid", GOOGLE_CLIENT_SECRET="s",
                  SESSION_SECRET="x" * 40, ADMIN_KEY="k" * 20)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import pmgc, pmgcf, season, web
G, T = pmgcf.G, pmgcf.G.TEAM_NAMES
TG = pmgc.TEAM_NAMES
G.save(lock=time.time() + 3600)
pmgc.save(lock=time.time() + 3600)
A = {"q1": T[0], "q2": [T[0], T[1], T[2]], "q3": "Top 3", "q4": "2", "q5": T[3], "q6": "900K-1.1M", "q7": "Yes"}
GA = {"q1": TG[:6], "q2": TG[0], "q3": "Yes", "q4": TG[1], "q5": "No", "q6": "550K-650K", "q7": "8", "q8": TG[:3]}
U = lambda i: {"id": i, "email": f"u{i}@x.com", "name": f"U{i}"}
pmgc.submit(U(3), "old3", "Old", GA)                                         # played the Gauntlet
pmgc.submit(U(1), "ann", "Ann", GA)
G.submit(U(1), "ann", "Ann", A, ip="1.1.1.1")                                 # the referrer
G.submit(U(2), "bob", "Bob", A, ip="2.2.2.2", ref="ann")                      # counts
G.submit(U(2), "bob", "Bob", {**A, "q7": "No"}, ip="2.2.2.2", ref="zed")      # an edit doesn't change who sent him
G.submit(U(3), "old3", "Old", A, ip="3.3.3.3", ref="ann")                     # played an earlier event
G.submit(U(4), "dan", "Dan", A, ip="1.1.1.1", ref="ann")                      # same network: flagged, still counts
G.submit(U(5), "eve", "Eve", A, ip="5.5.5.5", ref="ghost")                    # referrer never played
G.submit(U(6), "fay", "Fay", A, ip="6.6.6.6", ref="FAY")                      # own link
season._cache.clear()
r = season.referrals()
ann = {x["handle"]: x for x in r["ann"]}
assert ann["bob"]["ok"] and not ann["bob"]["flag"] and ann["bob"]["status"] == "pending"
assert not ann["old3"]["ok"] and "earlier" in ann["old3"]["why"]
assert ann["dan"]["ok"] and ann["dan"]["flag"]
assert r["ghost"][0]["why"] == "referrer has no entry" and "fay" not in r      # own handle is never stored
c = season.ref_counts("ann")
assert c == {"joined": 3, "counting": 2, "confirmed": 0, "cap": 10, "per": 10}, c
st = G.state(U(1))
assert st["me"]["refs"]["counting"] == 2
# confirm: 'all valid, unflagged' confirms bob only; dan by hand
season.confirm_valid("pmgc26f", "ann")
season._cache.clear()
assert {x["handle"]: x["status"] for x in season.referrals()["ann"]} == {"bob": "confirmed", "old3": "pending", "dan": "pending"}
season.set_ref("pmgc26f", 4, "confirmed")
# the season: Gauntlet scored, finals scored; ann gets +20
pmgc.save(lock=time.time() - 1, answers={"q1": TG[:6], "q2": TG[0], "q3": "Yes", "q4": [TG[1]], "q5": "No", "q6": "550K-650K", "q7": "8", "q8": TG[:3]})
G.save(lock=time.time() - 1, answers={"q1": T[0], "q2": [T[0], T[1], T[2]], "q3": "Top 3", "q4": "2", "q5": [T[3]], "q6": "900K-1.1M", "q7": "Yes"})
season._cache.clear()
t = season.table()
rows = {x["handle"]: x for x in t["rows"]}
assert rows["ann"]["events"] == {"gauntlet": 1000, "finals": 1000} and rows["ann"]["ref"] == 20 and rows["ann"]["pts"] == 2020
assert rows["ann"]["rank"] == 1 and "Called the champion" in rows["ann"]["badges"]
assert rows["bob"]["events"]["finals"] < 1000 and rows["bob"]["played"] == 1
assert season.rank_of("ann")["rank"] == 1 and season.public("ann")["me"]["rank"] == 1
# pages and admin
cl = web.app.test_client()
assert b"Season" in cl.get("/predict/season").data
j = cl.get("/predict/season/api/state").get_json()
assert j["top"][0]["handle"] == "ann" and j["signed"] is False and "email" not in str(j)
k = "k" * 20
p = cl.get(f"/admin/pmgc?key={k}").data.decode()
assert "Referrals" in p and "@ann" in p and "same network" in p
assert "Handles not merged" in cl.get(f"/admin/season?key={k}").data.decode()
cl.post("/admin/pmgc/act", data={"key": k, "action": "ref_reject", "uid": "4"})
season._cache.clear()
assert season.ref_counts("ann")["counting"] == 1
h = cl.get("/predict/pmgc").data.decode()
assert "pg_ref" in h and "refBox" in h
print("SEASON OK")
