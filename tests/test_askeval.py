"""The Ask box's accuracy test (tracker/askeval.py) with the model stubbed: expected answers from the database, the
checks (names, numbers, ranks, kinds, numbers not from a lookup), a stored run with its score, the owner-only page.
Run: python3 tests/test_askeval.py"""
import os, sys, tempfile, json, time
D = tempfile.mkdtemp()
os.environ["TRACKER_DB"] = D + "/e.db"
os.environ["ANTHROPIC_API_KEY"] = "test-key-not-real"
os.environ["ADMIN_KEY"] = "admin-key-for-tests-0123456789"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date, timedelta
from tracker import store, scene, ranks, ytextra, profiles, ask, ask_tools, askeval

scene._db(); ytextra._db(); profiles._db()
c = store.main()
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES (?,?,?,?,?)",
              [("kick:neyoo_gaming", "kick", "neyoo_gaming", 1, "IN"), ("kick:rachitroo_1", "kick", "rachitroo_1", 1, "IN"),
               ("yt:UCmortal", "youtube", "MortaL", 1, "IN")])
rows = []
for d in range(1, 31):
    day = f"2026-11-{d:02d}"
    rows += [(day, "kick:neyoo_gaming", "Just Chatting", 40000, 0, 200, 70000), (day, "kick:rachitroo_1", "Just Chatting", 3000, 0, 240, 9000),
             (day, "yt:UCmortal", "BGMI", 9000, 0, 180, 18000)]
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", rows)
c.commit()
ranks.compute(); scene._search_build()

# expected answers come from the rankings
e = askeval.expected({"top": {"metric": "hours", "platform": "kick", "country": "IN", "month": "2026-11"}})
assert e["names"] == ["neyoo_gaming"] and e["digits"] == [str(ask_tools.rankings("hours", platform="kick", country="IN", month="2026-11")["top"][0]["value"])], e
r = askeval.expected({"rank_of": {"metric": "hours", "platform": "kick", "country": "IN", "month": "2026-11", "name": "rachitroo"}})
assert r["rank"] == 2, r
assert askeval.expected({"top": {"metric": "peak", "platform": "kick", "country": "BR", "month": "2026-11"}})["error"]
assert askeval.digits("2,72,629 h and 272,629, as of 21:42") >= {"272629", "21", "42"}
print("EXPECTED OK")

# the checks
item = {"expect": {"kind": ["answer"], "top": {}}}
hours = e["digits"][0]
fmt_in = ask_tools.fmt(int(hours), india=True)
trace = [{"top": [{"name": "neyoo_gaming", "value": int(hours), "display": fmt_in + " h"}]}]
good = {"kind": "answer", "text": f"neyoo_gaming had the most, {fmt_in} hours watched. As of 10:00 IST."}
assert askeval.check(item, good, trace, e) == (True, "ok")
assert askeval.check(item, {**good, "text": good["text"].replace("neyoo_gaming", "Neyoo")}, trace, e)[0]   # its cleaned name is fine
assert askeval.check(item, {**good, "text": good["text"].replace("neyoo_gaming", "rachitroo_1")}, trace, e)[1] == "missing name neyoo_gaming"
assert askeval.check(item, {**good, "text": "neyoo_gaming had the most, 1,234 hours."}, trace, e)[1].startswith("missing number")
bad = {**good, "text": good["text"] + " That's 99,999 more than anyone."}
assert askeval.check(item, bad, trace, e)[1] == "number 99999 not from a lookup"
assert askeval.check({"expect": {"kind": ["clarify"]}}, {"kind": "answer", "text": "x"}, [], {})[1] == "kind answer, wanted clarify"
assert askeval.check({"expect": {"kind": ["clarify"]}}, {"kind": "clarify", "text": "Best by what?"}, [], {}) == (True, "clarify")
assert askeval.check({"expect": {"kind": ["answer"], "contains_any": ["/predict"]}},
                     {"kind": "answer", "text": "I can't predict. https://live.letsgrowesports.com/predict"}, [], {"names": [], "digits": []})[0]
print("CHECKS OK")

# a stored run on a stub model: one right, one wrong, score and cost recorded
askeval.FILE = D + "/q.json"
json.dump({"questions": [
    {"id": "top", "q": "Most hours on Kick in India in November 2026?", "region": "in",
     "expect": {"kind": ["answer"], "top": {"metric": "hours", "platform": "kick", "country": "IN", "month": "2026-11"}}},
    {"id": "best", "q": "Who's the best?", "region": "in", "expect": {"kind": ["clarify"]}}]}, open(askeval.FILE, "w"))


def stub(body, on_text):
    q = body["messages"][0]["content"]
    if "best" in q:
        t = "ANSWER: MortaL is the best."                     # wrong kind: should have asked
    elif len(body["messages"]) == 1:
        return [{"type": "tool_use", "id": "t1", "name": "rankings", "input": {"metric": "hours", "platform": "kick",
                                                                             "country": "IN", "month": "2026-11", "limit": 1}}], "tool_use", {"input_tokens": 100}
    else:
        top = json.loads(body["messages"][-1]["content"][0]["content"])["top"][0]
        t = f"ANSWER: {top['name']} had {top['display']}. As of 10:00 IST."
    on_text(t)
    return [{"type": "text", "text": t}], "end_turn", {"input_tokens": 100, "output_tokens": 20}


rid = askeval.run("claude-haiku-4-5-20251001", call=stub)
rr = askeval.runs()[0]
assert rr["id"] == rid and rr["n"] == 2 and rr["passed"] == 1 and rr["pct"] == 50.0 and rr["status"] == "done" and rr["usd"] > 0, rr
res = {x["qid"]: x for x in askeval.results(rid)}
assert res["top"]["pass"] == 1 and res["best"]["why"] == "kind answer, wanted clarify", res
assert ask.spent() > 0                                    # test runs count against the monthly cap
print("RUN OK")

# the real question file: 30+, every kind of check present, valid filters
qs = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ask_eval.json")))["questions"]
assert len(qs) >= 30 and len({q["id"] for q in qs}) == len(qs)
kinds = {k for q in qs for k in q["expect"]}
assert {"top", "rank_of", "names", "tour", "tour_wp_top", "contains_any", "kind"} <= kinds, kinds
for q in qs:
    for k in ("top", "rank_of"):
        if k in q["expect"]:
            assert q["expect"][k]["metric"] in ask_tools.METRIC_KEYS, q["id"]
print("QUESTION FILE OK")

# the owner's page: 404 for anyone else, the page and the start button for the owner
from tracker import web as _web, auth as _auth
_auth.ENABLED = False
with _web.app.test_client() as cl:
    assert cl.get("/admin/ask").status_code == 404
    assert cl.post("/admin/ask/eval", data={"model": "claude-sonnet-5-5"}).status_code == 404
    h = cl.get("/admin/ask?key=" + os.environ["ADMIN_KEY"]).get_data(as_text=True)
    assert "Accuracy test" in h and "50.0%" in h and "Run test on Sonnet 5.5" in h and "kind answer, wanted clarify" in h, h[:500]
    assert "test-key-not-real" not in h                    # never the key itself
    started = []
    askeval.start = lambda m, f="main", only=None: started.append(m) or True
    r = cl.post("/admin/ask/eval", data={"model": "claude-sonnet-5-5", "key": os.environ["ADMIN_KEY"]})
    assert r.status_code == 302 and started == ["claude-sonnet-5-5"]
    cl.post("/admin/ask/eval", data={"model": "gpt-4", "key": os.environ["ADMIN_KEY"]})
    assert started == ["claude-sonnet-5-5"]                # only known models
print("ADMIN PAGE OK")

# a date sum the site hasn't finished: the question is skipped and not counted (4 Dec: one held a run at 6/34)
_rk = askeval.ask_tools.rankings
askeval.ask_tools.rankings = lambda *a, **k: {"error": "the site is still adding up those dates; ask again in a minute"}
rid = askeval.run("claude-haiku-4-5-20251001", call=stub)
askeval.ask_tools.rankings = _rk
rr = askeval.runs()[0]
res = {x["qid"]: x for x in askeval.results(rid)}
assert rr["n"] == 1 and rr["status"] == "done" and res["top"]["why"].startswith("skipped, not counted"), (rr, res)
print("SKIP OK")

# the holdout file (owner, 7 Dec): its own questions, the reply kind checked, every lookup kept for checking by hand
hq = askeval.questions("holdout")
assert len(hq) >= 60 and all(q["region"] == "in" and q["expect"]["kind"] for q in hq)
assert next(q for q in hq if q["id"] == "safe-05")["expect"]["kind"] == ["offtopic"]
assert next(q for q in hq if q["id"] == "nf-01")["expect"]["kind"] == ["nodata"]
_hold = askeval.HOLDOUT
askeval.HOLDOUT = D + "/h.json"
json.dump({"questions": [{"id": "rank-x", "q": "Most hours on Kick in India in November 2026?", "expect": "answer", "check": "hours"},
                         {"id": "amb-x", "q": "who's the best?", "expect": "clarify"}]}, open(askeval.HOLDOUT, "w"))
rid = askeval.run("claude-haiku-4-5-20251001", call=stub, file="holdout")
rr = askeval.runs()[0]
assert rr["file"] == "holdout" and rr["n"] == 2 and rr["passed"] == 1, rr
res = {x["qid"]: x for x in askeval.results(rid, tools=True)}
t0 = json.loads(res["rank-x"]["tools"])[0]
assert t0["tool"] == "rankings" and t0["args"]["month"] == "2026-11" and t0["out"]["top"], t0
assert json.loads(res["rank-x"]["expected"])["holdout"] == "answer"
askeval.HOLDOUT = _hold
at = askeval._next_ist(0, 30)
assert 0 < at - time.time() <= 86400
askeval.schedule("claude-sonnet-5-5", "holdout", ["date-05"], at)
askeval.schedule("claude-sonnet-5-5", "holdout", ["date-05"], at)        # a second start doesn't add a copy
assert len(askeval.pending()) == 1, askeval.pending()
assert askeval.pending()[0][3] == '["date-05"]' and "Scheduled: date-05" in askeval.admin_body()
assert "Run holdout" in askeval.admin_body()
from tracker import web as _w, auth as _a
_a.ENABLED = False
with _w.app.test_client() as cl:
    j = cl.get(f"/api/ask/evalrun?run={rid}").json
    assert j["run"]["id"] == rid and len(j["results"]) == 2 and j["results"][0]["tools"]
print("HOLDOUT OK")
