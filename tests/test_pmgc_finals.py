"""PMGC 2026 Grand Finals Predict & Win (tracker/pmgcf.py, owner 11 Dec): its own game next to the Gauntlet, 7 required
answers, flags and logos for the 16 teams, lock 11 Dec 5:30 PM IST, banners gone at the lock, a Gauntlet player can play
again, the routes and admin pages for both games. Run: python3 tests/test_pmgc_finals.py"""
import os, sys, tempfile, time
d = tempfile.mkdtemp()
os.environ.update(TRACKER_DB=d + "/t.db", USERS_DB=d + "/u.db", GOOGLE_CLIENT_ID="cid", GOOGLE_CLIENT_SECRET="s",
                  SESSION_SECRET="x" * 40, ADMIN_KEY="k" * 20)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import pmgc, pmgcf, web, eventpage, scenepage
G = pmgcf.G
T = G.TEAM_NAMES
assert len(T) == 16 and len(set(T)) == 16 and len(G.QUESTIONS) == 7 and G.GAME == "pmgc26f" and pmgc.GAME == "pmgc26g"
assert abs(G.DEFAULTS["lock"] - 1796990400) < 1                             # 11 Dec 2026 17:30 IST
assert all(t["logo"] and t["f"] for t in G.teams()) and len({t["f"] for t in G.teams()}) == 11
assert G.QMAP["q4"]["options"][0] == "0" and G.QMAP["q4"]["options"][-1] == "18" and G.PEAKS[0] == "Under 700K"
assert G.peak_bucket(650000) == "Under 700K" and G.peak_bucket(950000) == "900K-1.1M" and G.peak_bucket(1_400_000) == "1.3M+"
G.save(lock=time.time() + 3600)
U1, U2 = {"id": 1, "email": "a@x.com", "name": "Ann"}, {"id": 2, "email": "b@x.com", "name": "Bob"}
A = {"q1": T[0], "q2": [T[0], T[1], T[2]], "q3": "Top 3", "q4": "2", "q5": T[3], "q6": "900K-1.1M", "q7": "Yes"}
pmgc.save(lock=time.time() + 3600)
assert pmgc.submit(U1, "ann", "Ann", {"q1": pmgc.TEAM_NAMES[:6], "q2": pmgc.TEAM_NAMES[0], "q3": "Yes", "q4": pmgc.TEAM_NAMES[1],
                                       "q5": "No", "q6": "550K-650K", "q7": "8", "q8": pmgc.TEAM_NAMES[:3]})["ok"]
assert G.submit(U1, "ann", "Ann", A) == {"ok": True, "edited": False}        # played the Gauntlet: plays again
assert G.submit(U1, "ann", "Ann", {**A, "q3": "4th-8th"})["edited"] is True  # and can change picks until the lock
for bad in ({k: v for k, v in A.items() if k != "q7"}, {**A, "q2": [T[0], T[0], T[1]]}, {**A, "q4": "19"}):
    try:
        G.submit(U2, "bob", "Bob", bad)
        raise AssertionError("must answer everything")
    except G.GameError:
        pass
G.submit(U2, "bob", "Bob", {**A, "q1": T[1], "q2": [T[1], T[0], T[2]], "q5": T[4]})
assert len(pmgc._entries()) == 1 and len(G._entries()) == 2                 # two games, separate entries
# results, scoring, tie on most finishes, crowd after the lock
G.save(lock=time.time() - 1, answers={"q1": T[0], "q2": [T[0], T[1], T[2]], "q3": "4th-8th", "q4": "2", "q5": [T[3], T[4]],
                                       "q6": "900K-1.1M", "q7": "Yes"})
es = {e["handle"]: e for e in G.admin_entries()}
assert es["ann"]["right"] == 7 and es["bob"]["right"] == 5 and es["ann"]["pts"] > es["bob"]["pts"]
b = G.board(time.time() + 10)
assert b["closed"] and b["crowd"]["q2_first"] and b["crowd"]["q1"] and "q2" not in b["crowd"]
# winners of both games on the PMGC event page (owner, 14 Dec), whatever the leaderboard switch; the finals
# leaderboard is switched on once by the minutely loop, and only after every answer is in
assert [r["handle"] for r in G.winners()] == ["ann", "bob"]
pmgc.save(answers={"q1": pmgc.TEAM_NAMES[:6], "q2": pmgc.TEAM_NAMES[0], "q3": "Yes", "q4": [pmgc.TEAM_NAMES[1]], "q5": "No",
                   "q6": "550K-650K", "q7": "8", "q8": pmgc.TEAM_NAMES[:3]})
assert pmgc.winners()[0]["handle"] == "ann"
eventpage._PWCACHE[0] = 0
w = eventpage._winners("pmgc")
assert "PMGC 2026 Grand Finals winners" in w and "PMGC 2026 Gauntlet winners" in w and "@ann" in w and "@bob" in w
assert w.index("Grand Finals") < w.index("Gauntlet") and "/predict/pmgc-gauntlet" in w
assert not G.settings()["show_lb"] and pmgcf.results_on_once() and G.settings()["show_lb"] and not pmgcf.results_on_once()
assert G.board(time.time() + 20)["leaderboard"][0]["handle"] == "ann"
# banners: on until the lock, gone after
G.save(lock=time.time() + 3600)
G._cache.clear()
assert "/predict/pmgc" in eventpage._pmgc_banner("pmgc") and "data-until" in eventpage._pmgc_banner("pmgc")
assert scenepage.pmgc_banner() == ""                                          # hub strap removed (owner, 14 Dec)
G.save(lock=time.time() - 1)
assert eventpage._pmgc_banner("pmgc") == ""
# routes
cl = web.app.test_client()
h = cl.get("/predict/pmgc").data.decode()
assert "Grand Finals" in h and "Gauntlet" not in h and "BASE='/predict/pmgc'" in h and "RQ='q2'" in h
h = cl.get("/predict/pmgc-gauntlet").data.decode()
assert "Gauntlet" in h and "BASE='/predict/pmgc-gauntlet'" in h and "RQ='q8'" in h
j = cl.get("/predict/pmgc/api/state").get_json()
assert len(j["questions"]) == 7 and j["rank_q"] == "q2" and j["teams"][0]["f"] == "/pmgc/flag/in.svg"
assert cl.get("/predict/pmgc-gauntlet/api/state").get_json()["rank_q"] == "q8"
assert cl.post("/predict/pmgc/api/submit", json={"handle": "x", "picks": A}).status_code in (401, 409)
r = cl.get("/pmgc/flag/in.svg")
assert r.status_code == 200 and r.mimetype == "image/svg+xml" and cl.get("/pmgc/flag/xx.svg").status_code == 404
assert cl.get("/pmgc/logo/old-not").status_code == 200 and cl.get("/pmgc/logo/the-mongolz").status_code == 200
k = "k" * 20
p = cl.get(f"/admin/pmgc?key={k}").data.decode()
assert "PMGC 2026 Grand Finals" in p and "Previous winners" in p and "PMGC 2026 Gauntlet" in p and "BMIC 2026" in p
assert "Who wins PMGC 2026?" in p and 'name="q2_0"' in p and 'name="q5" value=' in p          # tie boxes for finishes
assert "PMGC 2026 Gauntlet: Predict" in cl.get(f"/admin/pmgc-gauntlet?key={k}").data.decode()
r = cl.post("/admin/pmgc/act", data={"key": k, "action": "settings", "lock": "2026-12-11T17:30", "prize": "UC"})
assert r.status_code == 302 and abs(G.settings()["lock"] - 1796990400) < 1 and pmgc.settings()["prize"] != "UC"
assert "ann" in cl.get(f"/admin/pmgc.csv?key={k}").data.decode()
from tracker import adminpage
ov = adminpage.overview({}, {}, None, k)
assert "PMGC 2026 Grand Finals" in ov and "Who wins PMGC 2026?" in ov
print("PMGC FINALS OK")
