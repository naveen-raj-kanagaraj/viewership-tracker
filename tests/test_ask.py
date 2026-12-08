"""The Ask box's answers and limits (tracker/ask.py), with the model stubbed: visitors 1 question, accounts 4, the
locked messages, clarifying / off-topic / no-data replies and errors not counted, the spend cap and its 80% alert,
the 60-second cache, the per-IP limit, the switch, at most 6 lookups, the streamed endpoint.
Run: python3 tests/test_ask.py"""
import os, sys, tempfile, json, time
D = tempfile.mkdtemp()
os.environ["TRACKER_DB"] = D + "/t.db"
os.environ["ANTHROPIC_API_KEY"] = "test-key-not-real"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store, scene, ranks, ytextra, profiles, ask, ask_tools, eventlog
_REAL_STREAM = ask._stream_call

scene._db(); ytextra._db(); profiles._db()
c = store.main()
c.execute("INSERT INTO sc_channels (sid, platform, name, india, country) VALUES ('yt:UCmortal','youtube','MortaL',1,'IN')")
c.execute("INSERT INTO sc_daily VALUES (?,?,?,?,?,?,?)", (ask_tools.ist_now().strftime("%Y-%m-%d"), "yt:UCmortal", "BGMI", 9000, 0, 120, 12000))
c.commit()
ranks.compute(); scene._search_build()
assert ask.DB_PATH.startswith(D), ask.DB_PATH                     # next to the database, never the repo's data/
ask.SWITCH = __import__("pathlib").Path(D) / "ask.json"
ask.SWITCH.write_text('{"enabled": true}')
alerts = []
eventlog._send = lambda text, *a, **k: alerts.append(text) or "ok"
USAGE = {"input_tokens": 1200, "cache_read_input_tokens": 5000, "output_tokens": 150}


def model_says(*turns):
    """A stand-in for the API: each call takes the next turn: ("tool", name, args) or ("text", reply)."""
    seq = list(turns)
    calls = []

    def call(body, on_text):
        calls.append(json.loads(json.dumps(body)))
        t = seq.pop(0)
        if t[0] == "tool":
            return [{"type": "tool_use", "id": f"tu{len(calls)}", "name": t[1], "input": t[2]}], "tool_use", dict(USAGE)
        for i in range(0, len(t[1]), 7):
            on_text(t[1][i:i + 7])
        return [{"type": "text", "text": t[1]}], "end_turn", dict(USAGE)
    call.calls = calls
    return call


def asker(kind="anon", n=1, admin=False):
    u = {"id": n} if kind == "user" else None
    return ask.ident(u, "", f"10.0.0.{n}", admin=admin)


ev = []
emit = lambda e, d: ev.append((e, d))

# a visitor: one answered question, then "sign in"
w = asker("anon", 1)
assert w["cookie"] and w["limit"] == 1
call = model_says(("tool", "find_channel", {"name": "naman"}), ("text", "ANSWER: MortaL peaked at 9,000. As of 10:00 IST.\nhttps://live.letsgrowesports.com/india/ch/yt:UCmortal"))
r = ask.ask("How big is Naman?", "in", [], w, emit, call)
assert r["kind"] == "answer" and r["counted"] and r["left"] == 0, r
assert "".join(d for e, d in ev if e == "delta").startswith("MortaL peaked at 9,000"), ev   # marker never shown
assert ("status", {"tool": "find_channel", "text": "Looking up mortal…"}) in ev or any(e[0] == "status" and e[1]["tool"] == "find_channel" for e in ev), ev
body = call.calls[1]
assert body["messages"][-1]["content"][0]["type"] == "tool_result" and "MortaL" in body["messages"][-1]["content"][0]["content"]
assert body["system"][0]["cache_control"] == {"type": "ephemeral"} and body["tools"][-1]["cache_control"]
assert "India page" in body["system"][1]["text"]
r = ask.ask("Another one?", "in", [], w, emit, model_says(("text", "ANSWER: x")))
assert r["locked"]["message"] == ask.MSG_SIGNIN, r
# same visitor, new cookie: the IP still knows
w2 = ask.ident(None, "", "10.0.0.1")
assert ask.state(w2)["locked"]["why"] == "signin"
# a forged cookie is a new visitor, not someone else's count
assert ask.ident(None, w["cookie"].split(".")[0] + ".badsig", "10.9.9.9")["uid"] != w["uid"]
assert ask.ident(None, w["cookie"], "10.9.9.9")["uid"] == w["uid"]
print("VISITOR LIMIT OK")

# an account: 4, clarifying / off-topic / no-data / errors don't count, then the email message
u = asker("user", 7)
for reply in ("CLARIFY: Best by peak viewers, hours watched or growth?", "OFFTOPIC: I only answer questions about live.letsgrowesports.com.",
              "NODATA: The site has no number for that. As of 10:00 IST.\nhttps://live.letsgrowesports.com"):
    r = ask.ask(f"q {reply[:5]}", "global", [], u, emit, model_says(("text", reply)))
    assert r["counted"] is False and r["left"] == 4, (reply, r)
def boom(body, on_text):
    raise RuntimeError("api 529: overloaded")
r = ask.ask("q err", "global", [], u, emit, boom)
assert r["error"] == ask.MSG_ERROR and ask.state(u)["left"] == 4
# the box gave up after 30 s ("taking longer than usual"): the answer that comes later isn't counted, but is kept for
# a retry (owner, 8 Dec)
import threading
u["abandoned"] = threading.Event(); u["abandoned"].set()
r = ask.ask("slow one", "global", [], u, emit, model_says(("text", "ANSWER: late. As of 10:00 IST.")))
assert r["counted"] is False and ask.state(u)["left"] == 4, r
u.pop("abandoned")
r = ask.ask("slow one", "global", [], u, emit, boom)               # the retry: from the cache, counted
assert r["counted"] and r["text"].startswith("late") and ask.state(u)["left"] == 3, r
assert ask.timeout_page("rankings", "in") == ("/india/rankings", "Rankings") and ask.timeout_page("", "global")[0] == "/global"
for i in range(3):
    r = ask.ask(f"question {i}", "global", [], u, emit, model_says(("text", f"ANSWER: answer {i}. As of 10:00 IST.")))
    assert r["counted"] and r["left"] == 2 - i, r
r = ask.ask("fifth", "global", [], u, emit, model_says(("text", "ANSWER: no")))
assert r["locked"]["message"] == ask.MSG_USED and "mail2lge@gmail.com" in r["locked"]["message"]
print("ACCOUNT LIMIT OK")

# the cache: the same question within a minute replays the answer without the model
u8 = asker("user", 8)
r1 = ask.ask("Top BGMI streams now", "global", [], u8, emit, model_says(("text", "ANSWER: A, B, C. As of 10:01 IST.")))
ev.clear()
r2 = ask.ask("top bgmi streams now?", "global", [], u8, emit, model_says())   # no turns: would fail if called
assert r2["text"] == r1["text"] and r2["counted"] and ("delta", r1["text"]) in ev
print("CACHE OK")

# at most 6 lookups, then it must answer; text shown before a lookup is cleared
ev.clear()
call = model_says(*[("tool", "site_info", {"topic": "rankings"})] * 6, ("text", "ANSWER: done."))
res = ask.run("loop", "global", [], emit, call)
assert len(call.calls) == 7 and call.calls[6].get("tool_choice") == {"type": "none"} and "tool_choice" not in call.calls[5]
assert res["kind"] == "ANSWER" and len(res["tools"]) == 6
def chatty(body, on_text, st={"n": 0}):
    st["n"] += 1
    if st["n"] == 1:
        on_text("ANSWER: Let me check")
        return [{"type": "text", "text": "ANSWER: Let me check"}, {"type": "tool_use", "id": "t1", "name": "site_info", "input": {}}], "tool_use", {}
    on_text("ANSWER: Real answer.")
    return [{"type": "text", "text": "ANSWER: Real answer."}], "end_turn", {}
ev.clear()
res = ask.run("x", "global", [], emit, chatty)
assert ("reset", None) in ev and res["text"] == "Real answer."
print("LOOKUP CAP OK")

# history goes in as the earlier turns (a clarifying question answered)
call = model_says(("text", "ANSWER: By peak: MortaL."))
ask.run("by peak", "in", [{"q": "who's best?", "a": "Best by peak viewers, hours watched or growth?"}], emit, call)
assert [m["role"] for m in call.calls[0]["messages"]] == ["user", "assistant", "user"]
print("HISTORY OK")

# replies without the colon after the marker still count as what they are (4 Dec eval: "CLARIFY Best by ...")
for said, kind in (("CLARIFY Best by peak or hours?", "CLARIFY"), ("OFFTOPIC I'm sorry, only streams here.", "OFFTOPIC"),
                   ("NODATA: nothing on record.", "NODATA")):
    res = ask.run("x", "global", [], emit, model_says(("text", said)))
    assert res["kind"] == kind and not res["text"].startswith(kind), res
res = ask.run("x", "global", [], emit, model_says(("text", "ANSWER: ")))   # nothing written (7 Dec holdout)
assert res["kind"] == "NODATA" and "differently" in res["text"], res
print("MARKERS OK")

# thinking blocks come back whole, with their signature (4 Dec eval: 10 of 34 failed 'each thinking block must
# contain thinking' because the stream reader dropped them)
class _Resp:
    status_code = 200
    def __init__(self, evs): self.evs = evs
    def iter_lines(self, decode_unicode=True):
        for e in self.evs:
            yield "data: " + json.dumps(e)
_sse = [{"type": "message_start", "message": {"usage": {"input_tokens": 5}}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": "", "signature": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "Need the "}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "rankings."}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "sig123"}},
        {"type": "content_block_stop", "index": 0},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "t1", "name": "site_info", "input": {}}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '{"topic":"x"}'}},
        {"type": "content_block_stop", "index": 1},
        {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 9}}]
_post = ask.requests.post
ask.requests.post = lambda *a, **k: _Resp(_sse)
_seen = []
blocks, stop, use = _REAL_STREAM({"model": "m"}, _seen.append)
ask.requests.post = _post
assert blocks[0] == {"type": "thinking", "thinking": "Need the rankings.", "signature": "sig123"}, blocks[0]
assert blocks[1]["input"] == {"topic": "x"} and stop == "tool_use" and use["output_tokens"] == 9 and _seen == []
print("THINKING OK")

# spend: alert once at 80%, then resting at the cap (not counted)
ask.MONTHLY_USD = 1.0
ask._add_spend(.85 - ask.spent())
assert len(alerts) == 1 and "$0.85" in alerts[0]
ask._add_spend(.01)
assert len(alerts) == 1
ask._add_spend(.2)
u9 = asker("user", 9)
r = ask.ask("anything", "global", [], u9, emit, model_says(("text", "ANSWER: x")))
assert r["locked"]["message"] == ask.MSG_REST and ask.state(u9)["left"] == 4
ask.MONTHLY_USD = 25.0
print("SPEND CAP OK")

# cost: input, cache writes, cache reads, output at the model's prices
assert abs(ask.cost({"input_tokens": 1_000_000, "output_tokens": 1_000_000}, "claude-sonnet-5-5") - 12.0) < 1e-9
assert abs(ask.cost({"cache_read_input_tokens": 1_000_000}, "claude-haiku-4-5-20251001") - .10) < 1e-9

# the switch; admins can always ask; per-IP limit for visitors
ask.SWITCH.write_text('{"enabled": false}'); ask._SW["at"] = 0
assert not ask.enabled() and ask.ask("x", "global", [], asker("user", 10), emit, model_says())["locked"]["why"] == "off"
adm = asker("user", 11, admin=True)
r = ask.ask("admin test", "global", [], adm, emit, model_says(("text", "ANSWER: ok.")))
assert r["kind"] == "answer" and not r["counted"]
ask.SWITCH.write_text('{"enabled": true}'); ask._SW["at"] = 0
os.environ["ASK_ENABLED"] = "0"
assert not ask.enabled()
os.environ["ASK_ENABLED"] = "1"
ask.ANON_LIMIT = 100
hits = [ask.ask(f"rate {i}", "global", [], ask.ident(None, "", "10.1.1.1"), emit, model_says(("text", "CLARIFY: which?")))
        for i in range(ask.IP_PER_MIN + 1)]
assert hits[-1]["locked"]["message"] == ask.MSG_SLOW and "kind" in hits[0]
ask.ANON_LIMIT = 1
# rollout modes (owner, 8 Dec): admin -> signed-in accounts -> everyone
ask.SWITCH.write_text('{"mode": "signed_in"}'); ask._SW["at"] = 0
assert ask.mode() == "signed_in" and ask.enabled()
anon = ask.ident(None, "", "10.9.9.9")
assert not ask.state(anon)["enabled"] and ask.ask("x", "global", [], anon, emit, model_says())["locked"]["why"] == "off"
usr = asker("user", 40)
assert ask.state(usr)["enabled"]
ask.SWITCH.write_text('{"mode": "admin"}'); ask._SW["at"] = 0
assert ask.mode() == "admin" and not ask.enabled() and not ask.state(usr)["enabled"] and ask.state(adm)["enabled"]
ask.SWITCH.write_text('{"mode": "everyone"}'); ask._SW["at"] = 0
assert ask.state(anon)["enabled"]
ask.SWITCH.write_text('{"enabled": true}'); ask._SW["at"] = 0
assert ask.mode() == "everyone"
assert ask.MSG_SIGNIN == f"Sign in to ask {ask.USER_LIMIT} more." and ask.MSG_USED.startswith("That's all your free questions. Want more? Email")
assert ask.status_text("find_channel", {"name": "MortaL"}) == "Looking up MortaL…" and ask.status_text("live_now", {}) == "Checking live data…"
f = {}
ask._faces({"rows": [{"sid": "yt:UCx", "name": "SNAX GAMING", "logo": "https://x/y.jpg"}], "sid": "kick:mortal", "name": "MortaL"}, f)
assert f["snax gaming"]["logo"] == "https://x/y.jpg" and f["mortal"]["platform"] == "kick", f
print("SWITCH AND RATE OK")

# the log: who (id only), counted, tokens, cost; nothing personal
row = ask._db().execute("SELECT who, kind, counted, usd, tok_cr FROM log WHERE q='How big is Naman?'").fetchone()
assert row[0].startswith("a:") and row[1] == "answer" and row[2] == 1 and row[3] > 0 and row[4] == 10000, row
assert not ask._db().execute("SELECT 1 FROM log WHERE who LIKE 'ip:%' OR who LIKE '%@%'").fetchone()
print("LOG OK")

# the endpoints: state (never cached, cookie set), the streamed answer, JSON only
from tracker import web as _web, auth as _auth
_auth.ENABLED = False
ask._stream_call = model_says(("text", "ANSWER: Streamed answer. As of 10:05 IST."))
with _web.app.test_client() as cl:
    s = cl.get("/api/ask/state")
    assert s.json["left"] == 1 and s.json["enabled"] and "no-store" in s.headers["Cache-Control"]
    assert "lge_ask=" in s.headers.get("Set-Cookie", "") and "HttpOnly" in s.headers["Set-Cookie"]
    r = cl.post("/api/ask", json={"q": "stream please", "region": "in"})
    body = r.get_data(as_text=True)
    assert r.mimetype == "text/event-stream" and "event: delta" in body and "event: done" in body, body
    done = json.loads(body.split("event: done\ndata: ")[1].split("\n")[0])
    assert done["kind"] == "answer" and done["left"] == 0, done
    assert cl.post("/api/ask", data="q=x").status_code == 415
print("ENDPOINTS OK")

# the box: on the worldwide and India hubs only, hidden until /api/ask/state says it's on
from tracker import scenepage, askeval
_en = ask.enabled
ask.enabled = lambda: False                  # off for everyone: not on the site at all (owner, 5 Dec), only /admin/ask
assert 'id="ask"' not in scenepage.build_html(region="in") and 'id="ask"' not in scenepage.build_html(region="global")
ab = askeval.admin_body(region="global")
assert 'id="ask"' in ab and 'data-region="global"' in ab and "Try it" in ab and 'data-region="in"' in askeval.admin_body()
ask.enabled = lambda: True
for rg in ("in", "global"):
    h = scenepage.build_html(region=rg)
    assert 'id="ask"' in h and f'data-region="{rg}"' in h and 'style="display:none"' in h.split('id="ask"')[1][:120]
    assert "Who's rising today?" in h and "/api/ask/state" in h
assert 'id="ask"' not in scenepage.build_html(cat="bgmi", cat_name="BGMI", region="in")
ask.enabled = _en
print("BOX OK")
res = ask.run("x", "global", [], lambda e, d: None, model_says(("text", "ANSWER: It depends. - **Live:** every 2 minutes.")))
assert "**" not in res["text"], res
print("PLAIN TEXT OK")
