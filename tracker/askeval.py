"""The Ask box's accuracy test (owner, 4 Dec: "run the 30-question test on both Sonnet 5.5 and Haiku 4.5; use the
cheapest that scores 90%+"). Runs on the server (the API key is there), started from /admin/ask, one model at a time
in the background; results in data/ask.db (eval_runs, eval).

Questions: tests/ask_eval.json (read when a run starts: editing it needs no restart). The expected answer is worked
out from the database when the run starts, by the same lookups the pages use:
  top       the #1 of a ranking (name and number), for a finished month / dates / yesterday
  rank_of   a channel's place and number in a ranking
  tour      a tournament statistic (peak, hours_watched ...); tour_wp_top: its biggest watch party
  names     channel names the reply must use (nicknames and typos resolved)
  kind      the reply's kind: answer / clarify / offtopic / nodata
  contains_any  one of these words in the reply
  not_contains  none of these words in the reply
Every reply is also grounded: each number of 100 or more in it must appear in what the lookups returned in that reply
(live numbers move every 2 seconds, so they're checked against the same snapshot the model saw).
"""
import json
import os
import re
import threading
import time
from datetime import timedelta

from tracker import ask, ask_tools

FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "ask_eval.json")
HOLDOUT = os.path.join(os.path.dirname(FILE), "ask_holdout.json")   # written by someone else (owner, 7 Dec): never tune
HOLD_KIND = {"answer": ["answer"], "clarify": ["clarify"], "not_found": ["nodata"], "no_data": ["nodata"],   # against it
             "decline": ["offtopic", "nodata"], "offtopic": ["offtopic"]}
PASS_MARK = 90
_RUN = {"busy": False}


def _tables():
    c = ask._db()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS eval_runs (id INTEGER PRIMARY KEY, ts INTEGER, model TEXT, n INTEGER DEFAULT 0,
            passed INTEGER DEFAULT 0, usd REAL DEFAULT 0, ms INTEGER DEFAULT 0, status TEXT, done_ts INTEGER);
        CREATE TABLE IF NOT EXISTS eval (run INTEGER, qid TEXT, q TEXT, pass INTEGER, why TEXT, kind TEXT, answer TEXT,
            expected TEXT, ms INTEGER, usd REAL);
        CREATE TABLE IF NOT EXISTS eval_sched (at INTEGER, model TEXT, file TEXT, only TEXT, done INTEGER DEFAULT 0);""")
    for t, col in (("eval_runs", "file TEXT"), ("eval", "tools TEXT")):
        try:
            c.execute(f"ALTER TABLE {t} ADD COLUMN {col}")
        except Exception:
            pass
    c.commit()
    return c


def questions(file: str = "main") -> list:
    """The test's questions; file 'holdout' = tests/ask_holdout.json (its 'expect' is a word: answer, clarify, ...;
    asked as the India page; the automatic check is only the kind of reply, the numbers are checked by hand)."""
    if file == "holdout":
        with open(HOLDOUT, encoding="utf-8") as f:
            qs = json.load(f)["questions"]
        return [{**q, "region": q.get("region") or "in",
                 "expect": {"kind": sorted({k for e in str(q.get("expect") or "answer").split("|") for k in HOLD_KIND.get(e, ["answer"])})},
                 "holdout": q.get("expect"), "check_note": q.get("check")} for q in qs]
    with open(FILE, encoding="utf-8") as f:
        return json.load(f)["questions"]


def digits(s) -> set:
    """Every number in a text with its separators dropped: '2,72,629 h' and '272,629' are both 272629."""
    return {x.replace(",", "") for x in re.findall(r"\d[\d,]*\d|\d", str(s or ""))}


def _flat(s: str) -> str:
    return re.sub(r"[^a-z0-9ऀ-෿]+", "", (s or "").lower())


def _rank_args(spec: dict) -> dict:
    a = dict(spec)
    if a.pop("dates", None) == "yesterday":
        y = (ask_tools.ist_now().date() - timedelta(days=1)).isoformat()
        a["date_from"] = a["date_to"] = y
    return a


EXPECT_WAIT = 120     # seconds a question's expected answer may take (4 Dec: a 900 s wait held a run at 6/34)


def expected(exp: dict) -> dict:
    """{'names': [...], 'digits': [...], 'rank': n} the reply must carry, from the database now."""
    out = {"names": list(exp.get("names") or []), "digits": [], "rank": None}
    if exp.get("top"):
        r = ask_tools.rankings(**_rank_args(exp["top"]), limit=1, _wait=EXPECT_WAIT)   # waits a little for date sums
        top = (r.get("top") or [None])[0]
        if not top:
            return {**out, "error": "no ranking for these filters" + (f" ({r['error']})" if r.get("error") else "")}
        out["names"].append(top["name"])
        out["digits"].append(str(top["value"]))
    if exp.get("rank_of"):
        r = ask_tools.rankings(**_rank_args(exp["rank_of"]), _wait=900)
        m = (r.get("matches") or [None])[0]
        if not m:
            return {**out, "error": "channel not in that ranking"}
        out["rank"] = m["rank"]
        out["digits"].append(str(m["value"]))
    if exp.get("tour"):
        s = ask_tools.tournament_summary(exp["tour"]["name"])
        v = s.get(exp["tour"]["field"]) or {}
        if s.get("error") or v.get("value") is None:
            return {**out, "error": f"no {exp['tour']['field']} for {exp['tour']['name']}"}
        out["digits"].append(str(v["value"]))
    if exp.get("tour_wp_top"):
        s = ask_tools.tournament_summary(exp["tour_wp_top"])
        w = (s.get("top_watch_parties_by_peak") or [None])[0]
        if not w:
            return {**out, "error": "no watch parties"}
        out["names"].append(w["name"])
    return out


def check(item: dict, res: dict, trace: list, exp: dict) -> tuple:
    """(passed, why) for one reply."""
    e = item.get("expect") or {}
    kind = (res.get("kind") or "").lower()
    text = res.get("text") or ""
    if exp.get("error"):
        return False, "expected answer unavailable: " + exp["error"]
    if e.get("kind") and kind not in e["kind"]:
        return False, f"kind {kind}, wanted {'/'.join(e['kind'])}"
    if kind in ("clarify", "offtopic"):
        return True, kind
    have = _flat(text)
    for n in exp.get("names") or []:
        if _flat(n) not in have and _flat(ask_tools.norm_name(n)) not in have:
            return False, f"missing name {n}"
    got = digits(text)
    for d in exp.get("digits") or []:
        if d not in got:
            return False, f"missing number {d}"
    if exp.get("rank") is not None and str(exp["rank"]) not in got:
        return False, f"missing rank {exp['rank']}"
    if e.get("contains_any") and not any(w.lower() in text.lower() for w in e["contains_any"]):
        return False, "missing " + " / ".join(e["contains_any"])
    bad = [w for w in e.get("not_contains") or [] if w.lower() in text.lower()]
    if bad:
        return False, "says " + " / ".join(bad)
    seen = set()
    for t in trace:
        seen |= digits(json.dumps(t, ensure_ascii=False))
    for d in digits(re.sub(r"As of [^\n]*?IST\.?", "", text)):    # the time line isn't a looked-up number
        if len(d) >= 3 and not re.fullmatch(r"20\d\d", d) and d not in seen:
            return False, f"number {d} not from a lookup"
    return True, "ok"


def run(mdl: str, call=None, only: list = None, file: str = "main") -> int:
    """One full run on one model (blocking). Returns the run id."""
    c = _tables()
    with ask._lock:
        cur = c.execute("INSERT INTO eval_runs (ts, model, status, file) VALUES (?,?,?,?)", (int(time.time()), mdl, "running", file))
        rid = cur.lastrowid
        c.commit()
    n = passed = ms = 0
    usd = 0.0
    for item in questions(file):
        if only and item["id"] not in only:
            continue
        trace, exp = [], {}
        try:
            exp = expected(item.get("expect") or {})
            if "still adding up" in (exp.get("error") or ""):     # the site's sum isn't ready: not the model's miss
                with ask._lock:
                    c.execute("INSERT INTO eval (run, qid, q, pass, why, kind, answer, expected, ms, usd) VALUES (?,?,?,?,?,?,?,?,?,?)", (rid, item["id"], item["q"], 0,
                              "skipped, not counted: " + exp["error"], "skipped", "", "{}", 0, 0))
                    c.commit()
                continue
            res = ask.run(item["q"], item.get("region") or "global", [], lambda ev, d: None, call, mdl=mdl, trace=trace)
            res["kind"] = res["kind"].lower()
            ok, why = check(item, res, trace, exp)
        except Exception as e:
            res, ok, why = {"kind": "error", "text": "", "usd": 0, "ms": 0}, False, f"error: {str(e)[:150]}"
        n += 1
        passed += ok
        usd += res.get("usd") or 0
        ms += res.get("ms") or 0
        if res.get("usd"):
            ask._add_spend(res["usd"])
        with ask._lock:
            c.execute("INSERT INTO eval (run, qid, q, pass, why, kind, answer, expected, ms, usd, tools) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (rid, item["id"], item["q"], int(ok), why, res.get("kind"), (res.get("text") or "")[:2000],
                       json.dumps({**exp, "holdout": item.get("holdout"), "check": item.get("check_note")} if file == "holdout" else exp,
                                  ensure_ascii=False)[:800], res.get("ms"), res.get("usd"),
                       json.dumps([{"tool": (tl or {}).get("name"), "args": (tl or {}).get("args"), "out": t}
                                   for tl, t in zip(res.get("tools") or [None] * len(trace), trace)], ensure_ascii=False, default=str)[:30000]))
            c.execute("UPDATE eval_runs SET n=?, passed=?, usd=?, ms=? WHERE id=?", (n, passed, usd, ms // max(n, 1), rid))
            c.commit()
    with ask._lock:
        c.execute("UPDATE eval_runs SET status='done', done_ts=? WHERE id=?", (int(time.time()), rid))
        c.commit()
    return rid


def start(mdl: str, file: str = "main", only: list = None) -> bool:
    """Run in the background (one at a time)."""
    if _RUN["busy"] or not ask.key():
        return False
    _RUN["busy"] = True

    def go():
        try:
            run(mdl, only=only, file=file)
        except Exception as e:
            print(f"Ask eval: {str(e)[:200]}")
            try:                              # never left showing 'running'
                with ask._lock:
                    c = _tables()
                    c.execute("UPDATE eval_runs SET status=? WHERE status='running'", (f"failed: {str(e)[:120]}",))
                    c.commit()
            except Exception:
                pass
        finally:
            _RUN["busy"] = False
    threading.Thread(target=go, daemon=True, name="ask-eval").start()
    return True


def runs(limit: int = 10) -> list:
    c = _tables()
    if not _RUN["busy"]:                       # a run this process isn't doing was cut off by a restart (4 Dec: updates)
        with ask._lock:
            c.execute("UPDATE eval_runs SET status='stopped: site restarted, run it again' WHERE status='running'")
            c.commit()
    with ask._lock:
        rows = c.execute("SELECT id, ts, model, n, passed, usd, ms, status, file FROM eval_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{"id": r[0], "ts": r[1], "model": r[2], "n": r[3], "passed": r[4], "usd": r[5], "ms": r[6], "status": r[7], "file": r[8] or "main",
             "pct": round(100 * r[4] / r[3], 1) if r[3] else None, "usd_per_q": r[5] / r[3] if r[3] else None} for r in rows]


def results(rid: int, tools: bool = False) -> list:
    c = _tables()
    with ask._lock:
        rows = c.execute("SELECT qid, q, pass, why, kind, answer, ms, usd, expected, tools FROM eval WHERE run=? ORDER BY rowid",
                         (rid,)).fetchall()
    keys = ("qid", "q", "pass", "why", "kind", "answer", "ms", "usd") + (("expected", "tools") if tools else ())
    return [dict(zip(keys, r)) for r in rows]


# ---------- scheduled re-asks (owner, 7 Dec: date-05 'top streamer yesterday' at 00:30 and 05:00 IST) -------------------

def _next_ist(hh: int, mm: int) -> int:
    from tracker import events
    from datetime import datetime, timedelta
    now = datetime.now(events.REPORT_TZ)
    t = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    return int((t if t > now else t + timedelta(days=1)).timestamp())


def schedule(mdl: str, file: str, only: list, at: int):
    with ask._lock:
        c = _tables()
        if c.execute("SELECT 1 FROM eval_sched WHERE done=0 AND at=? AND file=? AND only=?", (at, file, json.dumps(only))).fetchone():
            return                            # already waiting (7 Dec: each holdout start added another copy)
        c.execute("INSERT INTO eval_sched (at, model, file, only) VALUES (?,?,?,?)", (at, mdl, file, json.dumps(only)))
        c.commit()


def sched_loop():
    """Starts scheduled runs when due (kept in ask.db, so a restart doesn't lose them)."""
    time.sleep(60)
    try:                                      # copies left from before schedule() skipped them (8 Dec)
        with ask._lock:
            c = _tables()
            c.execute("DELETE FROM eval_sched WHERE done=0 AND rowid NOT IN (SELECT MIN(rowid) FROM eval_sched WHERE done=0 "
                      "GROUP BY at, file, only)")
            c.commit()
    except Exception as e:
        print(f"Ask eval schedule: {str(e)[:150]}")
    while True:
        try:
            with ask._lock:
                c = _tables()
                due = c.execute("SELECT rowid, model, file, only FROM eval_sched WHERE done=0 AND at<=? ORDER BY at LIMIT 1",
                                (int(time.time()),)).fetchone()
            if due and not _RUN["busy"] and start(due[1], due[2], json.loads(due[3] or "null")):
                with ask._lock:
                    c.execute("UPDATE eval_sched SET done=1 WHERE rowid=?", (due[0],))
                    c.commit()
        except Exception as e:
            print(f"Ask eval schedule: {str(e)[:150]}")
        time.sleep(60)


def pending() -> list:
    with ask._lock:
        c = _tables()
        return c.execute("SELECT at, model, file, only FROM eval_sched WHERE done=0 ORDER BY at").fetchall()


# ---------- /admin/ask --------------------------------------------------------------------------------------------------

def admin_body(key: str = "", run_id: int = None, only_failed: bool = False, region: str = "in") -> str:
    """The owner's Ask page: switch and key status (never the key), this month's spend, usage, the accuracy test runs
    and their misses, the question log (failed ones on their own with ?only=failed)."""
    from html import escape as E
    from datetime import datetime
    from tracker import events
    c = _tables()
    kq = f"?key={E(key)}" if key else ""
    hid = f'<input type="hidden" name="key" value="{E(key)}">' if key else ""
    t30 = int(time.time()) - 30 * 86400
    with ask._lock:
        kinds = dict(c.execute("SELECT kind, COUNT(*) FROM log WHERE ts>=? GROUP BY kind", (t30,)).fetchall())
        tot = c.execute("SELECT COUNT(*), SUM(counted), AVG(ms), AVG(usd) FROM log WHERE ts>=?", (t30,)).fetchone()
        people = c.execute("SELECT COUNT(DISTINCT who) FROM log WHERE ts>=?", (t30,)).fetchone()[0]
        q = "SELECT ts, who, region, q, kind, answer, ms, usd, error FROM log"
        q += " WHERE kind IN ('nodata','error') OR error!=''" if only_failed else ""
        rows = c.execute(q + " ORDER BY id DESC LIMIT 60").fetchall()
    sw = ask.switch()
    when = lambda ts: datetime.fromtimestamp(ts, events.REPORT_TZ).strftime("%d %b %H:%M") if ts else "-"
    spent = ask.spent()
    status = (f'<div class="card"><h2>Ask box</h2><table>'
              f'<tr><td>Who sees it</td><td>{ {"admin": "Admin only (testing)", "signed_in": "Signed-in accounts", "everyone": "Everyone"}[ask.mode()]} '
              f'<span class="mut">(tracker/live/ask.json mode: {E(str(sw.get("mode") or ("everyone" if sw.get("enabled") else "admin")))}; '
              f'ASK_ENABLED: {os.getenv("ASK_ENABLED", "1")})</span></td></tr>'
              f'<tr><td>API key on the server</td><td>{"yes" if ask.key() else "<b class=bad>no</b>: add ANTHROPIC_API_KEY to .env"}</td></tr>'
              f'<tr><td>Model</td><td>{E(ask.model())}</td></tr>'
              f'<tr><td>Spend this month</td><td>${spent:.2f} of ${ask.MONTHLY_USD:.0f}{" <b class=bad>resting</b>" if spent >= ask.MONTHLY_USD else ""}</td></tr>'
              f'<tr><td>Limits</td><td>visitors {ask.ANON_LIMIT}, accounts {ask.USER_LIMIT} ({ask.LIMIT_WINDOW})</td></tr>'
              f'<tr><td>Last 30 days</td><td>{tot[0] or 0} questions from {people} people, {tot[1] or 0} counted; '
              + ", ".join(f"{E(k)} {v}" for k, v in sorted(kinds.items())) +
              f'; {((tot[2] or 0) / 1000):.1f} s and ${(tot[3] or 0):.4f} a question on average</td></tr></table></div>')
    rs = runs()
    run_rows = "".join(
        f'<tr><td><a href="/admin/ask{kq}{"&" if kq else "?"}run={r["id"]}">{when(r["ts"])}</a></td><td>{E(r["model"])}{" · holdout" if r.get("file") == "holdout" else ""}</td>'
        f'<td class="n">{"" if r["pct"] is None else str(r["pct"]) + "%"}{" pass" if (r["pct"] or 0) >= PASS_MARK and r["status"] == "done" else ""}</td>'
        f'<td class="n">{r["passed"]}/{r["n"]}</td><td class="n">{"" if r["usd_per_q"] is None else "$%.4f" % r["usd_per_q"]}</td>'
        f'<td class="n">{(r["ms"] or 0) / 1000:.1f} s</td><td>{E(r["status"] or "")}</td></tr>' for r in rs)
    buttons = "".join(f'<form method="post" action="/admin/ask/eval" style="display:inline">{hid}<input type="hidden" name="model" value="{m}">'
                      f'<button class="btn" type="submit">Run test on {n}</button></form> '
                      for m, n in (("claude-sonnet-5-5", "Sonnet 5.5"),))   # Haiku button gone (owner, 8 Dec)
    rid = run_id or (rs[0]["id"] if rs else None)
    det = ""
    if rid:
        res = results(rid)
        show = res if run_id else [x for x in res if not x["pass"]]
        det = (f'<h3 style="margin-top:14px">{"Run" if run_id else "Misses in the latest run"} ({len(show)})</h3><table>'
               '<tr><th>Question</th><th>Result</th><th>Reply</th></tr>' +
               "".join(f'<tr><td>{E(x["q"])}</td><td>{"pass" if x["pass"] else "<b class=bad>" + E(x["why"]) + "</b>"}</td>'
                       f'<td class="mut">{E((x["answer"] or "")[:300])}</td></tr>' for x in show) + "</table>")
    from datetime import datetime as _dtt
    from tracker import events as _ev
    hid_ = f'<input type="hidden" name="key" value="{E(key)}">' if key else ""
    buttons += (f'<form method="post" action="/admin/ask/eval" style="display:inline">{hid_}<input type="hidden" name="model" '
                f'value="claude-sonnet-5-5"><input type="hidden" name="file" value="holdout"><button class="btn" type="submit">'
                f'Run holdout ({len(questions("holdout"))}) on Sonnet 5.5</button></form>')
    pend = pending()
    if pend:
        buttons += '<p class="mut">Scheduled: ' + "; ".join(f'{", ".join(json.loads(p[3] or "[]"))} at '
                                                          f'{_dtt.fromtimestamp(p[0], _ev.REPORT_TZ).strftime("%d %b %H:%M")} IST' for p in pend) + "</p>"
    evc = (f'<div class="card"><h2>Accuracy test (tests/ask_eval.json, {len(questions())} questions, pass mark {PASS_MARK}%)</h2>'
           f'<p class="mut">Each run takes a few minutes and costs about the same as {len(questions())} questions. '
           f'{"A run is going now." if _RUN["busy"] else ""}</p>{buttons}'
           f'<table style="margin-top:12px"><tr><th>Started</th><th>Model</th><th class="n">Score</th><th class="n">Passed</th>'
           f'<th class="n">Cost a question</th><th class="n">Time a question</th><th>Status</th></tr>{run_rows or "<tr><td class=mut>No runs yet</td></tr>"}</table>{det}</div>')
    log = ("".join(f'<tr><td>{when(r[0])}</td><td class="mut">{E(r[1][:10])}</td><td>{E(r[2])}</td><td>{E(r[3])}</td>'
                   f'<td>{"<b class=bad>" if r[4] in ("nodata", "error") else ""}{E(r[4])}</td><td class="mut">{E((r[5] or r[8] or "")[:240])}</td>'
                   f'<td class="n">{(r[6] or 0) / 1000:.1f} s</td><td class="n">${(r[7] or 0):.4f}</td></tr>' for r in rows))
    logc = (f'<div class="card"><h2>{"Failed answers" if only_failed else "Latest questions"} '
            f'<a href="/admin/ask{kq}{"&" if kq else "?"}only=failed">failed only</a></h2><table><tr><th>When (IST)</th><th>Who</th>'
            f'<th>Page</th><th>Question</th><th>Kind</th><th>Reply</th><th class="n">Time</th><th class="n">Cost</th></tr>'
            f'{log or "<tr><td class=mut>No questions yet</td></tr>"}</table></div>')
    from tracker import askbox
    reg = "global" if region == "global" else "in"
    other = "global" if reg == "in" else "in"
    tbox = (f'<div class="card"><h2>Try it</h2><p style="color:var(--mut)">Only here until Ask is on for everyone: '
            f'asking as the {"India" if reg == "in" else "global"} page. <a href="/admin/ask?region={other}'
            f'{"&key=" + E(key) if key else ""}">Ask as the {"global" if other == "global" else "India"} page</a>. '
            f'Your questions are not counted.</p><div style="--ink:#eee;--muted:var(--mut)">{askbox.html(reg)}</div></div>')
    return status + tbox + evc + names_card(key) + logc


# ---------- names: collisions for the owner, and how often names pick themselves (owner, 4 Dec) -----------------------
BIG = 1_000_000
GENERIC = {"tv", "ch", "channel", "official", "fc", "show", "capital", "live", "news", "gaming", "music", "sports",
           "india", "vlog", "vlogs", "games", "media", "studio", "studios", "films", "network", "radio", "kids", "the"}


def collisions(limit: int = 60) -> list:
    """Names where 2+ channels with 1M+ subscribers / followers have the same cleaned name, and nobody has picked or
    set one yet. [{typed, channels: [{sid, name, platform, subs_text, page}]}], biggest first."""
    from tracker import ranks
    R = ranks._R.get("rows") or {}
    groups = {}
    for sid, x in R.items():
        if (x.get("size") or 0) >= BIG and x.get("name"):
            n = ask_tools.norm_name(x["name"])
            if n:
                groups.setdefault(n, []).append((sid, x))
    done = set(ask.aliases()) | ask.picked_names() | {ask_tools.norm_name(k) for k in ask_tools.ALIASES}
    out = []
    for n, g in groups.items():
        if len(g) < 2 or n in done:
            continue
        plats = [sid.split(":")[0] for sid, _ in g]
        if len(set(plats)) == len(plats):     # one per platform: the same creator (IShowSpeed on YouTube and Twitch),
            continue                          # which the Ask box treats as one (owner, 7 Dec)
        if n in GENERIC or len(n) <= 2:       # a common word, not a name (owner, 8 Dec: 'tv', 'ch', 'official')
            continue
        bare = {re.sub(r"[^\w]|_|\blive\b", "", x["name"].lower().replace("live", "")) for _, x in g}
        if len(bare) == 1:                    # 'Sakshi TV' and 'Sakshi TV Live': one creator's main and live channels,
            continue                          # settled by the question (viewers: the live one; subscribers: the main)
        if not any(x.get("country") == "IN" for _, x in g):
            continue                          # India-relevant only (owner, 8 Dec)
        g.sort(key=lambda t: -(t[1].get("size") or 0))
        out.append({"typed": n, "top": g[0][1].get("size") or 0, "india": any(x.get("country") == "IN" for _, x in g), "channels": [
            {"sid": sid, "name": x["name"], "platform": sid.split(":")[0].replace("yt", "youtube"),
             "subs_text": ask_tools._compact(x.get("size")), "page": ask_tools.ch_page(sid, "in" if x.get("country") == "IN" else "global")}
            for sid, x in g[:6]]})
    out.sort(key=lambda o: (not o["india"], -o["top"]))   # Indian ones first
    return out[:limit]


_NC = {"busy": False, "res": None}


def name_check(per: int = 300) -> dict:
    """Type each of the most watched channels' names (India's top `per` and the rest of the world's top `per` by
    hours watched in 30 days) two ways, the full name and its first word, and count what the matching does:
    auto-picks that channel, auto-picks another, shows choices (with it or without it), finds nothing."""
    from tracker import ranks
    R = ranks._R.get("rows") or {}
    rows = sorted(((sid, x) for sid, x in R.items() if x.get("live_30d")), key=lambda t: -t[1]["live_30d"])
    sample = [t for t in rows if t[1].get("country") == "IN"][:per] + [t for t in rows if t[1].get("country") != "IN"][:per]
    ask_tools._TL.picks = {}
    res = {"full": {}, "word": {}}
    ex = {"full": [], "word": []}
    for sid, x in sample:
        name = x.get("name") or ""
        w = re.split(r"[\s_.|-]+", name.strip())[0] if name.strip() else ""
        for form, typed in (("full", name), ("word", w if len(w) >= 4 and w.lower() != name.lower() else "")):
            if not typed:
                continue
            r = ask_tools.resolve(typed)
            if r["pick"]:
                k = "auto, this channel" if r["pick"]["sid"] == sid else "auto, another channel"
            elif r["choices"]:
                k = "choices, listed" if any(c["sid"] == sid for c in r["choices"]) else "choices, not listed"
            else:
                k = "not found"
            res[form][k] = res[form].get(k, 0) + 1
            if k in ("auto, another channel", "not found", "choices, not listed") and len(ex[form]) < 12:
                ex[form].append({"typed": typed, "meant": name, "sid": sid, "got": k,
                                 "picked": (r["pick"] or {}).get("name", "")})
    min_subs, ratio = ask_tools._settings()
    return {"ts": time.time(), "n": len(sample), "res": res, "examples": ex, "min_subs": min_subs, "ratio": ratio}


def name_check_start() -> bool:
    if _NC["busy"]:
        return False
    _NC["busy"] = True
    def go():
        try:
            _NC["res"] = name_check()
        except Exception as e:
            print(f"Name check: {str(e)[:200]}")
        finally:
            _NC["busy"] = False
    threading.Thread(target=go, daemon=True, name="ask-names").start()
    return True


def names_card(key: str = "") -> str:
    from html import escape as E
    from datetime import datetime
    from tracker import events
    hid = f'<input type="hidden" name="key" value="{E(key)}">' if key else ""
    nc = _NC["res"]
    order = ("auto, this channel", "auto, another channel", "choices, listed", "choices, not listed", "not found")
    h = ('<div class="card"><h2>Names</h2><p style="color:var(--muted)">How a typed name finds its channel: name match first, '
         'then subscribers. Picked without asking when #1 has the ratio below over #2; otherwise the person picks. '
         f'Thresholds in tracker/live/ask.json ("min_subs", "pick_ratio"), no restart.</p>'
         f'<form method="post" action="/admin/ask/names" style="display:inline">{hid}<button class="btn" type="submit">'
         f'{"Checking names..." if _NC["busy"] else "Check names"}</button></form>')
    if nc:
        when = datetime.fromtimestamp(nc["ts"], events.REPORT_TZ).strftime("%d %b %H:%M")
        h += (f'<p>Checked {when} IST: the {nc["n"]} most watched channels (30 days), min subs {int(nc["min_subs"]):,}, '
              f'pick ratio {nc["ratio"]:g}x.</p><table><tr><th>Typed</th>' + "".join(f"<th>{k}</th>" for k in order) + "</tr>")
        for form, lab in (("full", "Full name"), ("word", "First word")):
            tot = sum(nc["res"][form].values()) or 1
            h += f"<tr><td>{lab}</td>" + "".join(f'<td>{nc["res"][form].get(k, 0)} ({100 * nc["res"][form].get(k, 0) / tot:.0f}%)</td>'
                                                 for k in order) + "</tr>"
        h += "</table>"
        for form, lab in (("full", "Full names"), ("word", "First words")):
            if nc["examples"][form]:
                h += (f'<h3 style="margin-top:12px">{lab}: to look at</h3><table><tr><th>Typed</th><th>Meant</th><th>Result</th></tr>'
                      + "".join(f'<tr><td>{E(x["typed"])}</td><td>{E(x["meant"])}</td><td>{E(x["got"])}'
                                f'{(": " + E(x["picked"])) if x["picked"] else ""}</td></tr>' for x in nc["examples"][form]) + "</table>")
    cs = collisions()
    h += f'<h3 style="margin-top:14px">Collisions ({len(cs)})</h3>'
    h += ('<p style="color:var(--muted)">Two or more channels with 1M+ subscribers and the same name, nobody has picked yet. '
          'Choose the one people mean; Ask uses it from then on.</p>' if cs else '<p>None right now.</p>')
    for o in cs:
        h += f'<div style="margin:8px 0"><b>{E(o["typed"])}</b> '
        for ch in o["channels"]:
            h += (f'<form method="post" action="/admin/ask/alias" style="display:inline">{hid}'
                  f'<input type="hidden" name="typed" value="{E(o["typed"])}"><input type="hidden" name="sid" value="{E(ch["sid"])}">'
                  f'<button class="btn" type="submit" style="margin:2px" title="{E(ch["page"])}">{E(ch["name"])} · {ch["platform"]} · '
                  f'{ch["subs_text"]}</button></form>')
        h += "</div>"
    return h + "</div>"
