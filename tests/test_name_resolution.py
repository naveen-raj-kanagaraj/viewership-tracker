"""Which channel a typed name means (owner, 4 Dec): name match is the gate, then subscribers, activity, hours watched;
clear winners picked without asking, otherwise the person picks; picks teach aliases; collisions for the owner.
Cases in tests/name_resolution.json must all pass. Run: python3 tests/test_name_resolution.py"""
import os, sys, tempfile, json, time
D = tempfile.mkdtemp()
os.environ["TRACKER_DB"] = D + "/n.db"
os.environ["ASK_DB"] = D + "/ask.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import timedelta
from tracker import store, scene, ranks, ytextra, profiles, ask, askeval, ask_tools as A
ask.DB_PATH = D + "/ask.db"

scene._db(); ytextra._db(); profiles._db()
c = store.main()
T = A.ist_now().date()
day = lambda n: (T - timedelta(days=n)).strftime("%Y-%m-%d")
F = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "name_resolution.json")))
now = time.time()
for ch in F["channels"]:
    plat = "youtube" if ch["sid"].startswith("yt:") else ch["sid"].split(":")[0]
    last = now - ch["last_days"] * 86400 if ch.get("last_days") is not None else None
    c.execute("INSERT INTO sc_channels (sid, platform, name, url, logo, last_live, india, country) VALUES (?,?,?,?,?,?,1,'IN')",
              (ch["sid"], plat, ch["name"], ch.get("url", ""), "", last))
    c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (day(min(ch.get("last_days") or 0, 300)), ch["sid"], ch.get("game", "BGMI"), 500, 0, 60, 500))
    c.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (day(1), ch["sid"], ch["subs"], 1000, None, 0))
    if ch.get("upload_days") is not None:
        c.execute("INSERT INTO yt_videos (vid, sid, ts, title) VALUES (?,?,?,?)", ("v" + ch["sid"], ch["sid"], int(now - ch["upload_days"] * 86400), "x"))
c.commit()
ranks.compute()
scene._search_build()
A._uploads_now()
assert ranks._R["rows"]["yt:UCghost"]["size"] == 5000000

bad = []
for k in F["cases"]:
    r = A.resolve(k["typed"], k.get("platform", ""))
    got_sid = (r["pick"] or {}).get("sid")
    ch = [x["sid"] for x in r["choices"]]
    ok = r["how"] == k["how"]
    if ok and "sid" in k:
        ok = got_sid == k["sid"]
    if ok and "first" in k:
        ok = bool(ch) and ch[0] == k["first"]
    if ok and "has" in k:
        ok = all(s in ch for s in k["has"])
    if ok and "not" in k:
        ok = not any(s in ch or s == got_sid for s in k["not"])
    if not ok:
        bad.append((k["typed"], k, r["how"], got_sid, ch))
for b in bad:
    print("MISS", b)
print(f"CASES {len(F['cases']) - len(bad)}/{len(F['cases'])}")
assert not bad
print("CASES OK")

# the lookup the model calls: one channel, or the choices for the person
assert A.find_channel("mortal")["matches"][0]["sid"] == "yt:UCmortal" and "choices" not in A.find_channel("mortal")
f = A.find_channel("regal")
assert f["choices"][0]["subs_text"] == "2.5M" and f["choices"][0]["seen"].startswith("active") and len(f["matches"]) == 2, f
assert A._compact(7200000) == "7.2M" and A._compact(410000) == "410K" and A._compact(950) == "950"
print("FIND OK")

# thresholds from ask.json without a restart
ask.switch = lambda: {"pick_ratio": 1.5}
assert A.resolve("regal")["how"] == "auto"                # 2.5M vs 0.8M is 3x: picked at 1.5x
ask.switch = lambda: {"min_subs": 100}
assert A.resolve("tiny")["pick"]["sid"] == "kick:tinytom"
ask.switch = lambda: {}
print("SETTINGS OK")

# the Ask flow: not sure -> choices, no more model calls, not counted; the tap asks again with the pick
calls = []
def stub(body, on_text):
    calls.append(1)
    if len(body["messages"]) == 1:
        return [{"type": "tool_use", "id": "t1", "name": "find_channel", "input": {"name": "regal"}}], "tool_use", {"input_tokens": 50}
    out = json.loads(body["messages"][-1]["content"][0]["content"])
    t = f"ANSWER: {out['matches'][0]['name']} it is."
    on_text(t)
    return [{"type": "text", "text": t}], "end_turn", {"input_tokens": 50, "output_tokens": 5}
ask.key = lambda: "k"
ask.enabled = lambda: True
ask.allowed = lambda who: True
who = lambda u: {"uid": u, "ids": [u], "kind": "user", "limit": 4, "admin": False, "iph": ""}
ev = []
r = ask.ask("how big is regal", "in", [], who("u:1"), lambda e, d: ev.append(e), call=stub)
assert r["kind"] == "clarify" and [x["sid"] for x in r["choices"]][:2] == ["yt:UCrega", "yt:UCregal"] and not r["counted"], r
assert len(calls) == 1 and ask.used(["u:1"]) == 0
r = ask.ask("how big is regal", "in", [], who("u:1"), lambda e, d: None, call=stub, pick={"typed": "regal", "sid": "yt:UCregal"})
assert r["kind"] == "answer" and r["text"] == "Regal it is." and r["counted"], r
assert ask.used(["u:1"]) == 1
print("ASK FLOW OK")

# learning: 5 picks in a row for the same channel, from 3+ people -> an alias
for i, u in enumerate(["u:2", "u:2", "u:3", "u:4"]):
    assert not ask.record_pick(u, "Regal", "yt:UCregal") or i == 3
assert ask.aliases().get("regal") == "yt:UCregal", ask.aliases()      # u:1's tap above + these 4: 5 picks, 4 people
assert A.resolve("regal")["how"] == "alias" and A.resolve("regal")["pick"]["sid"] == "yt:UCregal"
ask.set_alias("regal", "yt:UCrega", "owner")                 # the owner's choice wins and learning can't undo it
for u in ("u:5", "u:6", "u:7", "u:8", "u:9"):
    ask.record_pick(u, "regal", "yt:UCregal")
assert A.resolve("regal")["pick"]["sid"] == "yt:UCrega"
for u in ("u:1",) * 5:                                       # one person tapping 5 times teaches nothing
    ask.record_pick(u, "ghostx", "kick:ghost_live")
assert "ghostx" not in ask.aliases()
print("LEARNING OK")

# collisions: 2+ channels with 1M+ and the same name, nobody picked yet
c.executemany("INSERT INTO sc_channels (sid, platform, name, india, country, last_live) VALUES (?,?,?,1,'IN',?)",
              [("yt:UCblaze", "youtube", "Blaze", now), ("yt:UCblaze2", "youtube", "Blaze Gaming", now), ("twitch:blaze", "twitch", "blaze", now)])
c.executemany("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", [(day(1), "yt:UCblaze", "BGMI", 900, 0, 60, 900), (day(1), "yt:UCblaze2", "BGMI", 900, 0, 60, 900), (day(1), "twitch:blaze", "BGMI", 900, 0, 60, 900)])
c.executemany("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", [(day(1), "yt:UCblaze", 2000000, 1, None, 0), (day(1), "yt:UCblaze2", 1500000, 1, None, 0), (day(1), "twitch:blaze", 1200000, 1, None, 0)])
c.commit()
ranks.compute()
cs = {o["typed"]: o for o in askeval.collisions()}
assert "blaze" in cs and [x["sid"] for x in cs["blaze"]["channels"]] == ["yt:UCblaze", "yt:UCblaze2", "twitch:blaze"], cs
assert "regal" not in cs and "spike" not in cs              # set already / one creator on two platforms
for sid_, nm in (("yt:UCsak", "Sakshi TV"), ("yt:UCsaklive", "Sakshi TV Live"), ("yt:UCtv1", "TV"), ("yt:UCtv2", "T.V.")):
    c.execute("INSERT INTO sc_channels (sid, platform, name, india, country, last_live) VALUES (?,?,?,1,'IN',?)", (sid_, "youtube", nm, now))
    c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (day(1), sid_, "News", 900, 0, 600 if "Live" in nm else 30, 9000 if "Live" in nm else 200))
    c.execute("INSERT OR REPLACE INTO sc_chstats VALUES (?,?,?,?,?,?)", (day(1), sid_, 4800000 if nm == "Sakshi TV" else 3300000, 1, None, 0))
c.commit()
ranks.compute()
cs = {o["typed"] for o in askeval.collisions()}
assert "blaze" in cs and "sakshitv" not in cs and "sakshi" not in cs and "tv" not in cs, cs   # main + live pair; a common word
scene._search_build()
assert A.resolve("Sakshi TV")["pick"]["sid"] == "yt:UCsak"                       # subscribers: the main channel
assert A.resolve("Sakshi TV", about="live")["pick"]["sid"] == "yt:UCsaklive"     # viewers: the one that goes live
ask.set_alias("blaze", "yt:UCblaze", "owner")
assert "blaze" not in {o["typed"] for o in askeval.collisions()}
print("COLLISIONS OK")

# the owner's count of how names resolve
scene._search_build()
nc = askeval.name_check(per=50)
tot = sum(nc["res"]["full"].values())
assert nc["n"] >= 15 and tot == nc["n"] and nc["res"]["full"].get("auto, this channel", 0) >= 8, nc
askeval._NC["res"] = nc
html = askeval.names_card()
assert "Collisions" in html and "Check names" in html and "auto, this channel" in html
print("NAME CHECK OK")
