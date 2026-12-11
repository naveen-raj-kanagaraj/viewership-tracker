"""Predict & Win season: one leaderboard across BMSD 2026, BMIC 2026, the PMGC Gauntlet and the PMGC Grand Finals, plus
referral points (owner, 11 Dec).

Identity: players are matched across events by Instagram handle (BMSD / BMIC had handle-only players; the PMGC games
use Google sign-in plus a handle). If two Google accounts played PMGC with the same handle, that handle is not merged
with BMSD / BMIC: it is listed on the admin page instead.

Scoring: each event is scaled to 1,000 (player points / that event's top score x 1000); season = sum of scaled
events + confirmed referral points. Ties: more events played, then the earlier first entry.

Referrals (PMGC Grand Finals on): a player's link is /predict/pmgc?r=<handle>. A friend counts +10 when they arrived
through the link before their first entry, signed in with Google, never played an earlier event, submitted all picks
before the lock (the game only accepts complete picks before the lock) and are not the referrer. At most 10 friends
(+100) per referrer per event. Same network as the referrer: flagged for the owner, not rejected. Every friend stays
'pending' until the owner confirms or rejects it at /admin/pmgc after the event.
"""
import threading
import time

from tracker import store

REF_PTS = 10
REF_CAP = 10
REF_GAME = "pmgc26f"
_init = [False]
_cache = {}
_lk = threading.Lock()


def _db():
    if not _init[0]:
        c = store.main()
        with store._lock:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS pg_refs (game TEXT NOT NULL, uid INTEGER NOT NULL, handle TEXT NOT NULL,
                ref TEXT NOT NULL, net TEXT, ts REAL NOT NULL, status TEXT DEFAULT 'pending', PRIMARY KEY (game, uid));
            CREATE INDEX IF NOT EXISTS pg_refs_ref ON pg_refs(game, ref);
            CREATE TABLE IF NOT EXISTS pg_seen (game TEXT NOT NULL, uid INTEGER NOT NULL, net TEXT NOT NULL,
                ts REAL NOT NULL, PRIMARY KEY (game, uid, net));
            """)
            c.commit()
        _init[0] = True
    return store.main()


def _net(ip: str) -> str:
    from tracker import predict
    return predict._net(ip or "")


def record(game: str, uid: int, handle: str, ip: str, ref: str, first: bool):
    """After a saved entry: remember the network (hashed) and, on a first entry with a ref, the referral."""
    try:
        from tracker import pmgc
        c = _db()
        net = _net(ip)
        r = pmgc.norm_handle(ref or "")
        with store._lock:
            if net:
                c.execute("INSERT OR IGNORE INTO pg_seen (game, uid, net, ts) VALUES (?,?,?,?)", (game, int(uid), net, time.time()))
            if first and r and r != handle:
                c.execute("INSERT OR IGNORE INTO pg_refs (game, uid, handle, ref, net, ts) VALUES (?,?,?,?,?,?)",
                          (game, int(uid), handle, r, net, time.time()))
            c.commit()
        _cache.clear()
    except Exception as e:
        print(f"Season record: {str(e)[:120]}")


# ---------------- events ----------------
def _bmsd_all() -> list:
    """Every BMSD 2026 player's points (archived questions and picks; cached in kv, it never changes)."""
    hit = store.kv_get("pw_bmsd_all")
    if hit is not None:
        return hit
    import sqlite3
    from tracker import predict
    c = predict._db()
    with store._lock:
        try:
            qs = {r["id"]: predict._q(r) for r in c.execute("SELECT * FROM pw_bmsd_questions")}
            picks = c.execute("SELECT k.player_id, k.qid, k.option FROM pw_bmsd_picks k JOIN pw_players p ON p.id=k.player_id "
                              "WHERE p.hidden=0").fetchall()
            players = {r["id"]: dict(r) for r in c.execute("SELECT id, handle, name, created FROM pw_players WHERE hidden=0")}
        except sqlite3.OperationalError:
            return []
    st, sc, first = {}, {}, {}
    for k in picks:
        q = qs.get(k["qid"])
        if not q:
            continue
        x = st.setdefault(q["id"], {"n": 0, "inc": {}, "names": {}})
        x["n"] += 1
        vals = predict._decode(q, k["option"]) if q["kind"] == "multi" else [predict.tnorm(k["option"]) if q["kind"] == "text" else k["option"]]
        for v in vals:
            x["inc"][v] = x["inc"].get(v, 0) + 1
        first[k["player_id"]] = 1
    for k in picks:
        q = qs.get(k["qid"])
        if not q or not q["answer"] or q["void"] or k["player_id"] not in players:
            continue
        pts = predict.points_for(q, st.get(q["id"]), k["option"])
        if pts:
            z = sc.setdefault(k["player_id"], {"all": [0, 0]})["all"]
            z[0] += pts
            z[1] += 1
    out = [{"handle": p["handle"], "pts": sc.get(pid, {"all": [0, 0]})["all"][0], "t": p["created"], "champ": False}
           for pid, p in players.items() if pid in first]
    store.kv_set("pw_bmsd_all", out)
    return out


def _bmic_all() -> list:
    from tracker import predict
    players, sc, _, qs = predict._scores()
    champ_q = [q for q in qs.values() if q.get("tag") == "CHAMPION" and q.get("answer")]
    champs = set()
    played = set()
    with store.reading():
        c = store.conn()
        for r in c.execute("SELECT DISTINCT player_id FROM pw_picks"):
            played.add(r[0])
        for q in champ_q:
            for r in c.execute("SELECT player_id FROM pw_picks WHERE qid=? AND option=?", (q["id"], q["answer"])):
                champs.add(r[0])
    return [{"handle": p["handle"], "pts": sc[pid]["all"][0], "t": p["created"], "champ": pid in champs}
            for pid, p in players.items() if pid in played]


def _pmgc_all(g) -> list:
    s = g.settings()
    champ = (s.get("answers") or {}).get("q1") if g.GAME == "pmgc26f" else None
    return [{"handle": e["handle"], "uid": e["uid"], "pts": e["pts"], "t": e["created"],
             "champ": bool(champ) and e["picks"].get("q1") == champ}
            for e in g.admin_entries() if not e["hidden"]]


EVENTS = [("bmsd", "BMSD 2026"), ("bmic", "BMIC 2026"), ("gauntlet", "PMGC Gauntlet"), ("finals", "PMGC Grand Finals")]


def _event_rows() -> dict:
    from tracker import pmgc, pmgcf
    out = {}
    for k, fn in (("bmsd", _bmsd_all), ("bmic", _bmic_all), ("gauntlet", lambda: _pmgc_all(pmgc)), ("finals", lambda: _pmgc_all(pmgcf.G))):
        try:
            out[k] = fn()
        except Exception as e:
            print(f"Season {k}: {str(e)[:120]}")
            out[k] = []
    return out


# ---------------- referrals ----------------
def referrals(game: str = REF_GAME) -> dict:
    """{referrer handle: [friend rows with 'ok' (counts), 'why' (if not), 'flag' (same network)]} for one game (30 s)."""
    hit = _cache.get("refs" + game)
    if hit and time.time() - hit[0] < 30:
        return hit[1]
    out = _referrals(game)
    _cache["refs" + game] = (time.time(), out)
    return out


def _referrals(game: str) -> dict:
    from tracker import pmgc, pmgcf
    g = pmgcf.G if game == "pmgc26f" else pmgc
    c = _db()
    with store.reading():
        rc = store.conn()
        refs = [dict(r) for r in rc.execute("SELECT * FROM pg_refs WHERE game=? ORDER BY ts", (game,))]
        seen = {}
        for r in rc.execute("SELECT uid, net FROM pg_seen WHERE game=?", (game,)):
            seen.setdefault(r[0], set()).add(r[1])
        old_handles = set()                        # BMSD / BMIC players who made picks
        for q in ("SELECT p.handle FROM pw_players p WHERE EXISTS (SELECT 1 FROM pw_picks k WHERE k.player_id=p.id)",
                  "SELECT p.handle FROM pw_players p WHERE EXISTS (SELECT 1 FROM pw_bmsd_picks k WHERE k.player_id=p.id)"):
            try:
                old_handles |= {pmgc.norm_handle(r[0]) or (r[0] or "").lower() for r in rc.execute(q)}
            except Exception:
                pass
    es = {e["uid"]: e for e in g._entries(include_hidden=True)}
    by_handle = {e["handle"]: e for e in es.values()}
    earlier = {e["handle"] for e in pmgc._entries(include_hidden=True)} | {e["uid"] for e in pmgc._entries(include_hidden=True)} \
        if game == "pmgc26f" else set()
    out = {}
    for r in refs:
        f = es.get(r["uid"])
        ref = by_handle.get(r["ref"])
        why = ""
        if not f or f["hidden"]:
            why = "entry removed"
        elif not ref or ref["hidden"]:
            why = "referrer has no entry"
        elif ref["uid"] == r["uid"] or ref["handle"] == f["handle"]:
            why = "own link"
        elif f["handle"] in old_handles or f["handle"] in earlier or r["uid"] in earlier:
            why = "played an earlier event"
        flag = bool(ref and r["net"] and r["net"] in seen.get(ref["uid"], set()))
        out.setdefault(r["ref"], []).append({**r, "ok": not why, "why": why, "flag": flag,
                                             "name": (f or {}).get("name", ""), "email": (f or {}).get("email", "")})
    for ref, rows in out.items():                # the cap: the first 10 that count
        n = 0
        for x in rows:
            if x["ok"] and x["status"] != "rejected":
                n += 1
                if n > REF_CAP:
                    x["ok"], x["why"] = False, f"over the cap of {REF_CAP}"
    return out


def ref_counts(handle: str, game: str = REF_GAME) -> dict:
    rows = referrals(game).get(handle) or []
    return {"joined": len(rows), "counting": sum(1 for x in rows if x["ok"] and x["status"] != "rejected"),
            "confirmed": sum(1 for x in rows if x["ok"] and x["status"] == "confirmed"), "cap": REF_CAP, "per": REF_PTS}


def set_ref(game: str, uid: int, status: str):
    if status not in ("pending", "confirmed", "rejected"):
        raise ValueError("bad status")
    c = _db()
    with store._lock:
        c.execute("UPDATE pg_refs SET status=? WHERE game=? AND uid=?", (status, game, int(uid)))
        c.commit()
    _cache.clear()


def confirm_valid(game: str, ref: str):
    """Confirm every friend of one referrer that counts (not flagged ones: the owner decides those one by one)."""
    for x in referrals(game).get(ref) or []:
        if x["ok"] and not x["flag"] and x["status"] == "pending":
            set_ref(game, x["uid"], "confirmed")


# ---------------- the season ----------------
def table() -> dict:
    """{'rows': ranked players, 'conflicts': handles claimed by 2+ Google accounts, 'events': event tops}. Cached 5 min."""
    hit = _cache.get("t")
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    with _lk:
        hit = _cache.get("t")
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        out = _table()
        _cache["t"] = (time.time(), out)
        return out


def _table() -> dict:
    from tracker import pmgc
    ev = _event_rows()
    uids = {}
    for k in ("gauntlet", "finals"):
        for r in ev[k]:
            uids.setdefault(r["handle"], set()).add(r["uid"])
    conflicts = sorted(h for h, u in uids.items() if len(u) > 1)
    tops = {k: max([r["pts"] for r in rows] or [0]) for k, rows in ev.items()}
    P = {}
    for k, _ in EVENTS:
        for r in ev[k]:
            h = pmgc.norm_handle(r["handle"]) or (r["handle"] or "").lower()
            if not h:
                continue
            if k in ("bmsd", "bmic") and h in conflicts:
                continue                           # not merged: the owner decides (admin page)
            p = P.setdefault(h, {"handle": h, "events": {}, "first": r["t"], "champ": False, "top10": False, "ref": 0})
            sc = round(1000 * r["pts"] / tops[k]) if tops[k] else 0
            p["events"][k] = max(sc, p["events"].get(k, 0))
            p["first"] = min(p["first"], r["t"])
            p["champ"] = p["champ"] or r["champ"]
    for k in ("bmsd", "bmic", "gauntlet", "finals"):     # top 10 of an event (by points) for the badge
        for r in sorted(ev[k], key=lambda r: -r["pts"])[:10]:
            h = pmgc.norm_handle(r["handle"]) or ""
            if h in P and r["pts"] > 0:
                P[h]["top10"] = True
    for ref, rows in referrals(REF_GAME).items():
        n = sum(1 for x in rows if x["ok"] and x["status"] == "confirmed")
        if ref in P:
            P[ref]["ref"] = min(n, REF_CAP) * REF_PTS
    rows = []
    for p in P.values():
        badges = []
        if len(p["events"]) == len(EVENTS):
            badges.append("Played all 4")
        if p["champ"]:
            badges.append("Called the champion")
        if p["top10"]:
            badges.append("Event top 10")
        rows.append({"handle": p["handle"], "events": p["events"], "played": len(p["events"]),
                     "pts": sum(p["events"].values()) + p["ref"], "ref": p["ref"], "first": p["first"], "badges": badges})
    rows.sort(key=lambda r: (-r["pts"], -r["played"], r["first"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return {"rows": rows, "conflicts": conflicts, "tops": tops, "names": dict(EVENTS), "n": len(rows), "at": time.time()}


def rank_nowait(handle: str):
    """The player's season rank if the table is built; else start building it and return None (pages never wait)."""
    if not _cache.get("t"):
        if not _cache.get("building"):
            _cache["building"] = True
            def run():
                try:
                    table()
                finally:
                    _cache.pop("building", None)
            threading.Thread(target=run, daemon=True, name="season").start()
        return None
    return rank_of(handle)


def rank_of(handle: str):
    for r in table()["rows"]:
        if r["handle"] == handle:
            return {"rank": r["rank"], "pts": r["pts"], "of": len(table()["rows"])}
    return None


def public(handle: str = "") -> dict:
    t = table()
    me = None
    if handle:
        me = next((r for r in t["rows"] if r["handle"] == handle), None)
    strip = lambda r: {k: r[k] for k in ("rank", "handle", "played", "pts", "ref", "badges", "events")}
    return {"top": [strip(r) for r in t["rows"][:20]], "me": strip(me) if me else None, "players": t["n"],
            "names": t["names"], "at": t["at"]}
